"""동일 모델의 연속 실행. GPU 예약 하나를 대기열 잠금 안에서 다음 실행기로 넘긴다."""
from workflow.common.generation_storage import resolve_queue_storage
import hashlib
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import time

from workflow.common.gpu_job_contract import (
    RESIDENT_RELEASE_QUEUE,
    RESIDENT_IDLE_STATE,
    RESIDENT_RUNNING_STATE,
    RESIDENT_STOP_STATE,
    WORKER_COMMAND_FILENAME,
    WORKER_COMPLETED_STATE,
    WORKER_RUNNING_STATE,
    WORKER_STATUS_FILENAME,
)
from workflow.common.generation_records import write_record_atomically
from workflow.common.gpu_chat_admission import hold_gpu_queue_lock

IDLE_SECONDS = 30
# 서비스별 고정 워커, 동시 상주에 필요한 최소 예약, 모델 신원 파일.
PROFILES = {}


def profile_key(root, job, command, domain):
    service = command.get('service')
    if (service not in PROFILES or os.environ.get('SLIME_GPU_RESIDENCY') == '0'
            or not hasattr(os, 'pidfd_open') or not hasattr(signal, 'pidfd_send_signal')):
        return None
    runner, _, manifests = PROFILES[service]
    if (job.parent != resolve_queue_storage(root, service) or not re.fullmatch(r'[\w-]+', job.name)
            or job.resolve() != job or command['command'] != [str(root/'.venv/bin/python'), str(root/runner), '--job-dir', str(job)]):
        return None
    try:
        digest = hashlib.sha256()
        for path in [*sorted((root/runner).parent.glob('*.py')), *(root/p for p in manifests),
                     root/'generators/common/reference_video_worker.py', Path(__file__), Path(__file__).with_name('gpu_job_queue.py')]:
            digest.update(path.read_bytes())
        for name in ('ROCR_VISIBLE_DEVICES','HIP_VISIBLE_DEVICES','CUDA_VISIBLE_DEVICES',
                     'PYTORCH_CUDA_ALLOC_CONF','PYTORCH_ALLOC_CONF','HSA_OVERRIDE_GFX_VERSION'):
            digest.update(repr((name, os.getenv(name))).encode())
        return f'{service}:{domain}:{digest.hexdigest()}'
    except OSError:
        return None


def read(path):
    return json.loads(path.read_bytes())


def worker_identity(pid):
    fields = Path(f'/proc/{pid}/stat').read_text().rpartition(') ')[2].split()
    if fields[0] in ('Z','X') or int(fields[2]) != pid or int(fields[3]) != pid:
        raise ProcessLookupError(pid)
    return fields[19]


class AdoptedWorker:
    """새 실행기의 자식이 아닌 작업자는 pidfd로 감시하고 신호를 보낸다."""
    def __init__(self, record):
        self.pid = record['worker_pgid']
        self.fd = os.pidfd_open(self.pid)
        self.returncode = None
        try:
            if worker_identity(self.pid) != record['worker_start_token']:
                raise ProcessLookupError(self.pid)
            token = ('SLIME_HERMES_PROCESS_TOKEN='+record['worker_process_token']).encode()
            if token not in Path(f'/proc/{self.pid}/environ').read_bytes().split(b'\0'):
                raise ProcessLookupError(self.pid)
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def poll(self):
        if self.returncode is None and select.select([self.fd], [], [], 0)[0]:
            self.returncode = 1  # 정상 완료는 별도 완료 신호로 판정
        return self.returncode

    def wait(self, timeout=None):
        if not select.select([self.fd], [], [], timeout)[0]:
            raise subprocess.TimeoutExpired('resident', timeout)
        return self.poll()

    def send_signal(self, sig):
        signal.pidfd_send_signal(self.fd, sig)


def claimable(record, key, ticket, ordered, task):
    return bool(key and record.get('resident_key') == key and record.get('resident_state') == RESIDENT_IDLE_STATE
                and record.get('idle_until', 0) > time.monotonic() and ordered and ordered[0] == ticket
                and all(record.get(k) and record[k] == task.get(k) for k in ('boot_id','pid_namespace'))
                and record.get('worker_start_token') and record.get('worker_process_token'))


