"""독립 Hermes 인증값을 운영 홈과 분리해 최초 생성한다."""
import os
from pathlib import Path
import re
import secrets
import stat

from workflow.domains.hermes_agent.runtime_home import _write_new


def _secret_directory(root):
    directory = Path(root) / 'secrets'
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError('Hermes 비밀 디렉터리는 소유자 전용이어야 합니다.')
    return directory


def _read_server_secret(directory):
    fd = os.open(directory / 'server-token', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) & 0o077 or info.st_size != 65):
            raise ValueError('Hermes 인증 파일 권한 또는 형식이 잘못되었습니다.')
        content = os.read(fd, 66)
        if not re.fullmatch(b'[0-9a-f]{64}\n', content):
            raise ValueError('Hermes 인증 파일 권한 또는 형식이 잘못되었습니다.')
        return content
    finally:
        os.close(fd)


def prepare_server_secret(root):
    """토큰을 새로 만들거나 기존 토큰을 보존한다. 토큰은 반환하지 않는다.

    root와 그 부모는 호출자가 신뢰할 수 있는 소유자 전용 경로여야 한다.
    """
    root = Path(root)
    directory = root / 'secrets'
    directory.mkdir(mode=0o700, exist_ok=True)
    directory = _secret_directory(root)
    path = directory / 'server-token'
    created = False
    try:
        _write_new(path, (secrets.token_hex(32) + '\n').encode('ascii'))
        created = True
    except FileExistsError:
        pass
    _read_server_secret(directory)
    return {'state': 'created' if created else 'preserved'}


def open_sealed_server_secret(root):
    """검증한 비밀값을 봉인된 익명 파일로 제공한다. 호출자가 fd를 닫는다."""
    from workflow.domains.hermes_agent.independent_config_snapshot import _open_sealed_bytes
    content = _read_server_secret(_secret_directory(root))
    return _open_sealed_bytes('slime-hermes-secret', content)
