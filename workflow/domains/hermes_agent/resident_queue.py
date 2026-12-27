"""상주 모델을 공용 GPU 대기열에 한 번만 접수한다.

아직 사용자 명령에 공개하지 않는다. 접수 결과가 불확실하면 재접수하지 않는다.
"""
from workflow.common.gpu_job_contract import (
    GPU_EXECUTOR_VERIFIED,
    HERMES_SERVICE_NAME,
    WORKER_CANCELLED_STATE,
    WORKER_COMPLETED_STATE,
    WORKER_FAILED_STATE,
    WORKER_QUEUED_STATE,
    WORKER_RUNNING_STATE,
    WORKER_STATUS_FILENAME,
)
from workflow.common.hermes_model_routing import COMPLEX_MODEL
from workflow.domains.hermes_agent.gpu_handoff_contract import (
    MODEL_HEALTH_READY_STATUS,
    RESIDENT_CLEANUP_FILENAME,
    RESIDENT_EXECUTION_LOCK,
    RESIDENT_JSON_PATTERN,
    RESIDENT_LAUNCH_FILENAME,
    RESIDENT_LOG_FILENAME,
    RESIDENT_MODEL_DRAINING,
    RESIDENT_MODEL_LOADING,
    RESIDENT_MODEL_NOT_FOUND,
    RESIDENT_MODEL_QUEUED,
    RESIDENT_MODEL_READY,
    RESIDENT_MODEL_RELEASED,
    RESIDENT_MODEL_RUNNING,
    RESIDENT_MODEL_STOPPED,
    RESIDENT_MODEL_UNKNOWN,
    RESIDENT_QUEUE_LOCK,
    RESIDENT_RECOVERY_FILENAME,
    RESIDENT_RELEASE_REQUEST,
    RESIDENT_REQUEST_ACCEPTED,
    RESIDENT_REQUEST_RETRY,
    RESIDENT_REQUEST_DISPATCHING,
    RESIDENT_SOCKET_NAME,
    RESIDENT_STATUS_FILENAME,
    WORKER_REQUEST_FILENAME,
)
from contextlib import contextmanager, nullcontext
import fcntl
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys

from workflow.common.generation_records import write_record_atomically
from workflow.common.gpu_job_queue import launch_gpu_process
from workflow.domains.hermes_agent.delegation_store import read_bounded_delegation_record

ROOT = Path(__file__).resolve().parents[3]
RESIDENT_CANCEL_FILENAME = 'cancel.request'
ACTIVE_RESERVATION_DIRECTORY = 'active'
RESIDENT_ROOT_RELATIVE_PATH = '.local/hermes-agent/residents'
RESIDENT_WORKER_RELATIVE_PATH = 'workflow/domains/hermes_agent/resident_worker.py'
RESIDENT_ROOT = ROOT / RESIDENT_ROOT_RELATIVE_PATH
# 공식 프로필의 GPU 예약 소유자. SLIME 대화 파일을 생성하지 않는다.
DESKTOP_OWNER = 'ddbe16e82f585fd88f1b7a4a797f6303'
_ID = re.compile(r'[A-Za-z0-9_-]{8,80}\Z')
_SESSION = re.compile(r'[a-f0-9]{32}\Z')


@contextmanager
def _lock(root):
    if root.is_symlink():
        raise ValueError('상주 모델 경로 오류')
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(root / RESIDENT_QUEUE_LOCK, os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, 'a') as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError('상주 모델 잠금 형식 오류')
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def _resident_shutdown_confirmed(worker_record: object, resident_record: object) -> bool:
    """실행기가 실패로 기록한 작업도 정수 종료 코드가 0이고 모델이 멈췄으면 재접수를 허용한다."""
    if not isinstance(worker_record, dict) or not isinstance(resident_record, dict):
        return False
    if resident_record.get('status') != RESIDENT_MODEL_STOPPED:
        return False
    worker_state = worker_record.get('status')
    if worker_state == WORKER_COMPLETED_STATE:
        return True
    exit_code = worker_record.get('exit_code')
    return worker_state == WORKER_FAILED_STATE and type(exit_code) is int and exit_code == 0


def _record_accepted_recovery(failed_directory: Path, session_id: str, failed_id: str, retry_id: str) -> None:
    """재접수 확인 뒤에만 원래 작업에 후속 작업 ID를 남긴다."""
    recovery_record = {'session_id': session_id, 'failed_id': failed_id, 'retry_id': retry_id}
    write_record_atomically(failed_directory / RESIDENT_RECOVERY_FILENAME, recovery_record)


