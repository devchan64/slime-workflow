"""고정 Hermes의 제한된 독립 실행 명령을 구성한다.

작업 공간과 모델은 아직 연결하지 않는다. 이 명령은 운영 전환 허가나
기존 작업별 격리와의 동등성을 제공하지 않는다.
"""
import fcntl
import os
from pathlib import Path
import shutil
import stat

from workflow.domains.hermes_agent.runtime_home import MAX_BYTES, _validate_runtime_policy_bytes
from workflow.domains.hermes_agent.runtime_integrity import verify_hermes_runtime_integrity


def build_sandbox_command(runtime, environment, home, provision_path, config_fd, info_fd, *, readonly_bridge=None):
    """봉인 설정과 고정 마운트로 bwrap 인자를 만든다. fd는 호출자가 관리한다."""
    runtime, environment, home, provision_path = map(Path, (runtime, environment, home, provision_path))
    if (not all(path.is_absolute() for path in (runtime, environment, home, provision_path))
            or type(config_fd) is not int or type(info_fd) is not int or config_fd < 0 or info_fd < 0
            or config_fd == info_fd):
        raise ValueError('Hermes 격리 기동 경로 또는 fd 오류')
    verify_hermes_runtime_integrity(runtime)
    from workflow.domains.hermes_agent.independent_prepare import independent_environment_for_runtime
    expected_environment = independent_environment_for_runtime(runtime)
    if environment != expected_environment or environment.is_symlink() or not (environment / 'bin/python').is_file():
        raise ValueError('Hermes 독립 실행 환경 경로 오류')
    for directory in (home, provision_path.parent):
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077:
            raise ValueError('Hermes 격리 경로는 소유자 전용이어야 합니다.')
    info = provision_path.lstat()
    if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError('Hermes 핸드오프 소켓 권한 오류')
    required = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
    if fcntl.fcntl(config_fd, fcntl.F_GET_SEALS) & required != required:
        raise ValueError('봉인된 Hermes 설정이 필요합니다.')
    raw = os.pread(config_fd, MAX_BYTES + 1, 0)
    if len(raw) > MAX_BYTES:
        raise ValueError('Hermes 설정 크기 초과')
    _validate_runtime_policy_bytes(raw)
    import yaml
    config = yaml.safe_load(raw)
    servers = config.get('mcp_servers', {})
    if not isinstance(servers, dict) or set(servers) - {'slime-readonly'}:
        raise ValueError('검증되지 않은 MCP 서버 설정')
    readonly = servers.get('slime-readonly')
    expected = {'enabled': True, 'command': '/runtime/.venv/bin/python',
                'args': ['/control/slime-readonly-server.py']}
    if readonly_bridge is None:
        if readonly is not None and (not isinstance(readonly, dict) or readonly.get('enabled') is not False):
            raise ValueError('조회 MCP 브리지 없이 활성화할 수 없습니다.')
    else:
        if readonly != expected:
            raise ValueError('조회 MCP 설정과 브리지가 일치하지 않습니다.')
        readonly_bridge = Path(readonly_bridge)
        parent = readonly_bridge.parent.lstat()
        info = readonly_bridge.lstat()
        if (not readonly_bridge.is_absolute() or readonly_bridge.name != 'slime-readonly.sock'
                or not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid()
                or stat.S_IMODE(parent.st_mode) & 0o077 or not stat.S_ISSOCK(info.st_mode)
                or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077):
            raise ValueError('조회 MCP 브리지 소켓 권한 오류')
        if {item.name for item in readonly_bridge.parent.iterdir()} != {'slime-readonly.sock'}:
            raise ValueError('조회 MCP 전용 디렉터리에 다른 파일이 있습니다.')
    os.lseek(config_fd, 0, os.SEEK_SET)
    executable = shutil.which('bwrap')
    if not executable:
        raise ValueError('bubblewrap을 찾을 수 없습니다.')
    helpers = Path(__file__).resolve().parent
    command = [executable, '--unshare-all', '--clearenv', '--ro-bind', '/usr', '/usr',
            '--ro-bind', '/bin', '/bin', '--ro-bind', '/lib', '/lib', '--ro-bind', '/lib64', '/lib64',
            '--ro-bind', str(runtime), '/runtime', '--ro-bind', str(environment), '/runtime/.venv',
            '--bind', str(home), '/hermes', '--ro-bind-data', str(config_fd), '/hermes/config.yaml',
            '--dir', '/control', '--ro-bind', str(helpers / 'independent_fd_handoff.py'), '/control/handoff.py',
            '--ro-bind', str(helpers / 'independent_unix_relay.py'), '/control/relay.py',
            '--ro-bind', str(helpers / 'independent_sandbox_entry.py'), '/control/entry.py',
            '--ro-bind', str(helpers / 'independent_session_attach.py'), '/control/session-attach.py',
            '--ro-bind', str(provision_path), '/control/provision.sock']
    if readonly_bridge is not None:
        command.extend(['--ro-bind', str(readonly_bridge.parent), '/control/readonly',
                        '--ro-bind', str(helpers.parents[2] / 'mcp/hermes_readonly_server.py'),
                        '/control/slime-readonly-server.py'])
    command.extend(['--tmpfs', '/tmp',
            '--proc', '/proc', '--dev', '/dev', '--chdir', '/runtime',
            '--setenv', 'HOME', '/tmp', '--setenv', 'HERMES_HOME', '/hermes',
            '--setenv', 'PATH', '/usr/bin:/bin', '--info-fd', str(info_fd),
            '--', '/runtime/.venv/bin/python', '-B', '/control/entry.py'])
    return command
