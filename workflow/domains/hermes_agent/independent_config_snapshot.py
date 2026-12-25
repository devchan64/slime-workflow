"""실행기에 전달할 원본 설정 바이트를 수정 불가능한 메모리 파일에 고정한다."""
import fcntl
import os
from pathlib import Path

from workflow.domains.hermes_agent.runtime_home import MANAGED_FILE, MAX_BYTES, _read_regular, _validate_runtime_policy_bytes

CONFIG_SNAPSHOT_NAME = 'slime-hermes-config'
MEMORY_FILE_CREATOR = 'memfd_create'
FILE_SEAL_OPERATION = 'F_ADD_SEALS'


class UnsealedConfigError(ValueError):
    """설정 내용이 잘못된 경우와 봉인 자체가 없는 경우를 구분한다."""


def _required_snapshot_seals() -> int:
    return fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL


def read_sealed_config(config_file_descriptor: int) -> dict:
    """기동과 정책 검사에서 같은 봉인·크기·원본 정책을 확인한다. 호출자의 파일 위치는 유지한다."""
    from workflow.domains.hermes_agent.independent_config_yaml import load_runtime_config

    current_file_seals = fcntl.fcntl(config_file_descriptor, fcntl.F_GET_SEALS)
    required_file_seals = _required_snapshot_seals()
    if current_file_seals & required_file_seals != required_file_seals:
        raise UnsealedConfigError('봉인된 Hermes 설정이 필요합니다.')
    sealed_config_bytes = os.pread(config_file_descriptor, MAX_BYTES + 1, 0)
    if len(sealed_config_bytes) > MAX_BYTES:
        raise ValueError('Hermes 설정 크기 초과')
    return load_runtime_config(sealed_config_bytes)


def _write_snapshot_bytes(snapshot_file_descriptor: int, snapshot_source_bytes: bytes) -> None:
    """부분 쓰기는 남은 위치부터 이어가고 한 바이트도 쓰지 못하면 봉인 전에 중단한다."""
    remaining_snapshot_bytes = memoryview(snapshot_source_bytes)
    while remaining_snapshot_bytes:
        written_byte_count = os.write(snapshot_file_descriptor, remaining_snapshot_bytes)
        if written_byte_count <= 0:
            raise OSError('봉인 파일 기록 실패')
        remaining_snapshot_bytes = remaining_snapshot_bytes[written_byte_count:]


def _open_sealed_bytes(memory_file_name: str, snapshot_source_bytes: bytes) -> int:
    """쓰기와 크기 변경을 막고 처음으로 되감은 fd만 반환한다. 실패하면 여기서 닫는다."""
    if not hasattr(os, MEMORY_FILE_CREATOR) or not hasattr(fcntl, FILE_SEAL_OPERATION):
        raise RuntimeError('봉인된 메모리 파일을 지원하지 않습니다.')
    snapshot_file_descriptor = os.memfd_create(memory_file_name, os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        _write_snapshot_bytes(snapshot_file_descriptor, snapshot_source_bytes)
        fcntl.fcntl(snapshot_file_descriptor, fcntl.F_ADD_SEALS, _required_snapshot_seals())
        os.lseek(snapshot_file_descriptor, 0, os.SEEK_SET)
        return snapshot_file_descriptor
    except BaseException:
        os.close(snapshot_file_descriptor)
        raise


def open_sealed_config(home):
    """선택 기록과 무관하게 운영 원본을 검증하고 봉인한다. 반환된 fd는 호출자가 닫는다.

    관리 덮어쓰기·환경·프로필에 따른 유효 설정과 실제 마운트 성공은 별도로 검증해야 한다.
    """
    original_config_bytes = _read_regular(Path(home) / MANAGED_FILE)
    _validate_runtime_policy_bytes(original_config_bytes)
    return _open_sealed_bytes(CONFIG_SNAPSHOT_NAME, original_config_bytes)


def open_launch_config(home):
    """잠금 아래 검증한 바이트를 다시 읽지 않고 봉인한다. 호출자는 선택 정보와 함께 받은 fd를 닫는다."""
    from workflow.domains.hermes_agent.independent_config_selection import read_config_for_launch

    selected_config_bytes, launch_selection_details = read_config_for_launch(home)
    sealed_config_descriptor = _open_sealed_bytes(CONFIG_SNAPSHOT_NAME, selected_config_bytes)
    return sealed_config_descriptor, launch_selection_details