def enqueue_resident_once(
    request_id,
    session_id,
    *,
    root=RESIDENT_ROOT,
    launcher=launch_gpu_process,
    recovered_failure_id=None,
    queue_order_ns=None,
    dflash_enabled=None,
):
    if (
        not isinstance(request_id, str)
        or not _ID.fullmatch(request_id)
        or not isinstance(session_id, str)
        or not _SESSION.fullmatch(session_id)
    ):
        raise ValueError('상주 모델 접수 ID 또는 세션 ID 오류')
    if queue_order_ns is not None:
        import time
        if type(queue_order_ns) is not int or not 0 < queue_order_ns <= time.time_ns():
            raise ValueError('상주 모델 대기 순서 오류')
    root = Path(root)
    with _lock(root):
        directory = root / request_id
        if directory.is_symlink():
            raise ValueError('상주 모델 작업 경로 오류')
        if directory.exists():
            request = read_bounded_delegation_record(directory / WORKER_REQUEST_FILENAME)
            receipt = read_bounded_delegation_record(directory / RESIDENT_LAUNCH_FILENAME)
            if (not isinstance(request, dict) or request.get('model_profile') != COMPLEX_MODEL
                    or request.get('context') != {'session_id': session_id}
                    or not isinstance(receipt, dict) or receipt.get('id') != request_id
                    or receipt.get('state') not in (RESIDENT_REQUEST_DISPATCHING, RESIDENT_REQUEST_ACCEPTED)):
                raise ValueError('기존 상주 모델 접수가 일치하지 않습니다.')
            if recovered_failure_id is not None:
                if request.get('recovered_failure_id') != recovered_failure_id:
                    raise ValueError('재적재 원 실패 작업이 일치하지 않습니다.')
                previous = root / recovered_failure_id
                if previous.is_symlink() or not previous.is_dir():
                    raise ValueError('복구할 실패 상주 작업을 찾을 수 없습니다.')
                if receipt['state'] == RESIDENT_REQUEST_ACCEPTED:
                    _record_accepted_recovery(previous, session_id, recovered_failure_id, request_id)
            dispatch_pending = receipt['state'] == RESIDENT_REQUEST_DISPATCHING
            return {
                'state': RESIDENT_MODEL_UNKNOWN if dispatch_pending else RESIDENT_REQUEST_ACCEPTED,
                'id': request_id,
                'duplicate': True,
            }
        recovered_verified = recovered_failure_id is None
        # 다른 접수 ID라도 같은 세션의 상주 모델을 중복 적재하지 않는다.
        for previous in root.iterdir():
            if previous.name == RESIDENT_QUEUE_LOCK:
                continue
            if previous.is_symlink() or not previous.is_dir() or not _ID.fullmatch(previous.name):
                raise ValueError('기존 상주 모델 목록을 확인할 수 없습니다.')
            existing = read_bounded_delegation_record(previous / WORKER_REQUEST_FILENAME)
            if not isinstance(existing, dict) or not isinstance(existing.get('context'), dict):
                raise ValueError('기존 상주 모델 요청을 확인할 수 없습니다.')
            if existing['context'].get('session_id') != session_id:
                continue
            if previous.name == recovered_failure_id:
                if not inspect_failed_resident_cleanup(previous.name, session_id, root=root, _root_locked=True):
                    raise ValueError('실패한 상주 작업의 정리를 확인할 수 없습니다.')
                recovered_verified = True
                continue
            if _verified_clean_failure(previous, session_id):
                continue
            successor_id = _verified_recovery_successor(root, previous.name, session_id)
            if successor_id:
                successor = root / successor_id
                successor_status = read_bounded_delegation_record(successor / WORKER_STATUS_FILENAME)
                successor_resident = read_bounded_delegation_record(successor / RESIDENT_STATUS_FILENAME)
                if _resident_shutdown_confirmed(successor_status, successor_resident):
                    continue
            try:
                previous_status = read_bounded_delegation_record(previous / WORKER_STATUS_FILENAME)
                if (isinstance(previous_status, dict) and previous_status.get('status') == WORKER_CANCELLED_STATE
                        and type(existing.get('queue_order_ns')) is int and existing['queue_order_ns'] > 0
                        and verify_cancelled_resident_cleanup(previous, previous_status)):
                    continue
                previous_resident = read_bounded_delegation_record(previous / RESIDENT_STATUS_FILENAME)
            except (OSError, ValueError):
                raise ValueError('이 세션의 기존 상주 모델 종료를 확인할 수 없습니다.')
            if not _resident_shutdown_confirmed(previous_status, previous_resident):
                raise ValueError('이 세션의 기존 상주 모델이 종료되지 않았습니다.')
        if not recovered_verified:
            raise ValueError('복구할 실패 상주 작업을 찾을 수 없습니다.')
        def launch_verified():
            directory.mkdir(mode=0o700)
            request = {'model_profile': COMPLEX_MODEL, 'context': {'session_id': session_id}, 'release_token': secrets.token_hex(16)}
            if dflash_enabled is not None:
                request['dflash_enabled'] = dflash_enabled
            if queue_order_ns is not None:
                request['queue_order_ns'] = queue_order_ns
            if recovered_failure_id is not None:
                request['recovered_failure_id'] = recovered_failure_id
            write_record_atomically(directory / WORKER_REQUEST_FILENAME, request)
            receipt = {'id': request_id, 'state': RESIDENT_REQUEST_DISPATCHING}
            write_record_atomically(directory / RESIDENT_LAUNCH_FILENAME, receipt)
            with (directory / RESIDENT_LOG_FILENAME).open('a', encoding='utf-8') as log:
                launcher([sys.executable, str(ROOT / RESIDENT_WORKER_RELATIVE_PATH), str(directory.resolve())],
                         directory, HERMES_SERVICE_NAME, stdout=log, stderr=subprocess.STDOUT,
                         start_new_session=True, cwd=ROOT)
            write_record_atomically(directory / RESIDENT_LAUNCH_FILENAME, {'id': request_id, 'state': RESIDENT_REQUEST_ACCEPTED})
            if recovered_failure_id is not None:
                _record_accepted_recovery(root / recovered_failure_id, session_id, recovered_failure_id, request_id)
            return True
        if recovered_failure_id is not None:
            if not inspect_failed_resident_cleanup(recovered_failure_id, session_id, root=root, _root_locked=True, _on_verified=launch_verified):
                raise ValueError('실패한 상주 작업의 정리를 확인할 수 없습니다.')
        else:
            launch_verified()
        return {'state': RESIDENT_REQUEST_ACCEPTED, 'id': request_id, 'duplicate': False}


