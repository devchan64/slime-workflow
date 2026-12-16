"""공식 Hermes 설치기를 공식 사용자 경로에 실행한다."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from urllib.request import urlopen

from workflow.domains.hermes_agent.runtime_integrity import verify_hermes_source_checkout

OFFICIAL_REVISION = '3158e0779add50282a6fa69e16e4eb2a26a9a623'
INSTALLER_SHA256 = '834210f073bf44b46d7831cb909287a5582de9dcad322c76e8fd7a70339faa39'
INSTALLER_URL = ('https://raw.githubusercontent.com/NousResearch/hermes-agent/'
                 + OFFICIAL_REVISION + '/scripts/install.sh')
MAX_INSTALLER_BYTES = 1024 * 1024


def _read_installer():
    with urlopen(INSTALLER_URL, timeout=30) as response:
        data = response.read(MAX_INSTALLER_BYTES + 1)
    if len(data) > MAX_INSTALLER_BYTES or hashlib.sha256(data).hexdigest() != INSTALLER_SHA256:
        raise ValueError('공식 Hermes 설치기 해시가 고정값과 다릅니다.')
    return data


def _verify_install(home):
    source = Path(home) / '.hermes/hermes-agent'
    verify_hermes_source_checkout(source, prepared=False, revision=OFFICIAL_REVISION)
    marker = source / '.hermes-bootstrap-complete'
    if marker.is_symlink() or not marker.is_file():
        raise ValueError('공식 Hermes 설치 완료 기록이 없습니다.')
    record = json.loads(marker.read_text(encoding='utf-8'))
    if not isinstance(record, dict) or record.get('pinnedCommit') != OFFICIAL_REVISION:
        raise ValueError('공식 Hermes 설치 완료 리비전이 다릅니다.')
    executable = source / '.hermes/bin/hermes'
    if executable.is_symlink() or not executable.is_file() or not os.access(executable, os.X_OK):
        raise ValueError('공식 Hermes 실행 명령이 없습니다.')
    environment = {key: value for key, value in os.environ.items()
                   if key not in ('HERMES_HOME', 'HERMES_INSTALL_DIR', 'HERMES_REPO_URL')}
    environment['HOME'] = str(home)
    result = subprocess.run([str(executable), '--version'], env=environment,
                            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=True)
    if OFFICIAL_REVISION[:8] not in result.stdout:
        raise ValueError('공식 Hermes 실행 명령의 리비전이 다릅니다.')


def describe_official_update(home):
    """공식 설치의 실제 업데이트 계획을 읽는다. 적용 가능 여부는 별도 검증한다."""
    home = Path(home)
    _verify_install(home)
    executable = home / '.hermes/hermes-agent/.hermes/bin/hermes'
    environment = {key: value for key, value in os.environ.items()
                   if key not in ('HERMES_HOME', 'HERMES_INSTALL_DIR', 'HERMES_REPO_URL',
                                  'HERMES_INSTALL_CHANNEL')}
    environment['HOME'] = str(home)
    result = subprocess.run([str(executable), 'update', '--plan'], env=environment,
                            stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            timeout=30, check=True)
    if not result.stdout.strip():
        raise ValueError('공식 Hermes 업데이트 계획이 비어 있습니다.')
    return result.stdout.strip()


def prepare_official_install(workspace, logger, run_command):
    """공식 기본 경로에 설치한다. 기존 설치는 검증만 하고 변경하지 않는다."""
    if os.geteuid() == 0:
        raise ValueError('일반 사용자로 실행하세요.')
    home = Path.home()
    source = home / '.hermes/hermes-agent'
    if source.exists() or source.is_symlink():
        try:
            _verify_install(home)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            raise ValueError('공식 경로에 기존 또는 미완료 설치가 있습니다. 자동 변경하지 않습니다: ' + str(source)) from error
        logger.emit_launch_trace('ready', '기존 공식 Hermes 설치 검증 완료')
        return
    installer = _read_installer()
    work = Path(workspace) / '.tmp'
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='hermes-installer-', dir=work) as directory:
        script = Path(directory) / 'install.sh'
        script.write_bytes(installer)
        command = ['env', '-u', 'HERMES_HOME', '-u', 'HERMES_INSTALL_DIR', '-u', 'HERMES_REPO_URL',
                   '-u', 'HERMES_INSTALL_CHANNEL', '/bin/bash', str(script), '--non-interactive',
                   '--commit', OFFICIAL_REVISION]
        run_command(command, logger)
    _verify_install(home)
    logger.emit_launch_trace('ready', '공식 기본 경로의 Hermes 설치 완료')
