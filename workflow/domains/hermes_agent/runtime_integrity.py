"""고정된 Hermes 소스 리비전과 실행 준비 기록을 확인한다."""
import json
import os
from pathlib import Path
import subprocess

HERMES_RUNTIME_REVISION = '3b421578588243f920886e6fe79a6faa87ea026e'
HERMES_RUNTIME_SOURCE = 'https://github.com/NousResearch/hermes-agent'
HERMES_RUNTIME_RELEASE = 'v0.23.1'


def verify_hermes_runtime_integrity(hermes_runtime_path):
    hermes_runtime_path = Path(hermes_runtime_path)
    hermes_marker_path = hermes_runtime_path / 'prepared-local.json'
    if hermes_runtime_path.is_symlink() or hermes_marker_path.is_symlink() or not (hermes_runtime_path / '.venv/bin/python').is_file():
        raise ValueError('Hermes 실행환경 또는 준비 기록이 없습니다.')
    try:
        hermes_marker_record = json.loads(hermes_marker_path.read_text())
    except (OSError, ValueError) as hermes_marker_error:
        raise ValueError('Hermes 실행 준비 기록을 읽을 수 없습니다.') from hermes_marker_error
    if hermes_marker_record != {'revision':HERMES_RUNTIME_REVISION, 'release':HERMES_RUNTIME_RELEASE, 'source':HERMES_RUNTIME_SOURCE}:
        raise ValueError('Hermes 실행환경의 고정 리비전 기록이 다릅니다.')
    verify_hermes_source_checkout(hermes_runtime_path, prepared=True)


