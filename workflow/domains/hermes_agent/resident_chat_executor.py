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


def execute_resident_chat(job_directory, resident_id, session_id):
    directory = Path(job_directory).resolve(strict=True)
    with _hold_chat_executor_lock(directory):
        child = None
        pidfd = None
        gate_read = gate_write = None
        cancelled = False
        signal.signal(signal.SIGTERM, lambda *_: (directory / 'cancel.request').touch())
        try:
            if (directory / 'cancel.request').exists():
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
            while child.poll() is None:
                if (directory / 'cancel.request').exists():
                    cancelled = True
                    try:
                        signal.pidfd_send_signal(pidfd, signal.SIGTERM, None, HERMES_PIDFD_GROUP_FLAG)
                    except ProcessLookupError:
                        pass
                    try:
                        child.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        pass
                    break
                time.sleep(.25)
            stop_hermes_worker_process_group(child.pid, pidfd)
            child.wait()
            if cancelled or (directory / 'cancel.request').exists():
                status = WORKER_CANCELLED_STATE
            else:
                status = WORKER_COMPLETED_STATE if child.returncode == 0 else WORKER_FAILED_STATE
            current_completion_record = {'status': status, 'exit_code': child.returncode}
            if status == WORKER_COMPLETED_STATE:
                current_completion_record['completed_at'] = datetime.now(timezone.utc).isoformat()
            write_record_atomically(directory / WORKER_STATUS_FILENAME, current_completion_record)
            return 0 if status == WORKER_COMPLETED_STATE else 1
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