def request_resident_release(request_id, session_id, *, root=RESIDENT_ROOT, release_condition_check=None):
    """공용 예약과 작업자 신원이 확인된 상주 모델에만 정상 종료를 요청한다."""
    from workflow.common import gpu_job_queue
    from workflow.domains.hermes_agent.writer_reservation import hold_writer_reservation_queue_lock
    if (
        not isinstance(request_id, str)
        or not _ID.fullmatch(request_id)
        or not isinstance(session_id, str)
        or not _SESSION.fullmatch(session_id)
    ):
        raise ValueError('상주 모델 접수 ID 또는 세션 ID 오류')
    root = Path(root)
    with _lock(root):
        directory = root / request_id
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError('상주 모델 작업 경로 오류')
        request = read_bounded_delegation_record(directory / WORKER_REQUEST_FILENAME)
        receipt = read_bounded_delegation_record(directory / RESIDENT_LAUNCH_FILENAME)
        status = read_bounded_delegation_record(directory / RESIDENT_STATUS_FILENAME)
        token = request.get('release_token') if isinstance(request, dict) else None
        if (not isinstance(request, dict) or request.get('model_profile') != COMPLEX_MODEL
                or request.get('context') != {'session_id': session_id} or not isinstance(token, str)
                or not re.fullmatch(r'[a-f0-9]{32}', token) or receipt != {'id': request_id, 'state': RESIDENT_REQUEST_ACCEPTED}
                or not isinstance(status, dict) or status.get('model') != COMPLEX_MODEL
                or status.get('status') not in (RESIDENT_MODEL_READY, RESIDENT_MODEL_DRAINING) or type(status.get('worker_pid')) is not int):
            raise ValueError('상주 모델의 요청 또는 실행 상태를 확인할 수 없습니다.')
        with hold_writer_reservation_queue_lock() as active_root:
            matches = []
            for path in active_root.glob(RESIDENT_JSON_PATTERN):
                record = read_bounded_delegation_record(path)
                if not isinstance(record, dict) or not isinstance(record.get('path'), str) or not isinstance(record.get('service'), str):
                    raise ValueError('GPU 예약 목록을 확인할 수 없습니다.')
                if record['path'] == str(directory.resolve()):
                    matches.append(record)
            if len(matches) != 1 or matches[0]['service'] != HERMES_SERVICE_NAME or matches[0].get('worker_pgid') != status['worker_pid']:
                raise ValueError('상주 모델의 GPU 예약을 확인할 수 없습니다.')
            record = matches[0]
            if gpu_job_queue.inspect_gpu_ticket_executor_identity(record) != GPU_EXECUTOR_VERIFIED:
                raise ValueError('GPU 예약 실행기를 확인할 수 없습니다.')
            descriptor = gpu_job_queue.open_verified_hermes_process_group(record)
            if descriptor is None:
                raise ValueError('상주 모델 작업자 신원을 확인할 수 없습니다.')
            try:
                if release_condition_check is not None and release_condition_check(active_root, record) is not True:
                    return {'state': 'deferred', 'id': request_id}
                release_path = directory / RESIDENT_RELEASE_REQUEST
                if release_path.is_symlink():
                    raise ValueError('상주 모델 종료 요청 경로 오류')
                write_record_atomically(release_path, {'token': token})
            finally:
                os.close(descriptor)
        return {'state': 'requested', 'id': request_id}


def _healthy_resident_socket(directory):
    from workflow.domains.hermes_agent.resident_client import connect_resident_socket
    client = connect_resident_socket(directory, RESIDENT_SOCKET_NAME, timeout=2)
    try:
        client.sendall(b'GET /health HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n')
        response = http.client.HTTPResponse(client)
        response.begin()
        if response.status != 200:
            return False
        return json.loads(response.read(4097)).get('status') == MODEL_HEALTH_READY_STATUS
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        return False
    finally:
        client.close()


def _server_is_child(server_pid, worker_pid):
    if type(server_pid) is not int or server_pid <= 1 or type(worker_pid) is not int:
        return False
    try:
        fields = Path(f'/proc/{server_pid}/stat').read_text().rpartition(') ')[2].split()
        return fields[0] not in ('Z', 'X') and int(fields[1]) == worker_pid
    except (OSError, ValueError, IndexError):
        return False


def _recoverable_terminal_status(directory, status, *, check_pids=True):
    if not isinstance(status, dict):
        return False
    if status.get('status') == WORKER_FAILED_STATE:
        return type(status.get('exit_code')) is int and status['exit_code'] != 0
    marker = directory / RESIDENT_CANCEL_FILENAME
    if status.get('status') != WORKER_CANCELLED_STATE or marker.is_symlink() or not marker.is_file():
        return False
    resident = read_bounded_delegation_record(directory / RESIDENT_STATUS_FILENAME)
    if not isinstance(resident, dict) or resident.get('model') != COMPLEX_MODEL:
        return False
    for key in ('worker_pid', 'server_pid'):
        pid = resident.get(key)
        if type(pid) is not int or pid <= 1:
            return False
        if not check_pids:
            continue
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            continue
        return False
    return True


