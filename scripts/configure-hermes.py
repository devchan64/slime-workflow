#!/usr/bin/env -S python3 -I -B
"""설치된 공식 Hermes의 default 프로필에 SLIME 설정을 병합한다."""
import argparse
from contextlib import closing
from io import StringIO
import os
from pathlib import Path
import re
import secrets
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = ROOT / 'workflow/domains/hermes_agent'
DEFAULTS = DOMAIN / 'official_defaults'
KEY = 'SLIME_QWEN_API_KEY'
PROJECT = 'ws_slime'


class ConfigError(Exception):
    pass


def check_path(path):
    if path.is_symlink() or (path.exists() and path.stat().st_uid != os.getuid()):
        raise ConfigError(f'소유권 또는 심볼릭 링크를 확인하세요. {path}')


def read_file(path):
    check_path(path)
    if not path.exists():
        return b''
    if not path.is_file() or (path.name in ('.env', 'config.yaml') and path.stat().st_mode & 0o077):
        raise ConfigError(f'일반 파일과 소유자 전용 권한(600)이 필요합니다. {path}')
    return path.read_bytes()


def merge_config(raw, mcp):
    import hermes_yaml
    yaml = hermes_yaml.roundtrip_yaml()
    cfg = yaml.load(raw.decode()) if raw.strip() else {}
    if not isinstance(cfg, dict):
        raise ConfigError('config.yaml의 최상위 설정을 확인하세요.')
    before = hermes_yaml.safe_load(raw.decode()) if raw.strip() else {}
    model = cfg.setdefault('model', {})
    if isinstance(model, str):
        cfg['model'] = model = {}
    if not isinstance(model, dict) or model.get('api_key') or model.get('api_base'):
        raise ConfigError('기존 model의 인라인 키 또는 별도 API 주소를 먼저 확인하세요.')
    if model.get('api_mode') not in (None, '', 'chat_completions'):
        raise ConfigError('기존 model.api_mode가 Qwen의 chat_completions와 호환되지 않습니다.')
    if cfg.get('fallback_providers') or cfg.get('fallback_model'):
        raise ConfigError('외부 자동 전환을 방지하려면 기존 fallback 설정을 먼저 확인하세요.')
    model.update(hermes_yaml.safe_load((DEFAULTS / 'config.example.yaml').read_text())['model'])
    cfg.setdefault('display', {})['language'] = 'ko'
    dirs = cfg.setdefault('skills', {}).setdefault('external_dirs', [])
    skills = DOMAIN / 'official_skills'
    if not isinstance(dirs, list) or not (skills / 'slime-workflow/SKILL.md').is_file():
        raise ConfigError('skills.external_dirs 또는 SLIME 스킬 폴더를 확인하세요.')
    if str(skills) not in dirs:
        dirs.append(str(skills))
    if mcp:
        python = ROOT / '.local/hermes-mcp/bin/python'
        server = ROOT / 'mcp/hermes_server.py'
        servers = cfg.setdefault('mcp_servers', {})
        if 'slime-hermes' not in servers and (not os.access(python, os.X_OK) or not server.is_file()):
            raise ConfigError('먼저 ./scripts/workflow.sh setup --scope hermes-mcp 를 실행하세요.')
        servers.setdefault('slime-hermes', {'command': str(python), 'args': [str(server)],
                                            'env': {'AGENT_HUB_AGENT': 'hermes'}})
    if cfg == before:
        return raw
    out = StringIO()
    yaml.dump(cfg, out)
    if hermes_yaml.safe_load(out.getvalue()) != cfg:
        raise ConfigError('YAML 저장 검증에 실패했습니다.')
    return out.getvalue().encode()


def project_plan(db, root, apply):
    from hermes_cli import projects_db
    check_path(db)
    if not db.exists():
        return True, True
    # WAL이 없는 미리보기에서는 읽기 전용 디렉터리에 SQLite 보조 파일도 만들지 않는다.
    uri = db.as_uri() + '?mode=ro'
    if not apply and not db.with_name(db.name + '-wal').exists():
        uri += '&immutable=1'
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        projects = projects_db.list_projects(conn, include_archived=True)
        active = projects_db.get_active_id(conn)
    for p in projects:
        if p.name == PROJECT or p.primary_path == root:
            if p.archived or p.name != PROJECT or p.primary_path != root:
                raise ConfigError('공식 Hermes에 이름 또는 폴더가 겹치는 프로젝트가 있습니다.')
            return False, False
    return True, not active


def replace_file(path, content):
    path.parent.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(content)
    os.replace(tmp.name, path)


