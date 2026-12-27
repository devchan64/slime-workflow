"""설치된 Hermes를 사용하는 통합 검사의 공통 실행 환경."""
from pathlib import Path
from unittest import SkipTest

from workflow.domains.hermes_agent.runtime_integrity import (
    OFFICIAL_RUNTIME_HOME, OFFICIAL_SOURCE_DIRECTORY, VIRTUAL_PYTHON_PATH, chat_runtime_mounts,
)


def official_runtime():
    """이전 버전의 가상 환경이 남아 있어도 설치 기록이 선택한 환경만 사용한다."""
    if not (Path.home() / OFFICIAL_RUNTIME_HOME / OFFICIAL_SOURCE_DIRECTORY).is_dir():
        raise SkipTest('공식 Hermes 미설치')
    mounts = chat_runtime_mounts()
    if len(mounts) < 6:
        raise SkipTest('공식 모드 전용')
    return Path(mounts[1]), Path(mounts[4]) / VIRTUAL_PYTHON_PATH
