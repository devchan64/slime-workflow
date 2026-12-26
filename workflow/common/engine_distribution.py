"""설치 전에는 표준 라이브러리만 사용해 소비 저장소의 엔진 배포본을 확인한다."""

from hashlib import sha256
from pathlib import Path

ENGINE_MODULE = 'slime_engine'
ENGINE_VERIFIER = f'{ENGINE_MODULE}.verify_install'
ENGINE_VENDOR = 'vendor'
WHEEL_PATTERN = f'{ENGINE_MODULE}-*-py3-none-any.whl'
CHECKSUM_FILE = 'SHA256SUMS'
REQUIREMENTS = 'requirements.txt'
PIN_PREFIX = f'./{ENGINE_VENDOR}/{ENGINE_MODULE}-'


def verified_engine_wheel(repository: Path) -> Path:
    """체크섬에 적힌 경로를 열지 않고 저장소에서 찾은 단일 Wheel을 대조한다."""
    vendor = repository / ENGINE_VENDOR
    wheels = list(vendor.glob(WHEEL_PATTERN))
    if len(wheels) != 1:
        raise ValueError('엔진 Wheel이 하나여야 합니다.')
    wheel = wheels[0]
    recorded = (vendor / CHECKSUM_FILE).read_text(encoding='ascii').split()
    if recorded != [sha256(wheel.read_bytes()).hexdigest(), wheel.name]:
        raise ValueError('엔진 Wheel의 파일명 또는 체크섬이 일치하지 않습니다.')
    return wheel


def management_engine_wheel(repository: Path) -> Path:
    """관리 도구가 설치할 상대 경로와 검증한 배포본이 같아야 한다."""
    wheel = verified_engine_wheel(repository)
    lines = (repository / REQUIREMENTS).read_text(encoding='utf-8').splitlines()
    pins = [line.strip() for line in lines if line.strip().startswith(PIN_PREFIX)]
    if pins != [f'./{wheel.relative_to(repository).as_posix()}']:
        raise ValueError('관리 도구의 requirements.txt와 엔진 Wheel이 일치하지 않습니다.')
    return wheel
