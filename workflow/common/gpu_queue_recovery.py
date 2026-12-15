"""종료된 외부 PID 네임스페이스의 대기 실행기를 원래 티켓으로 복구한다."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import threading
from datetime import datetime, timezone

from workflow.common import gpu_job_queue as queue
from workflow.common.gpu_chat_admission import hold_gpu_queue_lock


def recover_waiter(ticket_path):
    """확실한 대기 작업만 새 실행기를 접수한다. 실패하면 기존 티켓을 유지한다."""
    ticket = Path(ticket_path)
    raw, _ = queue.read_bounded_gpu_observation_bytes(ticket, 65536)
    record = json.loads(raw)
    job = Path(record['path'])
    if not queue.gpu_ticket_foreign_pid_namespace(record) or not queue.recovery_job_path_allowed(job):
        return False
    marker = job / 'recovery.lock'
    fd = os.open(marker, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError('복구 잠금은 일반 파일이어야 합니다.')
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        execution_fd = os.open(job / 'execution.lock', os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            if not stat.S_ISREG(os.fstat(execution_fd).st_mode):
                raise ValueError('작업 실행 잠금은 일반 파일이어야 합니다.')
            try:
                fcntl.flock(execution_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return False
            digest = hashlib.sha256(raw).hexdigest()
            with hold_gpu_queue_lock(queue.GPU_QUEUE_DIRECTORY, acquire_without_wait=True):
                cancelled = queue.is_gpu_control_requested(job / 'cancel.request')
                queue.validate_waiter_recovery(ticket, digest, job, cancelled=cancelled)
                if cancelled:
                    archive = queue.GPU_QUEUE_DIRECTORY / 'recovered'
                    if archive.is_symlink() or not archive.is_dir():
                        raise ValueError('대기 기록 보관 경로를 확인할 수 없습니다.')
                    queue.write_record_atomically(job / 'status.json', {'status':'cancelled', 'message':'종료된 대기 실행기의 중지 요청을 확인했습니다.'})
                    timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
                    destination = archive / f'{timestamp}-cancelled-waiter-{ticket.name}'
                    os.link(ticket, destination, follow_symlinks=False)
                    ticket.unlink()
                    return True
        finally:
            os.close(execution_fd)
        with queue.open_gpu_resume_log(job) as log:
            subprocess.Popen([sys.executable, str(Path(queue.__file__).resolve()), '--job-dir', str(job),
                              '--recover-ticket', str(ticket), '--recovery-fingerprint', digest,
                              '--recovery-lock-fd', str(fd)], stdout=log, stderr=subprocess.STDOUT,
                             cwd=queue.WORKFLOW_ROOT_DIRECTORY, start_new_session=True, pass_fds=(fd,))
        return True
    finally:
        os.close(fd)


def recover_foreign_waiters():
    """하나씩 잠금·상태를 확인한다. 검증 불가는 기존 순서와 기록을 유지한다."""
    started = []
    for ticket in queue.read_priority_tickets():
        try:
            if recover_waiter(ticket):
                started.append(ticket.name)
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return started


def start_gpu_queue_recovery_scheduler(stop_event, emit_trace, *, interval=10):
    """대기 실행기가 모두 종료됐을 때도 게이트웨이가 복구를 시도한다."""
    def run():
        while not stop_event.is_set():
            try:
                recovered = recover_foreign_waiters()
                if recovered:
                    emit_trace('gpu-queue-recovery', f'대기 기록 처리 {len(recovered)}건')
            except (OSError, ValueError, TypeError, RuntimeError) as error:
                emit_trace('gpu-queue-recovery-error', type(error).__name__)
            if stop_event.wait(interval):
                break
    thread = threading.Thread(target=run, name='gpu-queue-recovery', daemon=True)
    thread.start()
    return thread
