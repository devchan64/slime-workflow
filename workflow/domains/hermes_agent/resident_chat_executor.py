"""검증된 상주 GPU 예약을 공유하는 대화의 독립 실행과 취소."""
from datetime import datetime, timezone
from contextlib import contextmanager
from collections.abc import Iterator
import fcntl
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from typing import TextIO

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from workflow.common.generation_records import write_record_atomically
from workflow.common.gpu_job_queue import HERMES_PIDFD_GROUP_FLAG, stop_hermes_worker_process_group
from workflow.domains.hermes_agent.process_identity import SYSTEM_BOOT_ID_PATH, read_current_process_start_token
from workflow.domains.hermes_agent.job_records import (
    HERMES_SERVICE_NAME, WORKER_COMMAND_FILENAME, WORKER_STATUS_FILENAME,
    WORKER_QUEUED_STATE, WORKER_RUNNING_STATE, WORKER_CANCELLED_STATE, WORKER_COMPLETED_STATE, WORKER_FAILED_STATE,
)


# 부모가 자식의 프로세스 그룹을 확인하고 실행 상태를 기록한 뒤 보내는 한 바이트다.
RESIDENT_CHAT_START_SIGNAL = b'1'
OPENAI_CHAT_RESIDENT_ID = 'openai'
CHAT_CANCEL_REQUEST_FILENAME = 'cancel.request'
CHAT_CANCEL_TIMEOUT_SECONDS = 30
CHAT_CHILD_POLL_SECONDS = 0.25
CHAT_EXECUTION_LOCK_FILENAME = 'execution.lock'
CHAT_EXECUTOR_IDENTITY_FILENAME = 'resident-executor.json'


def _record_queued_chat(worker_job_directory: Path, executor_command_arguments: list[str], chat_resident_id: str) -> None:
    """대기 상태 기록에 실패하면 명령 파일만 남고 실행기는 시작하지 않는다."""
    worker_command_record = {'command': executor_command_arguments, 'service': HERMES_SERVICE_NAME}
    write_record_atomically(worker_job_directory / WORKER_COMMAND_FILENAME, worker_command_record)
    queue_status_message = 'OpenAI 대화 실행 준비' if chat_resident_id == OPENAI_CHAT_RESIDENT_ID else '상주 모델 사용권 대기'
    write_record_atomically(worker_job_directory / WORKER_STATUS_FILENAME, {
        'status': WORKER_QUEUED_STATE, 'message': queue_status_message,
    })


def _record_chat_failure(worker_job_directory: Path, chat_execution_error: BaseException) -> None:
    write_record_atomically(worker_job_directory / WORKER_STATUS_FILENAME, {
        'status': WORKER_FAILED_STATE, 'error': str(chat_execution_error),
    })


def launch_resident_chat(job_directory: str | Path, resident_id: str, session_id: str, *, log: TextIO) -> subprocess.Popen:
    """실행기 생성에 실패하면 대기 상태를 실패로 갱신하고 호출자에게 예외를 전달한다."""
    worker_job_directory = Path(job_directory).resolve(strict=True)
    executor_command_arguments = [
        sys.executable, str(Path(__file__).resolve()), str(worker_job_directory), resident_id, session_id,
    ]
    _record_queued_chat(worker_job_directory, executor_command_arguments, resident_id)
    try:
        return subprocess.Popen(
            executor_command_arguments, stdout=log, stderr=subprocess.STDOUT, cwd=ROOT, start_new_session=True,
        )
    except BaseException as chat_launch_error:
        _record_chat_failure(worker_job_directory, chat_launch_error)
        raise


