"""관리 도구의 읽기 전용 엔진 진단과 공통 배포 도구 연결."""

from importlib.machinery import PathFinder
from importlib.metadata import distributions
from pathlib import Path

from vendor.engine_distribution import (
    CHECKSUM_FILE, ENGINE_MODULE, ENGINE_VENDOR, ENGINE_VERIFIER, REQUIREMENTS, WHEEL_SUFFIX,
    EngineSourceMismatch, check_engine_sources, pinned_engine_wheel,
    repair_engine_sources, verified_engine_wheel,
)

__all__ = (
    'CHECKSUM_FILE', 'ENGINE_MODULE', 'ENGINE_VENDOR', 'ENGINE_VERIFIER', 'REQUIREMENTS',
    'EngineSourceMismatch', 'check_management_engine', 'management_engine_wheel',
    'pinned_engine_wheel', 'repair_engine_sources', 'verified_engine_wheel',
)


def management_engine_wheel(repository: Path) -> Path:
    """관리 도구는 저장소 루트의 설치 목록을 사용한다."""
    return pinned_engine_wheel(repository)


def check_management_engine(repository: Path, site_paths: list[str]) -> None:
    """진단 중 대상 환경의 패키지나 .pth 코드를 실행하지 않고 설치 경로와 소스를 대조한다."""
    wheel = management_engine_wheel(repository)
    spec = PathFinder.find_spec(ENGINE_MODULE, site_paths)
    if spec is None or not spec.origin:
        raise ValueError('엔진 패키지 위치를 확인할 수 없습니다.')
    package = Path(spec.origin).parent
    installed = next(distributions(name=ENGINE_MODULE, path=site_paths), None)
    if installed is None or not installed.version:
        raise ValueError('엔진 설치 정보가 없습니다.')
    if wheel.name != f'{ENGINE_MODULE}-{installed.version}{WHEEL_SUFFIX}':
        raise ValueError(f'설치된 엔진 {installed.version}과 배포본 {wheel.name}의 버전이 다릅니다.')
    if package.resolve() != installed.locate_file(ENGINE_MODULE).resolve():
        raise ValueError('다른 경로의 엔진이 설치본을 가립니다.')

    check_engine_sources(package, wheel)
