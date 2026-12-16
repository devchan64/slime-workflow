"""실행기에 전달할 원본 설정 바이트를 수정 불가능한 메모리 파일에 고정한다."""
import fcntl
import os
from pathlib import Path

from workflow.domains.hermes_agent.runtime_home import MANAGED_FILE, _read_regular, _validate_runtime_policy_bytes


def _open_sealed_bytes(name, raw):
    if not hasattr(os, 'memfd_create') or not hasattr(fcntl, 'F_ADD_SEALS'):
        raise RuntimeError('봉인된 메모리 파일을 지원하지 않습니다.')
    fd = os.memfd_create(name, os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        remaining = memoryview(raw)
        while remaining:
            written = os.write(fd, remaining)
            if written <= 0:
                raise OSError('봉인 파일 기록 실패')
            remaining = remaining[written:]
        fcntl.fcntl(fd, fcntl.F_ADD_SEALS,
                    fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL)
        os.lseek(fd, 0, os.SEEK_SET)
        return fd
    except BaseException:
        os.close(fd)
        raise


def open_sealed_config(home):
    """검증한 설정의 읽기 위치가 0인 봉인된 fd를 반환한다. 호출자가 닫는다.

    봉인은 원본 바이트에만 적용된다. 관리 덮어쓰기·환경·프로필에 따른 유효
    설정과 bubblewrap 마운트의 실제 성공은 호출자가 별도로 검증해야 한다.
    """
    raw = _read_regular(Path(home) / MANAGED_FILE)
    _validate_runtime_policy_bytes(raw)
    return _open_sealed_bytes('slime-hermes-config', raw)


def open_launch_config(home):
    """기동에 선택된 후보 또는 원본을 검증하고 봉인한다."""
    from workflow.domains.hermes_agent.independent_config_selection import read_config_for_launch
    raw, selection = read_config_for_launch(home)
    return _open_sealed_bytes('slime-hermes-config', raw), selection