@contextmanager
def _hold_chat_executor_lock(worker_job_directory: Path) -> Iterator[None]:
    """잠금 획득에 실패하면 기존 실행기 정보를 보존한다. 자식 정리가 끝날 때까지 잠금을 유지한다."""
    executor_lock_path = worker_job_directory / CHAT_EXECUTION_LOCK_FILENAME
    if executor_lock_path.is_symlink():
        raise ValueError('대화 실행 잠금 경로 오류')
    with executor_lock_path.open('a') as executor_lock_stream:
        fcntl.flock(executor_lock_stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        executor_identity_record = {
            'pid': os.getpid(),
            'pid_start_token': read_current_process_start_token(),
            'boot_id': SYSTEM_BOOT_ID_PATH.read_text().strip(),
        }
        write_record_atomically(worker_job_directory / CHAT_EXECUTOR_IDENTITY_FILENAME, executor_identity_record)
        yield


def _wait_for_chat_child(
    chat_child_process: subprocess.Popen, child_process_descriptor: int, cancel_request_path: Path,
) -> bool:
    """대기 중 취소를 확인했으면 True를 반환한다. 종료 유예 시간이 지나면 호출자가 프로세스 그룹을 정리한다."""
    while chat_child_process.poll() is None:
        if not cancel_request_path.exists():
            time.sleep(CHAT_CHILD_POLL_SECONDS)
            continue

        try:
            signal.pidfd_send_signal(child_process_descriptor, signal.SIGTERM, None, HERMES_PIDFD_GROUP_FLAG)
        except ProcessLookupError:
            # 취소를 확인한 직후 자식이 먼저 종료될 수 있다.
            pass
        try:
            chat_child_process.wait(timeout=CHAT_CANCEL_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            pass
        return True
    return False


def _record_chat_completion(
    worker_job_directory: Path, child_exit_code: int, *, cancellation_requested: bool,
) -> int:
    """취소는 자식의 정상 종료보다 우선한다. 실제 완료한 대화에만 완료 시각을 기록한다."""
    if cancellation_requested:
        chat_final_status = WORKER_CANCELLED_STATE
    else:
        chat_final_status = WORKER_COMPLETED_STATE if child_exit_code == 0 else WORKER_FAILED_STATE
    chat_completion_record = {'status': chat_final_status, 'exit_code': child_exit_code}
    if chat_final_status == WORKER_COMPLETED_STATE:
        chat_completion_record['completed_at'] = datetime.now(timezone.utc).isoformat()
    write_record_atomically(worker_job_directory / WORKER_STATUS_FILENAME, chat_completion_record)
    return 0 if chat_final_status == WORKER_COMPLETED_STATE else 1


def execute_resident_chat(job_directory, resident_id, session_id):
    directory = Path(job_directory).resolve(strict=True)
    with _hold_chat_executor_lock(directory):
        child = None
        pidfd = None
        gate_read = gate_write = None
        cancel_request_path = directory / CHAT_CANCEL_REQUEST_FILENAME
        signal.signal(signal.SIGTERM, lambda *_: cancel_request_path.touch())
        try:
            if cancel_request_path.exists():
                write_record_atomically(directory / WORKER_STATUS_FILENAME, {'status':WORKER_CANCELLED_STATE})
                return 0
            gate_read, gate_write = os.pipe()
            child = subprocess.Popen([sys.executable, str(ROOT / 'workflow/domains/hermes_agent/resident_chat_child.py'),
                str(directory), resident_id, session_id, str(os.getpid()), str(gate_read)],
                cwd=ROOT, pass_fds=(gate_read,), start_new_session=True)
            os.close(gate_read); gate_read = None
            pidfd = os.pidfd_open(child.pid)
            signal.pidfd_send_signal(pidfd, 0, None, HERMES_PIDFD_GROUP_FLAG)
            write_record_atomically(directory / WORKER_STATUS_FILENAME, {'status':WORKER_RUNNING_STATE})
            os.write(gate_write, RESIDENT_CHAT_START_SIGNAL)
            os.close(gate_write); gate_write = None
            cancellation_during_wait = _wait_for_chat_child(child, pidfd, cancel_request_path)
            stop_hermes_worker_process_group(child.pid, pidfd)
            child.wait()
            # 자식 종료와 그룹 정리 사이에 접수된 취소도 최종 상태에 반영한다.
            return _record_chat_completion(
                directory, child.returncode,
                cancellation_requested=cancellation_during_wait or cancel_request_path.exists(),
            )
        except BaseException as error:
            _record_chat_failure(directory, error)
            raise
        finally:
            for fd in (gate_read, gate_write):
                if fd is not None:
                    os.close(fd)
            if child is not None:
                if pidfd is not None:
                    stop_hermes_worker_process_group(child.pid, pidfd)
                    os.close(pidfd)
                elif child.poll() is None:
                    child.kill()
                child.wait()


def observe_resident_chat_status(directory, status):
    """실행기가 사라진 기록을 실행 중으로 표시하지 않고 확인 필요로 보존한다."""
    if not isinstance(status, dict) or status.get('status') not in (WORKER_QUEUED_STATE, WORKER_RUNNING_STATE):
        return status
    from workflow.common.gpu_job_queue import inspect_gpu_ticket_executor_identity
    from workflow.domains.hermes_agent.delegation_store import read_bounded_delegation_record
    try:
        identity = read_bounded_delegation_record(Path(directory) / CHAT_EXECUTOR_IDENTITY_FILENAME)
        if inspect_gpu_ticket_executor_identity(identity) == 'verified':
            return status
    except (OSError, ValueError, TypeError):
        pass
    return {'status':'unknown', 'message':'상주 대화 실행기 상태를 확인할 수 없습니다. 자동으로 재접수하지 않습니다.'}


if __name__ == '__main__':
    sys.exit(execute_resident_chat(*sys.argv[1:]))
