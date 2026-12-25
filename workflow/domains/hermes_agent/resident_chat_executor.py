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
CHAT_CHILD_SCRIPT_PATH = Path('workflow/domains/hermes_agent/resident_chat_child.py')
CHAT_CANCEL_REQUEST_FILENAME = 'cancel.request'
CHAT_CANCEL_TIMEOUT_SECONDS = 30
CHAT_CHILD_POLL_SECONDS = 0.25
CHAT_EXECUTION_LOCK_FILENAME = 'execution.lock'
CHAT_EXECUTOR_IDENTITY_FILENAME = 'resident-executor.json'
CHAT_WORKER_STATUS_KEY = 'status'
CHAT_ACTIVE_WORKER_STATES = (WORKER_QUEUED_STATE, WORKER_RUNNING_STATE)
CHAT_EXECUTOR_VERIFIED_IDENTITY = 'verified'
CHAT_EXECUTOR_UNKNOWN_STATE = 'unknown'
CHAT_EXECUTOR_UNKNOWN_MESSAGE = '상주 대화 실행기 상태를 확인할 수 없습니다. 자동으로 재접수하지 않습니다.'


def _record_queued_chat(worker_job_directory: Path, executor_command_arguments: list[str], chat_resident_id: str) -> None:
    """대기 상태 기록에 실패하면 명령 파일만 남고 실행기는 시작하지 않는다."""
    worker_command_record = {'command': executor_command_arguments, 'service': HERMES_SERVICE_NAME}
    write_record_atomically(worker_job_directory / WORKER_COMMAND_FILENAME, worker_command_record)
    queue_status_message = 'OpenAI 대화 실행 준비' if chat_resident_id == OPENAI_CHAT_RESIDENT_ID else '상주 모델 사용권 대기'
    write_record_atomically(worker_job_directory / WORKER_STATUS_FILENAME, {
        CHAT_WORKER_STATUS_KEY: WORKER_QUEUED_STATE, 'message': queue_status_message,
    })


