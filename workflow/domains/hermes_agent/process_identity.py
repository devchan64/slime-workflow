"""Hermes 작업자와 대화 실행기가 PID 재사용을 구별할 때 읽는 Linux 프로세스 정보."""
from pathlib import Path


SYSTEM_BOOT_ID_PATH = Path('/proc/sys/kernel/random/boot_id')
WORKER_PROCESS_STAT_PATH = Path('/proc/self/stat')
PROCESS_NAME_TERMINATOR = ') '
PROCESS_START_FIELD_INDEX = 19


def read_current_process_start_token() -> str:
    """공백과 괄호가 가능한 프로세스 이름 뒤부터 세면 /proc의 22번째 필드인 시작 시각은 인덱스 19다."""
    worker_stat_text = WORKER_PROCESS_STAT_PATH.read_text()
    worker_stat_fields = worker_stat_text.rpartition(PROCESS_NAME_TERMINATOR)[2].split()
    return worker_stat_fields[PROCESS_START_FIELD_INDEX]