def verify_hermes_source_checkout(hermes_runtime_path, *, prepared, revision=None):
    """고정 소스의 HEAD와 작업 트리를 검사한다. 준비 기록은 호출자가 확인한다."""
    hermes_runtime_path = Path(hermes_runtime_path)
    if revision is None:
        revision = HERMES_RUNTIME_REVISION
    if hermes_runtime_path.is_symlink() or not hermes_runtime_path.is_dir():
        raise ValueError('Hermes 소스 경로가 올바르지 않습니다.')
    hermes_git_environment = {hermes_key_value: hermes_item_value for hermes_key_value, hermes_item_value in os.environ.items() if not hermes_key_value.startswith('GIT_')}
    hermes_git_environment.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null', GIT_TERMINAL_PROMPT='0', GIT_OPTIONAL_LOCKS='0')
    hermes_git_prefix = ['git', '-C', str(hermes_runtime_path), '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=/dev/null']
    try:
        hermes_revision_result = subprocess.run([*hermes_git_prefix, 'rev-parse', 'HEAD'], env=hermes_git_environment, capture_output=True, text=True, check=True, timeout=30)
        hermes_status_result = subprocess.run([*hermes_git_prefix, 'status', '--porcelain=v1', '--untracked-files=all'], env=hermes_git_environment, capture_output=True, text=True, check=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as hermes_git_error:
        raise ValueError('Hermes 소스 리비전을 확인할 수 없습니다.') from hermes_git_error
    if hermes_revision_result.stdout.strip() != revision:
        raise ValueError('Hermes 소스가 고정 리비전과 다릅니다.')
    hermes_status_lines = hermes_status_result.stdout.splitlines()
    allowed = {'?? prepared-local.json'} if prepared else set()
    if any(hermes_status_line not in allowed for hermes_status_line in hermes_status_lines):
        raise ValueError('Hermes 소스에 수정되거나 새로 추가된 파일이 있습니다.')


RUNTIME_MODE_VARIABLE = 'SLIME_HERMES_RUNTIME'
OFFICIAL_RUNTIME_MODE = 'official'
LEGACY_RUNTIME_MODE = 'legacy'
LEGACY_RUNTIME_DIRECTORY = '.local/hermes-agent-runtime'
OFFICIAL_RUNTIME_HOME = '.hermes'
OFFICIAL_SOURCE_DIRECTORY = 'hermes-agent'
RUNTIME_INSTALL_DIRECTORY = 'installs'
INSTALLATION_FACTS_FILE = 'facts.json'
VIRTUAL_ENVIRONMENT_NAME = 'venv'
EXECUTABLE_DIRECTORY_NAME = 'bin'
VIRTUAL_PYTHON_PATH = 'bin/python'
RUNTIME_TOOLS_DIRECTORY = 'tools'
RUNTIME_ENVIRONMENTS_DIRECTORY = 'environments'
PYTHON_DIRECTORY_PREFIX = 'python-'
READONLY_MOUNT_OPTION = '--ro-bind'
SANDBOX_RUNTIME_ROOT = '/runtime'
SANDBOX_SOURCE_PATH = '/runtime/source'
SANDBOX_ENVIRONMENT_PATH = '/runtime/.venv'
OFFICIAL_SKILLS_DIRECTORY = 'official_skills'
SANDBOX_SKILLS_PATH = '/control/skills'


def selected_runtime_mode() -> str:
    """기본 실행 환경은 공식 설치본이다. 잘못된 설정으로 다른 설치본을 선택하지 않는다."""
    mode = os.environ.get(RUNTIME_MODE_VARIABLE, OFFICIAL_RUNTIME_MODE)
    if mode not in (OFFICIAL_RUNTIME_MODE, LEGACY_RUNTIME_MODE):
        raise ValueError('Hermes 실행 환경은 official 또는 legacy여야 합니다.')
    return mode


def chat_runtime_mounts():
    """검증된 런타임을 읽기 전용으로 연결한다. 공식 스킬은 공식 설치본에만 제공한다."""
    from hashlib import sha256
    from .official_install import OFFICIAL_REVISION

    mode = selected_runtime_mode()
    if mode == LEGACY_RUNTIME_MODE:
        runtime = Path(__file__).resolve().parents[3] / LEGACY_RUNTIME_DIRECTORY
        verify_hermes_runtime_integrity(runtime)
        return [READONLY_MOUNT_OPTION, str(runtime), SANDBOX_RUNTIME_ROOT]

    home = Path.home() / OFFICIAL_RUNTIME_HOME
    source = home / OFFICIAL_SOURCE_DIRECTORY
    verify_hermes_source_checkout(source, prepared=False, revision=OFFICIAL_REVISION)
    # 공식 pm.environments.install_key와 같은 설치 경로 키를 사용한다.
    key = sha256(str(source.resolve()).encode()).hexdigest()[:16]
    store = home / RUNTIME_INSTALL_DIRECTORY / key
    try:
        facts = json.loads((store / INSTALLATION_FACTS_FILE).read_text(encoding='utf-8'))
        venv = Path(facts['packages']['venv']['environment'])
        python = (venv / VIRTUAL_PYTHON_PATH).resolve(strict=True)
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise ValueError('공식 Hermes Python 환경을 확인할 수 없습니다.') from error
    tools = python.parent.parent
    if (venv.resolve() != venv or venv.parent.parent != store / RUNTIME_ENVIRONMENTS_DIRECTORY
            or venv.name != VIRTUAL_ENVIRONMENT_NAME or tools.parent != home / RUNTIME_TOOLS_DIRECTORY
            or not tools.name.startswith(PYTHON_DIRECTORY_PREFIX) or python.parent.name != EXECUTABLE_DIRECTORY_NAME
            or not python.is_file() or not os.access(python, os.X_OK)):
        raise ValueError('공식 Hermes Python 경로가 올바르지 않습니다.')
    return [READONLY_MOUNT_OPTION, str(source), SANDBOX_SOURCE_PATH,
            READONLY_MOUNT_OPTION, str(venv), SANDBOX_ENVIRONMENT_PATH,
            READONLY_MOUNT_OPTION, str(tools), str(tools),
            READONLY_MOUNT_OPTION, str(Path(__file__).with_name(OFFICIAL_SKILLS_DIRECTORY)), SANDBOX_SKILLS_PATH]
