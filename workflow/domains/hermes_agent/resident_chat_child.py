"""부모 실행기의 생존과 상주 모델 사용권에 묶인 대화 작업자."""
import ctypes
import os
from pathlib import Path
import signal
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from workflow.domains.hermes_agent.resident_chat_executor import OPENAI_CHAT_RESIDENT_ID, RESIDENT_CHAT_START_SIGNAL
from workflow.domains.hermes_agent.worker import execute_resident_hermes_job, interrupt_hermes_gpu_job


PR_SET_PDEATHSIG = 1


def _watch_chat_parent(expected_parent_pid: int) -> None:
    """종료 감시를 설치하기 전에 부모가 이미 종료된 경우도 첫 PID 비교로 감지한다."""
    signal.signal(signal.SIGTERM, interrupt_hermes_gpu_job)
    process_control_library = ctypes.CDLL(None, use_errno=True)
    if process_control_library.prctl(PR_SET_PDEATHSIG, signal.SIGTERM, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), '부모 종료 감시를 설정할 수 없습니다.')
    if os.getppid() != expected_parent_pid:
        raise RuntimeError('대화 실행기가 이미 종료되었습니다.')


def _wait_for_chat_start(gate_read_descriptor: int, expected_parent_pid: int) -> None:
    """파이프를 기다리는 동안 부모가 바뀔 수 있으므로 허가 신호를 받은 직후 다시 확인한다."""
    with os.fdopen(gate_read_descriptor, 'rb', buffering=0) as parent_gate_stream:
        parent_gate_message = parent_gate_stream.read(len(RESIDENT_CHAT_START_SIGNAL))
        if parent_gate_message != RESIDENT_CHAT_START_SIGNAL or os.getppid() != expected_parent_pid:
            raise RuntimeError('대화 실행기의 프로세스 신원을 확인할 수 없습니다.')


def main(job_directory: str, resident_id: str, session_id: str, expected_parent: int, gate_fd: int) -> None:
    _watch_chat_parent(expected_parent)
    _wait_for_chat_start(gate_fd, expected_parent)
    if resident_id == OPENAI_CHAT_RESIDENT_ID:
        from workflow.domains.hermes_agent.worker import execute_hermes_gpu_job
        execute_hermes_gpu_job(job_directory, openai_mode=True)
    else:
        execute_resident_hermes_job(job_directory, resident_id, session_id)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]))