def inspect_failed_resident_cleanup(request_id, session_id, *, root=RESIDENT_ROOT, gpu_idle=None, _root_locked=False, _on_verified=None):
    """실패한 상주 실행기의 종료와 대기열·예약 부재를 읽기 전용으로 확인한다."""
    from workflow.common import gpu_job_queue
    from workflow.domains.hermes_agent.writer_reservation import hold_writer_reservation_queue_lock
    from workflow.domains.hermes_agent.gpu_handoff_kimodo import _gpu_idle_fresh
    if (
        not isinstance(request_id, str)
        or not _ID.fullmatch(request_id)
        or not isinstance(session_id, str)
        or not _SESSION.fullmatch(session_id)
    ):
        raise ValueError('상주 모델 접수 ID 또는 세션 ID 오류')
    idle = gpu_idle or _gpu_idle_fresh
    root = Path(root)
    try:
        if root.is_symlink() or not root.is_dir():
            return False
        with nullcontext() if _root_locked else _lock(root):
            directory = root / request_id
            if directory.is_symlink() or not directory.is_dir():
                return False
            request = read_bounded_delegation_record(directory / WORKER_REQUEST_FILENAME)
            launch = read_bounded_delegation_record(directory / RESIDENT_LAUNCH_FILENAME)
            if (not isinstance(request, dict) or request.get('model_profile') != COMPLEX_MODEL
                    or request.get('context') != {'session_id': session_id}
                    or launch != {'id': request_id,'state': RESIDENT_REQUEST_ACCEPTED}):
                return False
            descriptor = os.open(directory / RESIDENT_EXECUTION_LOCK, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(descriptor, 'r') as lock:
                if not stat.S_ISREG(os.fstat(lock.fileno()).st_mode):
                    return False
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    return False
                status = read_bounded_delegation_record(directory / WORKER_STATUS_FILENAME)
                if not _recoverable_terminal_status(directory, status):
                    return False
                target = str(directory.resolve())
                with hold_writer_reservation_queue_lock() as active_root:
                    for path in list(active_root.glob(RESIDENT_JSON_PATTERN)) + list(gpu_job_queue.GPU_QUEUE_DIRECTORY.glob(RESIDENT_JSON_PATTERN)):
                        record = read_bounded_delegation_record(path)
                        if not isinstance(record, dict) or not isinstance(record.get('path'), str):
                            return False
                        if record['path'] == target:
                            return False
                    if idle() is not True or read_bounded_delegation_record(directory / WORKER_STATUS_FILENAME) != status:
                        return False
                    return True if _on_verified is None else _on_verified()
    except (OSError, ValueError, TypeError):
        return False


def verify_cancelled_resident_cleanup(resident_job_directory, expected_status_record):
    """시작 전 취소된 실행기의 잠금과 공용 티켓·예약이 모두 사라졌는지 확인한다."""
    from workflow.common import gpu_job_queue
    from workflow.common.gpu_chat_admission import hold_gpu_queue_lock
    try:
        cancellation_path = resident_job_directory / RESIDENT_CANCEL_FILENAME
        resident_status_path = resident_job_directory / RESIDENT_STATUS_FILENAME
        if (
            cancellation_path.is_symlink()
            or not cancellation_path.is_file()
            or resident_status_path.exists()
            or resident_status_path.is_symlink()
        ):
            return False
        queue_root_directory = Path(gpu_job_queue.GPU_QUEUE_DIRECTORY)
        if queue_root_directory.is_symlink() or not queue_root_directory.is_dir():
            return False
        execution_lock_descriptor = os.open(resident_job_directory / RESIDENT_EXECUTION_LOCK, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(execution_lock_descriptor, 'r') as execution_lock_stream:
            if not stat.S_ISREG(os.fstat(execution_lock_stream.fileno()).st_mode):
                return False
            try:
                fcntl.flock(execution_lock_stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return False
            with hold_gpu_queue_lock(queue_root_directory):
                active_reservation_directory = queue_root_directory / ACTIVE_RESERVATION_DIRECTORY
                if active_reservation_directory.is_symlink() or not active_reservation_directory.is_dir():
                    return False
                queue_record_paths = list(active_reservation_directory.glob(RESIDENT_JSON_PATTERN)) + list(queue_root_directory.glob(RESIDENT_JSON_PATTERN))
                if len(queue_record_paths) > 1000:
                    return False
                for queue_record_path in queue_record_paths:
                    queue_record_value = read_bounded_delegation_record(queue_record_path)
                    if not isinstance(queue_record_value, dict) or not isinstance(queue_record_value.get('path'), str):
                        return False
                    if Path(queue_record_value['path']).resolve() == resident_job_directory.resolve():
                        return False
                return (not resident_status_path.exists() and not resident_status_path.is_symlink()
                        and read_bounded_delegation_record(resident_job_directory / WORKER_STATUS_FILENAME) == expected_status_record)
    except (OSError, ValueError, TypeError, RuntimeError):
        return False


def inspect_resident(request_id, session_id, *, root=RESIDENT_ROOT):
    """예약, 소유 프로세스 및 헬스를 대조해 현재 상주 상태를 관측한다."""
    from workflow.common import gpu_job_queue
    from workflow.domains.hermes_agent.writer_reservation import hold_writer_reservation_queue_lock
    if (
        not isinstance(request_id, str)
        or not _ID.fullmatch(request_id)
        or not isinstance(session_id, str)
        or not _SESSION.fullmatch(session_id)
    ):
        raise ValueError('상주 모델 접수 ID 또는 세션 ID 오류')
    root = Path(root)
    with _lock(root):
        directory = root / request_id
        try:
            directory.lstat()
        except FileNotFoundError:
            return {'state': RESIDENT_MODEL_NOT_FOUND}
        if directory.is_symlink() or not directory.is_dir():
            return {'state': RESIDENT_MODEL_UNKNOWN}
        try:
            request = read_bounded_delegation_record(directory / WORKER_REQUEST_FILENAME)
            receipt = read_bounded_delegation_record(directory / RESIDENT_LAUNCH_FILENAME)
            if (not isinstance(request, dict) or request.get('model_profile') != COMPLEX_MODEL
                    or request.get('context') != {'session_id': session_id} or not isinstance(receipt, dict)
                    or receipt.get('id') != request_id or receipt.get('state') not in (RESIDENT_REQUEST_DISPATCHING, RESIDENT_REQUEST_ACCEPTED)):
                return {'state': RESIDENT_MODEL_UNKNOWN}
            if receipt['state'] == RESIDENT_REQUEST_DISPATCHING:
                return {'state': RESIDENT_MODEL_UNKNOWN}
            queue_status = read_bounded_delegation_record(directory / WORKER_STATUS_FILENAME)
            if not isinstance(queue_status, dict):
                return {'state': RESIDENT_MODEL_UNKNOWN}
            state = queue_status.get('status')
            if state == WORKER_QUEUED_STATE:
                return {'state': RESIDENT_MODEL_QUEUED}
            if (state == WORKER_CANCELLED_STATE and type(request.get('queue_order_ns')) is int
                    and request['queue_order_ns'] > 0 and verify_cancelled_resident_cleanup(directory, queue_status)):
                return {'state': RESIDENT_MODEL_RELEASED}
            if state not in (WORKER_RUNNING_STATE, WORKER_COMPLETED_STATE, WORKER_FAILED_STATE, WORKER_CANCELLED_STATE):
                return {'state': RESIDENT_MODEL_UNKNOWN}
            try:
                status = read_bounded_delegation_record(directory / RESIDENT_STATUS_FILENAME)
            except FileNotFoundError:
                return {'state': RESIDENT_MODEL_RUNNING if state == WORKER_RUNNING_STATE else RESIDENT_MODEL_UNKNOWN}
            if not isinstance(status, dict) or status.get('model') != COMPLEX_MODEL:
                return {'state': RESIDENT_MODEL_UNKNOWN}
            healthy = _healthy_resident_socket(directory) if state == WORKER_RUNNING_STATE and status.get('status') == RESIDENT_MODEL_READY else False
            with hold_writer_reservation_queue_lock() as active_root:
                if read_bounded_delegation_record(directory / RESIDENT_STATUS_FILENAME) != status:
                    return {'state': RESIDENT_MODEL_UNKNOWN}
                matches = []
                for path in active_root.glob(RESIDENT_JSON_PATTERN):
                    record = read_bounded_delegation_record(path)
                    if not isinstance(record, dict) or not isinstance(record.get('path'), str) or not isinstance(record.get('service'), str):
                        return {'state': RESIDENT_MODEL_UNKNOWN}
                    if record['path'] == str(directory.resolve()):
                        matches.append(record)
                if not matches and _resident_shutdown_confirmed(queue_status, status):
                    return {'state': RESIDENT_MODEL_RELEASED}
                if not matches and state == WORKER_RUNNING_STATE and status.get('status') == RESIDENT_MODEL_STOPPED:
                    # 작업 상태를 읽은 뒤 예약이 정리되는 경우의 일시적인 관측이다.
                    latest = read_bounded_delegation_record(directory / WORKER_STATUS_FILENAME)
                    if isinstance(latest, dict) and latest.get('status') == WORKER_COMPLETED_STATE:
                        return {'state': RESIDENT_MODEL_RELEASED}
                    return {'state': RESIDENT_MODEL_RUNNING}
                if len(matches) != 1 or matches[0]['service'] != HERMES_SERVICE_NAME:
                    return {'state': RESIDENT_MODEL_UNKNOWN}
                record = matches[0]
                if (record.get('worker_pgid') != status.get('worker_pid')
                        or gpu_job_queue.inspect_gpu_ticket_executor_identity(record) != GPU_EXECUTOR_VERIFIED):
                    return {'state': RESIDENT_MODEL_UNKNOWN}
                release_request_path = directory / RESIDENT_RELEASE_REQUEST
                if release_request_path.exists() or release_request_path.is_symlink():
                    # 작업자가 draining 상태를 게시하기 전에도 새 접수를 보류한다.
                    return {'state': RESIDENT_MODEL_RUNNING}
                if status.get('status') == RESIDENT_MODEL_STOPPED and state in (WORKER_RUNNING_STATE, WORKER_COMPLETED_STATE):
                    # 서버는 정상 종료했고 실행기가 최종 상태와 예약을 정리 중이다.
                    return {'state': RESIDENT_MODEL_RUNNING}
                descriptor = gpu_job_queue.open_verified_hermes_process_group(record)
                if descriptor is None:
                    return {'state': RESIDENT_MODEL_UNKNOWN}
                try:
                    if (
                        state != WORKER_RUNNING_STATE
                        or status.get('status') in (RESIDENT_MODEL_LOADING, RESIDENT_MODEL_DRAINING, RESIDENT_MODEL_STOPPED)
                    ):
                        return {'state': RESIDENT_MODEL_RUNNING}
                    offload = status.get('offload')
                    match = re.fullmatch(r'offloaded (\d+)/(\d+) layers to GPU', offload) if isinstance(offload, str) else None
                    if (status.get('status') != RESIDENT_MODEL_READY or not match or int(match.group(1)) <= 0
                            or match.group(1) != match.group(2) or not _server_is_child(status.get('server_pid'), status.get('worker_pid'))
                            or not healthy):
                        return {'state': RESIDENT_MODEL_UNKNOWN}
                    return {
                        'state': RESIDENT_MODEL_READY,
                        'model': COMPLEX_MODEL,
                        'dflash': status.get('dflash') is True,
                        'gpu_loaded': True,
                        'reservation_verified': True,
                    }
                finally:
                    os.close(descriptor)
        except (OSError, ValueError, TypeError):
            return {'state': RESIDENT_MODEL_UNKNOWN}


@contextmanager
def hold_verified_resident_lease(request_id, session_id, *, root=RESIDENT_ROOT):
    """같은 세션의 확인된 GPU 예약에 사용권을 얻고 수명 내내 보유한다."""
    from workflow.domains.hermes_agent.resident_client import hold_resident_lease
    if inspect_resident(request_id, session_id, root=root).get('state') != RESIDENT_MODEL_READY:
        raise ValueError('사용 가능한 상주 모델을 확인할 수 없습니다.')
    with hold_resident_lease(Path(root) / request_id):
        if inspect_resident(request_id, session_id, root=root).get('state') != RESIDENT_MODEL_READY:
            raise ValueError('상주 모델 사용권을 얻는 중 상태가 변경되었습니다.')
        yield


def _verified_recovery_successor(root, failed_id, session_id):
    try:
        failed = root / failed_id
        marker = read_bounded_delegation_record(failed / RESIDENT_RECOVERY_FILENAME)
        if (not isinstance(marker, dict) or set(marker) != {'session_id','failed_id','retry_id'}
                or marker['session_id'] != session_id or marker['failed_id'] != failed_id
                or not isinstance(marker['retry_id'], str) or not _ID.fullmatch(marker['retry_id'])
                or marker['retry_id'] == failed_id):
            return None
        successor = root / marker['retry_id']
        if successor.is_symlink() or not successor.is_dir():
            return None
        request = read_bounded_delegation_record(successor / WORKER_REQUEST_FILENAME)
        launch = read_bounded_delegation_record(successor / RESIDENT_LAUNCH_FILENAME)
        if (not isinstance(request, dict) or request.get('model_profile') != COMPLEX_MODEL
                or request.get('context') != {'session_id': session_id} or request.get('recovered_failure_id') != failed_id
                or launch != {'id': marker['retry_id'], 'state': RESIDENT_REQUEST_ACCEPTED}):
            return None
        return marker['retry_id']
    except (OSError, ValueError, TypeError):
        return None


def _failed_cleanup_snapshot(directory, session_id):
    """실패 실행의 불변 식별 기록만 복구 증명에 묶는다."""
    request = read_bounded_delegation_record(directory / WORKER_REQUEST_FILENAME)
    launch = read_bounded_delegation_record(directory / RESIDENT_LAUNCH_FILENAME)
    status = read_bounded_delegation_record(directory / WORKER_STATUS_FILENAME)
    if (not isinstance(request, dict) or request.get('model_profile') != COMPLEX_MODEL
            or request.get('context') != {'session_id': session_id}
            or launch != {'id': directory.name, 'state': RESIDENT_REQUEST_ACCEPTED}
            or not _recoverable_terminal_status(directory, status, check_pids=False)):
        return None
    return {'session_id': session_id, 'id': directory.name,
            'request': request, 'launch': launch, 'status': status}


def _verified_clean_failure(directory, session_id):
    try:
        if directory.is_symlink() or not directory.is_dir(): return False
        marker = read_bounded_delegation_record(directory / RESIDENT_CLEANUP_FILENAME)
        snapshot = _failed_cleanup_snapshot(directory, session_id)
        if snapshot is None or marker != snapshot: return False
        fd = os.open(directory / RESIDENT_EXECUTION_LOCK, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'r') as lock:
            if not stat.S_ISREG(os.fstat(lock.fileno()).st_mode): return False
            try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError: return False
            return _failed_cleanup_snapshot(directory, session_id) == marker
    except (OSError, ValueError, TypeError):
        return False


def recover_clean_failed_residents(session_id, *, root=RESIDENT_ROOT):
    """GPU 유휴, 실행기 종료, 예약 부재가 함께 확인된 실패만 복구한다."""
    if not isinstance(session_id, str) or not _SESSION.fullmatch(session_id):
        raise ValueError('대화 세션 ID 오류')
    root = Path(root)
    if not root.exists(): return 0
    recovered = 0
    with _lock(root):
        for directory in root.iterdir():
            if directory.name == RESIDENT_QUEUE_LOCK: continue
            if directory.is_symlink() or not directory.is_dir() or not _ID.fullmatch(directory.name):
                raise ValueError('상주 모델 목록을 확인할 수 없습니다.')
            request = read_bounded_delegation_record(directory / WORKER_REQUEST_FILENAME)
            if not isinstance(request, dict) or not isinstance(request.get('context'), dict):
                raise ValueError('상주 모델 요청을 확인할 수 없습니다.')
            if request['context'].get('session_id') != session_id or _verified_clean_failure(directory, session_id): continue
            def save():
                snapshot = _failed_cleanup_snapshot(directory, session_id)
                if snapshot is None: return False
                write_record_atomically(directory / RESIDENT_CLEANUP_FILENAME, snapshot)
                return True
            if inspect_failed_resident_cleanup(directory.name, session_id, root=root, _root_locked=True, _on_verified=save):
                recovered += 1
    return recovered

def find_session_resident(session_id, *, root=RESIDENT_ROOT):
    """같은 세션의 유일한 활성 상주 모델을 찾는다. 모호하면 새 모델을 띄우지 않는다."""
    if not isinstance(session_id, str) or not _SESSION.fullmatch(session_id):
        raise ValueError('대화 세션 ID 오류')
    root = Path(root)
    if root.is_symlink():
        raise ValueError('상주 모델 경로 오류')
    if not root.exists():
        return None
    if not root.is_dir():
        raise ValueError('상주 모델 경로 오류')
    candidates = []
    for directory in root.iterdir():
        if directory.name == RESIDENT_QUEUE_LOCK:
            continue
        if directory.is_symlink() or not directory.is_dir() or not _ID.fullmatch(directory.name):
            raise ValueError('상주 모델 목록을 확인할 수 없습니다.')
        request = read_bounded_delegation_record(directory / WORKER_REQUEST_FILENAME)
        if not isinstance(request, dict) or not isinstance(request.get('context'), dict):
            raise ValueError('상주 모델 요청을 확인할 수 없습니다.')
        if request['context'].get('session_id') != session_id:
            continue
        state = inspect_resident(directory.name, session_id, root=root).get('state')
        if state in (RESIDENT_MODEL_QUEUED, RESIDENT_MODEL_RUNNING, RESIDENT_MODEL_READY):
            candidates.append(directory.name)
        elif state != RESIDENT_MODEL_RELEASED and not _verified_clean_failure(directory, session_id) and not _verified_recovery_successor(root, directory.name, session_id):
            raise ValueError('이 세션의 상주 모델 상태를 확인할 수 없습니다.')
    if len(candidates) > 1:
        raise ValueError('이 세션의 상주 모델이 둘 이상입니다. 상태를 확인하세요.')
    return candidates[0] if candidates else None


def ensure_no_other_active_residents(resident_id, *, root=RESIDENT_ROOT):
    """양도 승인 잠금 아래에서 다른 세션의 대기·실행 접수를 거부한다."""
    root = Path(root)
    if not root.exists():
        raise ValueError('상주 모델 목록을 확인할 수 없습니다.')
    with _lock(root):
        for directory in root.iterdir():
            if directory.name == RESIDENT_QUEUE_LOCK:
                continue
            if directory.is_symlink() or not directory.is_dir() or not _ID.fullmatch(directory.name):
                raise ValueError('상주 모델 목록을 확인할 수 없습니다.')
            if directory.name == resident_id:
                continue
            receipt = read_bounded_delegation_record(directory / RESIDENT_LAUNCH_FILENAME)
            if not isinstance(receipt, dict) or receipt.get('id') != directory.name or receipt.get('state') != RESIDENT_REQUEST_ACCEPTED:
                raise ValueError('다른 상주 모델의 접수 상태를 확인할 수 없습니다.')
            status = read_bounded_delegation_record(directory / WORKER_STATUS_FILENAME)
            if (
                not isinstance(status, dict)
                or status.get('status') not in (WORKER_QUEUED_STATE, WORKER_RUNNING_STATE, WORKER_COMPLETED_STATE, WORKER_FAILED_STATE, WORKER_CANCELLED_STATE)
            ):
                raise ValueError('다른 상주 모델의 실행 상태를 확인할 수 없습니다.')
            if status['status'] in (WORKER_QUEUED_STATE,WORKER_RUNNING_STATE):
                raise ValueError('다른 상주 모델이 대기 또는 실행 중입니다. 해당 작업이 끝난 뒤 다시 검토하세요.')


def cancel_unused_queued_resident(chat_session_identifier, chat_request_identifier, queue_order_nanoseconds, *, root=None):
    """취소한 대화가 만든 미실행 상주 작업만 GPU 예약과 원자적으로 취소한다."""
    from workflow.common import gpu_job_queue
    from workflow.common.gpu_chat_admission import derive_chat_resident_identifier, hold_gpu_queue_lock
    resident_root_directory = Path(root) if root is not None else RESIDENT_ROOT
    if not resident_root_directory.exists():
        return False
    if resident_root_directory != gpu_job_queue.WORKFLOW_ROOT_DIRECTORY / RESIDENT_ROOT_RELATIVE_PATH:
        raise ValueError('상주 모델과 공용 대기열 경로가 일치하지 않습니다.')
    if type(queue_order_nanoseconds) is not int or queue_order_nanoseconds <= 0:
        raise ValueError('취소할 대화의 접수 순서 오류')
    resident_request_identifier = derive_chat_resident_identifier(chat_session_identifier, chat_request_identifier)
    resident_job_directory = resident_root_directory / resident_request_identifier
    with _lock(resident_root_directory):
        if resident_job_directory.is_symlink() or not resident_job_directory.is_dir():
            return False
        resident_request_record = read_bounded_delegation_record(resident_job_directory / WORKER_REQUEST_FILENAME)
        resident_launch_record = read_bounded_delegation_record(resident_job_directory / RESIDENT_LAUNCH_FILENAME)
        if (not isinstance(resident_request_record, dict) or resident_request_record.get('model_profile') != COMPLEX_MODEL
                or resident_request_record.get('context') != {'session_id': chat_session_identifier}
                or type(resident_request_record.get('queue_order_ns')) is not int
                or resident_request_record['queue_order_ns'] != queue_order_nanoseconds
                or resident_launch_record != {'id': resident_request_identifier, 'state': RESIDENT_REQUEST_ACCEPTED}):
            return False
        queue_root_directory = Path(gpu_job_queue.GPU_QUEUE_DIRECTORY)
        if queue_root_directory.is_symlink() or not queue_root_directory.is_dir():
            return False
        with hold_gpu_queue_lock(queue_root_directory):
            active_reservation_directory = queue_root_directory / ACTIVE_RESERVATION_DIRECTORY
            if active_reservation_directory.is_symlink() or not active_reservation_directory.is_dir():
                return False
            resident_status_record = read_bounded_delegation_record(resident_job_directory / WORKER_STATUS_FILENAME)
            if not isinstance(resident_status_record, dict) or resident_status_record.get('status') != WORKER_QUEUED_STATE:
                return False
            active_reservation_paths = list(active_reservation_directory.glob(RESIDENT_JSON_PATTERN))
            if len(active_reservation_paths) > 1000:
                return False
            for active_reservation_path in active_reservation_paths:
                active_reservation_record = read_bounded_delegation_record(active_reservation_path)
                if not isinstance(active_reservation_record, dict) or not isinstance(active_reservation_record.get('path'), str):
                    return False
                if Path(active_reservation_record['path']).resolve() == resident_job_directory.resolve():
                    return False
            cancellation_path = resident_job_directory / RESIDENT_CANCEL_FILENAME
            cancellation_descriptor = os.open(cancellation_path, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
            with os.fdopen(cancellation_descriptor, 'w') as cancellation_stream:
                if not stat.S_ISREG(os.fstat(cancellation_stream.fileno()).st_mode):
                    raise ValueError('상주 모델 취소 기록 오류')
            return True


def ensure_session_resident(
    session_id,
    request_id,
    *,
    root=RESIDENT_ROOT,
    handoff_store=None,
    launcher=launch_gpu_process,
    queue_order_ns=None,
    runtime_prevalidated=False,
    defer_runtime_validation=False,
    dflash_enabled=None,
):
    """사용자가 선택한 3.8 대화의 상주 모델을 한 번만 접수한다."""
    import hashlib
    from workflow.domains.hermes_agent.gpu_handoff_store import GpuHandoffStore
    if not isinstance(request_id, str) or not _ID.fullmatch(request_id):
        raise ValueError('대화 접수 ID 오류')
    def ensure():
        existing = find_session_resident(session_id, root=root)
        if existing:
            return {'state': RESIDENT_REQUEST_ACCEPTED, 'id': existing, 'duplicate': True}
        resident_id = 'start_' + hashlib.sha256((session_id + ':' + request_id).encode()).hexdigest()
        if queue_order_ns is not None:
            from workflow.common import gpu_job_queue
            from workflow.common.gpu_chat_admission import begin_chat_admission
            from workflow.domains.hermes_agent.service import validate_hermes_runtime_ready
            if Path(root) != gpu_job_queue.WORKFLOW_ROOT_DIRECTORY / RESIDENT_ROOT_RELATIVE_PATH:
                raise ValueError('공용 대기열과 상주 모델 저장소가 일치하지 않습니다.')
            # 준비되지 않은 실행기를 먼저 접수하면 실패 기록이 재시도를 막는다.
            if not runtime_prevalidated:
                if defer_runtime_validation:
                    return {'state': RESIDENT_REQUEST_RETRY, 'id': resident_id}
                validate_hermes_runtime_ready(COMPLEX_MODEL)
            begin_chat_admission(gpu_job_queue.GPU_QUEUE_DIRECTORY, session_id, request_id, queue_order_ns)
        return enqueue_resident_once(resident_id, session_id, root=root, launcher=launcher, queue_order_ns=queue_order_ns, dflash_enabled=dflash_enabled)
    return (handoff_store or GpuHandoffStore()).run_without_open_session_handoff(session_id, ensure, all_sessions=True)
