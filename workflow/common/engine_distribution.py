"""설치 전에는 표준 라이브러리만 사용해 소비 저장소의 엔진 배포본을 확인한다."""

from hashlib import sha256
from importlib.machinery import PathFinder
from importlib.metadata import distributions
from pathlib import Path
from zipfile import ZipFile

ENGINE_MODULE = 'slime_engine'
ENGINE_VERIFIER = f'{ENGINE_MODULE}.verify_install'
ENGINE_VENDOR = 'vendor'
WHEEL_SUFFIX = '-py3-none-any.whl'
WHEEL_PATTERN = f'{ENGINE_MODULE}-*{WHEEL_SUFFIX}'
SOURCE_SUFFIX = '.py'
SITE_PATTERN = 'lib/python*/site-packages'
DIST_INFO_SUFFIX = '.dist-info'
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


class EngineSourceMismatch(ValueError):
    """설치 기록은 맞지만 Wheel에 포함된 Python 파일이 없거나 달라졌다."""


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


def local_engine_package(environment: Path, wheel: Path) -> Path | None:
    """복구 대상은 이 가상환경에 같은 버전으로 설치한 단일 배포본으로 한정한다."""
    metadata = wheel.name.removesuffix(WHEEL_SUFFIX) + DIST_INFO_SUFFIX
    records = list(environment.glob(f'{SITE_PATTERN}/{metadata}'))
    if not records:
        return None
    if len(records) != 1:
        raise ValueError('엔진 설치 정보가 중복되어 설치 위치를 결정할 수 없습니다.')
    package = records[0].parent / ENGINE_MODULE
    if any(not path.resolve().is_relative_to(environment.resolve()) for path in (records[0], package)):
        raise ValueError('가상환경 외부의 엔진 설치 경로는 자동으로 변경하지 않습니다.')
    return package


def check_engine_sources(package: Path, wheel: Path) -> None:
    """배포본 밖의 파일은 재설치로 정리되지 않으므로 자동 복구 대상에서 제외한다."""
    prefix = ENGINE_MODULE + '/'
    with ZipFile(wheel) as archive:
        expected = {name for name in archive.namelist() if name.startswith(prefix) and name.endswith(SOURCE_SUFFIX)}
        actual = {prefix + path.relative_to(package).as_posix(): path for path in package.rglob('*' + SOURCE_SUFFIX)}
        if not expected or actual.keys() - expected:
            raise ValueError('엔진 설치 파일 목록이 배포본과 다릅니다.')
        if expected - actual.keys():
            raise EngineSourceMismatch('엔진 설치 파일이 누락되었습니다.')
        for name, path in actual.items():
            if path.read_bytes() != archive.read(name):
                raise EngineSourceMismatch(f'엔진 설치 파일이 배포본과 다릅니다. {name}')
