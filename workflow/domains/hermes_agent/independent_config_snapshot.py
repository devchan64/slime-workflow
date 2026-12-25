"""실행기에 전달할 원본 설정 바이트를 수정 불가능한 메모리 파일에 고정한다."""
import fcntl
import os
from pathlib import Path

from workflow.domains.hermes_agent.runtime_home import MANAGED_FILE, _read_regular, _validate_runtime_policy_bytes

CONFIG_SNAPSHOT_NAME = 'slime-hermes-config'
MEMORY_FILE_CREATOR = 'memfd_create'
FILE_SEAL_OPERATION = 'F_ADD_SEALS'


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
        required_snapshot_seals = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
        fcntl.fcntl(snapshot_file_descriptor, fcntl.F_ADD_SEALS, required_snapshot_seals)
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
