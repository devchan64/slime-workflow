"""Hermes 작업 공간의 로컬 .env 설정을 읽는다."""
import os
from pathlib import Path
import shlex

WORKFLOW_ROOT = Path(__file__).resolve().parents[3]
ENV_NAME = 'SLIME_HERMES_WORKSPACE'


def resolve_workspace(workflow_root=WORKFLOW_ROOT):
    """설정이 없거나 비어 있으면 workflow 루트를 사용한다.

    설정 파일은 셸로 실행하지 않으며 이 설정의 중복 선언은 거부한다.
    상대 경로는 workflow 루트를 기준으로 해석한다.
    """
    workflow_root = Path(workflow_root).resolve(strict=True)
    env_path = workflow_root / '.env'
    value = None
    if env_path.is_symlink():
        raise ValueError('Hermes .env 설정은 심볼릭 링크일 수 없습니다.')
    if env_path.exists():
        if not env_path.is_file() or env_path.stat().st_size > 65536:
            raise ValueError('Hermes .env 설정 파일을 읽을 수 없습니다.')
        for line in env_path.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            name, raw = line.split('=', 1)
            if name.strip().removeprefix('export ').strip() != ENV_NAME:
                continue
            if value is not None:
                raise ValueError('Hermes 작업 공간 설정이 중복되었습니다.')
            try:
                parts = shlex.split(raw, comments=True, posix=True)
            except ValueError as error:
                raise ValueError('Hermes 작업 공간 설정 형식 오류') from error
            if len(parts) > 1:
                raise ValueError('Hermes 작업 공간 경로를 하나만 지정하세요.')
            value = parts[0] if parts else ''
    if not value:
        return workflow_root
    path = Path(os.path.expanduser(value))
    if not path.is_absolute():
        path = workflow_root / path
    path = path.resolve(strict=True)
    if not path.is_dir():
        raise ValueError('Hermes 작업 공간은 디렉터리여야 합니다.')
    return path