def offer(path, process, key, tickets, pressure, root, domain):
    """이전 소유자는 양도 확인 또는 프로세스 종료까지 예약을 지킨다."""
    deadline = time.monotonic()+IDLE_SECONDS
    while True:
        with hold_gpu_queue_lock(path.parent.parent):
            record = read(path)
            if record['pid'] != os.getpid():
                return True
            if process.poll() is not None:
                return False
            order = tickets()
            reason = None
            if record.get('resident_state') == RESIDENT_STOP_STATE:
                reason = record.get('release_reason',RESIDENT_STOP_STATE)
            elif time.monotonic() >= deadline:
                reason = 'timeout'
            elif (Path(record['path'])/'cancel.request').exists():
                reason = 'cancel'
            elif pressure():
                reason = 'memory'
            elif order:
                next_job = Path(read(order[0])['path'])
                if (next_job.parent != Path(record['path']).parent or
                        (next_job/'cancel.request').exists() or (next_job/'pause.request').exists()):
                    reason = RESIDENT_RELEASE_QUEUE
                elif profile_key(root, next_job, read(next_job/WORKER_COMMAND_FILENAME), domain) != key:
                    reason = 'profile'
            if reason:
                record.update(resident_state=RESIDENT_STOP_STATE, release_reason=reason)
                write_record_atomically(path, record)
                print('GPU 상주 반환', reason, flush=True)
                break
            if record.get('resident_state') != RESIDENT_IDLE_STATE:
                record.update(resident_state=RESIDENT_IDLE_STATE, idle_until=deadline)
                write_record_atomically(path, record)
                print('GPU 상주 대기', key, process.pid, flush=True)
        time.sleep(.25)
    return False


def run_resident_jobs(run_once, jobs):
    """공용 작업자 진입점. 이전 요청이 성공하고 실행기가 예약을 양도해야만 반복한다."""
    key = os.environ.get('SLIME_GPU_RESIDENT_KEY')
    if not key:
        return run_once()
    path = Path(os.environ['SLIME_GPU_RESERVATION_PATH'])
    job = Path(sys.argv[-1])
    while True:
        current = read(path)
        if current.get('resident_key') != key or current['path'] != str(job) or job.parent != jobs:
            raise ValueError('GPU 상주 작업 신원 오류')
        run_once()
        if read(job/WORKER_STATUS_FILENAME)['status'] != WORKER_COMPLETED_STATE:
            return
        sys.stdout.flush()
        sys.stderr.flush()
        write_record_atomically(job/'resident-ready.json', {'lease':current['lease'], 'pid':os.getpid()})
        deadline = time.monotonic()+IDLE_SECONDS+60
        while True:
            if time.monotonic() >= deadline or not path.exists():
                return
            record = read(path)
            if (record.get('resident_key') != key or record.get('worker_pgid') != os.getpid()
                    or record.get('worker_process_token') != os.environ.get('SLIME_HERMES_PROCESS_TOKEN')):
                return
            if record.get('resident_state') == RESIDENT_STOP_STATE:
                return
            if record.get('lease') != current['lease'] and record.get('resident_state') == RESIDENT_RUNNING_STATE:
                break
            time.sleep(.15)
        job = Path(record['path'])
        if (job.parent != jobs or job.resolve() != job or job == Path(current['path'])
                or read(job/WORKER_STATUS_FILENAME)['status'] != WORKER_RUNNING_STATE or (job/'cancel.request').exists()):
            raise ValueError('GPU 상주 작업 재사용 조건 불일치')
        sys.argv[-1] = str(job)
        fd = os.open(job/'worker.log', os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_CREAT, 0o600)
        try:
            os.dup2(fd, 1)
            os.dup2(fd, 2)
        finally:
            os.close(fd)
        print('GPU 상주 모델 재사용', os.getpid(), flush=True)
