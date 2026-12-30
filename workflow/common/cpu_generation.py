"""CPU 생성기별 단일 실행 잠금, 독립 프로세스, 이력과 결과 전송."""
import base64
import fcntl
import json
import os
import re
import subprocess
import uuid
from datetime import datetime

from workflow.common.cpu_job_files import REQUEST, STATE, STOP, LOCK, LOG, RUNNING, FAILED, CHUNK
from workflow.common.generation_records import write_record_atomically
from workflow.common.generation_storage import resolve_generation_paths
from workflow.common.management_commands import JOB_STATUS_COMMAND
from workflow.common.generation_commands import (
    HISTORY_COMMAND_NAME, JOB_CANCEL_COMMAND, HISTORY_RESET_COMMAND, HISTORY_RESET_PREVIEW_COMMAND, HISTORY_DELETE_COMMAND,
)
from workflow.common.generation_cleanup import (
    delete_generation_job_files, describe_generation_cleanup, read_cleanup_confirmation,
)

ID_FORMAT = '%Y-%m-%d_%H-%M-%S-'
ID_PATTERN = re.compile(r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[0-9a-f]{8}')
ENV = dict(HIP_VISIBLE_DEVICES='', CUDA_VISIBLE_DEVICES='', HF_HUB_OFFLINE='1',
           OMP_NUM_THREADS='8', OPENBLAS_NUM_THREADS='1')



def exclusive(stream):
    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)


def submit(config, root, python, request, attachments=None):
    """입력 사본을 기록하고 두 잠금을 자식 프로세스에 넘긴다."""
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root.parent / config.SLOT).open('a') as slot:
        try:
            exclusive(slot)
        except BlockingIOError as error:
            raise ValueError('다른 CPU 작업이 끝난 뒤 실행하세요.') from error
        job = root / (datetime.now().strftime(ID_FORMAT) + uuid.uuid4().hex[:8])
        job.mkdir(mode=0o700)
        with (job / LOCK).open('a') as lock, (job / LOG).open('ab') as log:
            exclusive(lock)
            state = dict(request, id=job.name, status=RUNNING, processed=0, started=datetime.now().timestamp())
            try:
                for filename, data in (attachments or {}).items():
                    (job / filename).write_bytes(data)
                write_record_atomically(job / REQUEST, request)
                write_record_atomically(job / STATE, state)
                subprocess.Popen([str(python), '-m', config.WORKER, job.name],
                                 cwd=config.ROOT, env={**os.environ, **ENV}, start_new_session=True,
                                 stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                 pass_fds=(slot.fileno(), lock.fileno()))
            except OSError as error:
                write_record_atomically(job / STATE, dict(state, status=FAILED, error=str(error)))
                raise ValueError('CPU 생성 실행 준비에 실패했습니다.') from error
            return state


def status(job):
    """실행 중 기록이 남았으나 잠금이 풀렸다면 실행기 비정상 종료로 기록한다."""
    if job.is_symlink() or (job / STATE).is_symlink() or not (job / STATE).is_file():
        raise ValueError('CPU 생성 작업을 찾을 수 없습니다.')
    state = json.loads((job / STATE).read_text())
    if state['status'] == RUNNING:
        with (job / LOCK).open('a') as lock:
            try:
                exclusive(lock)
            except BlockingIOError:
                return dict(state, cancel_requested=(job / STOP).exists())
            state = json.loads((job / STATE).read_text())
            if state['status'] == RUNNING:
                state.update(status=FAILED, error='생성 실행기가 중단됐습니다. 작업 로그를 확인하세요.')
                write_record_atomically(job / STATE, state)
    return state


def archive_chunk(job, state, payload, filename):
    offset = payload.get('offset', 0)
    if type(offset) is not int or not 0 <= offset < state['bytes']:
        raise ValueError('다운로드 위치를 확인하세요.')
    with (job / filename).open('rb') as stream:
        stream.seek(offset)
        data = stream.read(CHUNK)
    return dict(data=base64.b64encode(data).decode(), total=state['bytes'], sha256=state['sha256'])


def cleanup(config, root, index, command, payload):
    """실행기와 공유하는 잠금을 얻어 관리 폴더와 상태를 삭제 직전에 재검증한다."""
    root.mkdir(parents=True, exist_ok=True)
    with (root.parent / config.SLOT).open('a') as slot:
        try:
            exclusive(slot)
        except BlockingIOError as error:
            raise ValueError('CPU 작업이 끝난 뒤 삭제하세요.') from error
        expected = None
        if command == HISTORY_DELETE_COMMAND:
            identifier = payload.get('id')
            if set(payload) != {'id'} or not isinstance(identifier, str) or not ID_PATTERN.fullmatch(identifier):
                raise ValueError('삭제 대상 ID를 확인하세요.')
            targets = [root / identifier]
        else:
            targets = sorted(path for path in root.iterdir() if ID_PATTERN.fullmatch(path.name))
            if command == HISTORY_RESET_PREVIEW_COMMAND:
                return describe_generation_cleanup(root, targets)
            expected = read_cleanup_confirmation(payload)
        indexes = [index / (target.name + '.json') for target in targets]
        return delete_generation_job_files(root, targets, indexes, expected)


def execute(config, command, payload, fields, result):
    root, index = resolve_generation_paths(config.ROOT, config.SERVICE)
    if command in (HISTORY_DELETE_COMMAND, HISTORY_RESET_PREVIEW_COMMAND, HISTORY_RESET_COMMAND):
        return cleanup(config, root, index, command, payload)
    if command == HISTORY_COMMAND_NAME and not payload:
        if not root.exists():
            return dict(jobs=[])
        # 같은 초에 접수한 작업도 임의 ID 순서가 아닌 실제 접수 순서로 보여 준다.
        jobs = [status(job) for job in root.iterdir()
                if ID_PATTERN.fullmatch(job.name) and not job.is_symlink() and (job / STATE).is_file()]
        return dict(jobs=sorted(jobs, key=lambda item: item['started'], reverse=True))
    fields = {JOB_STATUS_COMMAND: {'id'}, JOB_CANCEL_COMMAND: {'id'}, **fields}
    identifier = payload.get('id')
    if command not in fields or set(payload) - fields[command] or not isinstance(identifier, str) or not ID_PATTERN.fullmatch(identifier):
        raise ValueError('CPU 생성 작업 ID 또는 입력 필드를 확인하세요.')
    job = root / identifier
    state = status(job)
    if command == JOB_STATUS_COMMAND:
        return state
    if command == JOB_CANCEL_COMMAND:
        if state['status'] == RUNNING:
            (job / STOP).touch()
        return status(job)
    return result(job, state, command, payload)