def _record_chat_failure(worker_job_directory: Path, chat_execution_error: BaseException) -> None:
    write_record_atomically(worker_job_directory / WORKER_STATUS_FILENAME, {
        CHAT_WORKER_STATUS_KEY: WORKER_FAILED_STATE, 'error': str(chat_execution_error),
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
    chat_completion_record = {CHAT_WORKER_STATUS_KEY: chat_final_status, 'exit_code': child_exit_code}
    if chat_final_status == WORKER_COMPLETED_STATE:
        chat_completion_record['completed_at'] = datetime.now(timezone.utc).isoformat()
    write_record_atomically(worker_job_directory / WORKER_STATUS_FILENAME, chat_completion_record)
    return 0 if chat_final_status == WORKER_COMPLETED_STATE else 1


def _spawn_waiting_chat_child(
    worker_job_directory: Path, chat_resident_id: str, chat_session_id: str, gate_read_descriptor: int,
) -> subprocess.Popen:
    """자식은 부모 PID를 확인하고 파이프에서 실행 허가를 기다린다."""
    child_command_arguments = [
        sys.executable, str(ROOT / CHAT_CHILD_SCRIPT_PATH), str(worker_job_directory),
        chat_resident_id, chat_session_id, str(os.getpid()), str(gate_read_descriptor),
    ]
    return subprocess.Popen(
        child_command_arguments, cwd=ROOT, pass_fds=(gate_read_descriptor,), start_new_session=True,
    )


def _authorize_chat_child(worker_job_directory: Path, child_process_descriptor: int, gate_write_descriptor: int) -> None:
    """그룹 제어 권한과 실행 상태 기록을 모두 확인한 뒤에만 자식에게 시작 신호를 보낸다."""
    signal.pidfd_send_signal(child_process_descriptor, 0, None, HERMES_PIDFD_GROUP_FLAG)
    write_record_atomically(worker_job_directory / WORKER_STATUS_FILENAME, {CHAT_WORKER_STATUS_KEY: WORKER_RUNNING_STATE})
    os.write(gate_write_descriptor, RESIDENT_CHAT_START_SIGNAL)


def _release_chat_child(chat_child_process: subprocess.Popen, child_process_descriptor: int | None) -> None:
    """pidfd를 얻기 전에는 실행 허가 전이므로 직접 생성한 자식만 종료한다."""
    if child_process_descriptor is not None:
        try:
            stop_hermes_worker_process_group(chat_child_process.pid, child_process_descriptor)
        finally:
            os.close(child_process_descriptor)
    elif chat_child_process.poll() is None:
        chat_child_process.kill()
    chat_child_process.wait()


def execute_resident_chat(job_directory: str | Path, resident_id: str, session_id: str) -> int:
    """시작 전 취소는 정상 종료한다. 실행 중 취소는 자식 종료 코드를 기록하고 1을 반환한다."""
    worker_job_directory = Path(job_directory).resolve(strict=True)
    with _hold_chat_executor_lock(worker_job_directory):
        chat_child_process = None
        child_process_descriptor = None
        gate_read_descriptor = gate_write_descriptor = None
        cancel_request_path = worker_job_directory / CHAT_CANCEL_REQUEST_FILENAME
        signal.signal(signal.SIGTERM, lambda *_: cancel_request_path.touch())
        try:
            if cancel_request_path.exists():
                write_record_atomically(worker_job_directory / WORKER_STATUS_FILENAME, {CHAT_WORKER_STATUS_KEY: WORKER_CANCELLED_STATE})
                return 0

            gate_read_descriptor, gate_write_descriptor = os.pipe()
            chat_child_process = _spawn_waiting_chat_child(worker_job_directory, resident_id, session_id, gate_read_descriptor)
            os.close(gate_read_descriptor)
            gate_read_descriptor = None
            child_process_descriptor = os.pidfd_open(chat_child_process.pid)
            _authorize_chat_child(worker_job_directory, child_process_descriptor, gate_write_descriptor)
            os.close(gate_write_descriptor)
            gate_write_descriptor = None

            cancellation_during_wait = _wait_for_chat_child(chat_child_process, child_process_descriptor, cancel_request_path)
            stop_hermes_worker_process_group(chat_child_process.pid, child_process_descriptor)
            chat_child_process.wait()
            # 자식 종료와 그룹 정리 사이에 접수된 취소도 최종 상태에 반영한다.
            return _record_chat_completion(
                worker_job_directory, chat_child_process.returncode,
                cancellation_requested=cancellation_during_wait or cancel_request_path.exists(),
            )
        except BaseException as chat_execution_error:
            _record_chat_failure(worker_job_directory, chat_execution_error)
            raise
        finally:
            for remaining_gate_descriptor in (gate_read_descriptor, gate_write_descriptor):
                if remaining_gate_descriptor is not None:
                    os.close(remaining_gate_descriptor)
            if chat_child_process is not None:
                _release_chat_child(chat_child_process, child_process_descriptor)


def _has_verified_chat_executor(worker_job_directory: str | Path) -> bool:
    """PID만 남은 이전 기록이나 읽을 수 없는 기록으로는 실행 중임을 보장할 수 없다."""
    from workflow.common.gpu_job_queue import inspect_gpu_ticket_executor_identity
    from workflow.domains.hermes_agent.delegation_store import read_bounded_delegation_record

    try:
        executor_identity_record = read_bounded_delegation_record(Path(worker_job_directory) / CHAT_EXECUTOR_IDENTITY_FILENAME)
        return inspect_gpu_ticket_executor_identity(executor_identity_record) == CHAT_EXECUTOR_VERIFIED_IDENTITY
    except (OSError, ValueError, TypeError):
        return False


def observe_resident_chat_status(directory, status):
    """대기·실행 상태만 재확인한다. 신원이 불분명해도 저장된 상태를 변경하거나 재접수하지 않는다."""
    if not isinstance(status, dict) or status.get(CHAT_WORKER_STATUS_KEY) not in CHAT_ACTIVE_WORKER_STATES:
        return status
    if _has_verified_chat_executor(directory):
        return status
    return {CHAT_WORKER_STATUS_KEY: CHAT_EXECUTOR_UNKNOWN_STATE, 'message': CHAT_EXECUTOR_UNKNOWN_MESSAGE}


if __name__ == '__main__':
    sys.exit(execute_resident_chat(*sys.argv[1:]))