def configure(home, *, apply=False, mcp=False):
    from hermes_cli import projects_db
    from workflow.domains.hermes_agent.openai_bridge import read_api_key

    for directory in (home, home / 'locales', home / 'slime-config-backups'):
        check_path(directory)
    env, cfg = home / '.env', home / 'config.yaml'
    locale = home / 'locales/ko.desktop.yaml'
    root, db = str(ROOT.parent), home / 'projects.db'
    old = {p: read_file(p) for p in (env, locale, cfg)}
    new = dict(old)
    new[cfg] = merge_config(old[cfg], mcp)
    new[locale] = (DEFAULTS / 'locales/ko.desktop.yaml').read_bytes()
    if old[locale] and old[locale] != new[locale]:
        raise ConfigError('기존 한국어 언어팩이 다릅니다. 사용자 번역을 보존하려면 먼저 별도로 옮기세요.')
    if re.search(rb'(?m)^[ \t]*(?:export[ \t]+)?SLIME_QWEN_API_KEY[ \t]*=', old[env]):
        if not re.fullmatch('[a-f0-9]{64}', read_api_key(env, variable=KEY)):
            raise ConfigError('SLIME_QWEN_API_KEY는 소문자 16진수 64자여야 합니다.')
    else:
        new[env] += (b'\n' if old[env] and not old[env].endswith(b'\n') else b'')
        new[env] += f'{KEY}={secrets.token_hex(32)}\n'.encode()
        if len(new[env]) > 65536:
            raise ConfigError('.env가 SLIME의 64 KiB 제한을 넘습니다.')
    create, activate = project_plan(db, root, apply)
    changes = [p for p in new if old[p] != new[p]]
    print('적용 대상' if apply else '미리보기', home)
    print('로컬 Qwen · 한국어 · SLIME 스킬 · ws_slime', root)
    print('OpenAI', '기존 키 설정 유지' if re.search(rb'(?m)^[ \t]*(?:export[ \t]+)?OPENAI_API_KEY[ \t]*=', old[env])
          else '선택 사항 · ~/.hermes/.env에 OPENAI_API_KEY를 별도로 설정하세요.')
    print('MCP', '없을 때만 추가' if mcp else '기존 설정 유지')
    for p in changes:
        print('변경' if p.exists() else '생성', p.relative_to(home))
    if create:
        print('프로젝트 등록', PROJECT, '(활성화)' if activate else '(현재 활성 프로젝트 유지)')
    if not changes and not create:
        print('변경 사항 없음')
    if not apply:
        return
    if any(p.exists() for p in changes):
        backup_root = home / 'slime-config-backups'
        backup_root.mkdir(mode=0o700, exist_ok=True)
        backup = Path(tempfile.mkdtemp(prefix='slime-', dir=backup_root))
        print('백업', backup)
        for p in changes:
            if p.exists():
                replace_file(backup / p.name, old[p])
    if any(read_file(p) != old[p] for p in changes):
        raise ConfigError('설정 파일이 변경되었습니다. 계획을 다시 확인하세요.')
    for p in changes:
        replace_file(p, new[p])
    if create:
        with projects_db.connect_closing(db) as conn:
            pid = projects_db.create_project(conn, name=PROJECT, folders=[root], primary_path=root)
            if activate and not projects_db.get_active_id(conn):
                projects_db.set_active(conn, pid)
    if changes or create:
        print('적용 완료. 실행 중인 작업이 끝난 뒤 필요하면 hermes gateway restart 를 실행하세요.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--plan', action='store_true', help='변경 계획만 표시 (기본)')
    mode.add_argument('--apply', action='store_true', help='변경할 파일을 백업하고 적용')
    parser.add_argument('--mcp', action='store_true', help='설치된 slime-hermes MCP가 미등록이면 추가')
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    from workflow.domains.hermes_agent.runtime_integrity import chat_runtime_mounts
    mounts = chat_runtime_mounts()
    if len(mounts) < 6 or mounts[5] != '/runtime/.venv':
        raise ConfigError('공식 Hermes 설치가 필요합니다.')
    venv = Path(mounts[4])
    if Path(sys.prefix) != venv or not sys.flags.isolated:
        python = str(venv / 'bin/python')
        os.execv(python, [python, '-I', '-B', str(Path(__file__).resolve()), *sys.argv[1:]])
    sys.path.insert(0, mounts[1])
    configure(Path.home() / '.hermes', apply=args.apply, mcp=args.mcp)


if __name__ == '__main__':
    try:
        main()
    except ConfigError as error:
        sys.exit(str(error))
    except Exception as error:
        # YAML·환경 파일 오류에는 키가 있는 원문이 포함될 수 있다.
        sys.exit(f'설정 실패({type(error).__name__}). 공식 설치, config.yaml, .env 및 프로젝트를 확인하세요.')
