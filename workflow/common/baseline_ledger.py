"""제작 시트 전용 SQLite 테이블과 소유자별 Git 원장."""
import fcntl
import json
import yaml
from workflow.common.strict_yaml import UniqueConfigLoader
import sqlite3
import re
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile


def encode_baseline(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(',', ':')).encode()


class BaselineDumper(yaml.SafeDumper):
    def increase_indent(self, flow=False, indentless=False):
        return super().increase_indent(flow, False)


def baseline_yaml(rows):
    document = dict(schema=1, sha256=sha256(encode_baseline(rows)).hexdigest(), sheets=rows)
    return yaml.dump(document, Dumper=BaselineDumper, allow_unicode=True, sort_keys=True,
                     default_flow_style=False, width=1000000).encode()


def read_baseline_document(ledger):
    document = yaml.load(ledger.read_bytes(), Loader=UniqueConfigLoader)
    if (not isinstance(document, dict) or set(document) != {'schema', 'sha256', 'sheets'}
            or type(document['schema']) is not int or document['schema'] != 1
            or not isinstance(document['sheets'], list)
            or document['sha256'] != sha256(encode_baseline(document['sheets'])).hexdigest()):
        raise ValueError(f'베이스라인 원장 검증 실패 {ledger}')
    seen = set()
    for row in document['sheets']:
        if (not isinstance(row, list) or len(row) != 3 or not isinstance(row[0], str)
                or not isinstance(row[1], dict) or not isinstance(row[2], dict)
                or not isinstance(row[1].get('layout'), dict) or not isinstance(row[2].get('frames'), list)
                or row[1]['layout'].get('frame_count') != len(row[2]['frames'])
                or not isinstance(row[2].get('sha256'), str) or not re.fullmatch('[0-9a-f]{64}', row[2]['sha256'])
                or row[1].get('image_sha256') != row[2]['sha256']
                or row[0] in seen or baseline_owner(row[0]) != ledger.stem):
            raise ValueError(f'베이스라인 시트 형식 오류 {ledger}')
        seen.add(row[0])
    return document


def baseline_digest(metadata, coordinates):
    return sha256(encode_baseline([metadata, coordinates])).hexdigest()


def baseline_owner(path):
    parts = Path(path).parts
    if len(parts) < 3 or '..' in parts or Path(path).is_absolute() or not path.endswith('.png'):
        raise ValueError('베이스라인 경로 오류')
    if not all(re.fullmatch(r'[a-z0-9][a-z0-9_-]*', key) for key in parts[:2]):
        raise ValueError('베이스라인 소유자 형식 오류')
    return '-'.join(parts[:2])


def snapshot_path(root, owner):
    return root.parent / 'ledger' / 'baselines' / (owner + '.yaml')


def publish_owner(database, root, owner):
    rows = [[key, json.loads(data), json.loads(frames)] for key, data, frames in database.execute(
        'SELECT path, metadata, coordinates FROM baseline_sheets WHERE owner=? ORDER BY path', (owner,))]
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]*', owner) or any(baseline_owner(row[0]) != owner for row in rows):
        raise ValueError('베이스라인 소유자 불일치')
    target = snapshot_path(root, owner)
    digest = sha256(encode_baseline(rows)).hexdigest()
    database.execute('INSERT OR REPLACE INTO baseline_versions VALUES (?,?)', (owner, digest))
    raw = baseline_yaml(rows)
    if target.exists() and target.read_bytes() == raw:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete=False) as output:
        output.write(raw)
    Path(output.name).replace(target)


@contextmanager
def baseline_database(root):
    # Git에서 변경된 소유자만 복원하고 쓰기 트랜잭션이 끝날 때 해당 원장을 갱신한다.
    local = root.parent / '.local' / 'baseline'
    local.mkdir(parents=True, exist_ok=True)
    with (local / 'write.lock').open('a') as lock, closing(sqlite3.connect(local / 'sheets.sqlite')) as database:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with database:
            database.execute('CREATE TABLE IF NOT EXISTS baseline_sheets(path TEXT PRIMARY KEY, owner TEXT NOT NULL, metadata BLOB NOT NULL, coordinates BLOB NOT NULL)')
            database.execute('CREATE TABLE IF NOT EXISTS baseline_versions(owner TEXT PRIMARY KEY, digest TEXT NOT NULL)')
            versions = dict(database.execute('SELECT owner, digest FROM baseline_versions'))
            seen = set()
            for ledger in sorted((root.parent / 'ledger' / 'baselines').glob('*.yaml')):
                if ledger.is_symlink():
                    raise ValueError('베이스라인 원장 링크 거절')
                document = read_baseline_document(ledger)
                seen.add(ledger.stem)
                if versions.get(ledger.stem) == document['sha256']:
                    continue
                database.execute('DELETE FROM baseline_sheets WHERE owner=?', (ledger.stem,))
                database.execute('INSERT OR REPLACE INTO baseline_versions VALUES (?,?)', (ledger.stem, document['sha256']))
                for path, metadata, coordinates in document['sheets']:
                    if baseline_owner(path) != ledger.stem or not (root / path).resolve().is_relative_to(root.resolve()):
                        raise ValueError('베이스라인 소유자 오류')
                    database.execute('INSERT INTO baseline_sheets VALUES (?,?,?,?)',
                                     (path, ledger.stem, encode_baseline(metadata), encode_baseline(coordinates)))
            for owner in versions.keys() - seen:
                database.execute('DELETE FROM baseline_sheets WHERE owner=?', (owner,))
                database.execute('DELETE FROM baseline_versions WHERE owner=?', (owner,))
            database.execute('CREATE TEMP TABLE changed_owners(owner TEXT PRIMARY KEY)')
            for operation, row in [('INSERT', 'NEW'), ('UPDATE', 'NEW'), ('DELETE', 'OLD')]:
                database.execute(f'''CREATE TEMP TRIGGER changed_{operation} AFTER {operation} ON baseline_sheets
                    BEGIN INSERT OR IGNORE INTO changed_owners VALUES ({row}.owner); END''')
            yield database
            for owner, in database.execute('SELECT owner FROM changed_owners'):
                publish_owner(database, root, owner)


def read_baselines(root):
    with baseline_database(root) as database:
        return {path: (root / path, json.loads(metadata), json.loads(coordinates))
                for path, metadata, coordinates in database.execute('SELECT path, metadata, coordinates FROM baseline_sheets ORDER BY path')}


def save_baseline(root, path, metadata, coordinates, expected=None):
    owner = baseline_owner(path)
    image = (root / path).resolve()
    if not image.is_relative_to(root.resolve()) or sha256(image.read_bytes()).hexdigest() != coordinates['sha256']:
        raise ValueError('베이스라인 이미지 해시 불일치')
    if len(coordinates['frames']) != metadata['layout']['frame_count']:
        raise ValueError('베이스라인 프레임 수 불일치')
    with baseline_database(root) as database:
        previous = database.execute('SELECT metadata, coordinates FROM baseline_sheets WHERE path=?', (path,)).fetchone()
        if (baseline_digest(*map(json.loads, previous)) if previous else None) != expected:
            raise ValueError('베이스라인 변경 충돌')
        metadata['image_sha256'] = coordinates['sha256']
        database.execute('INSERT OR REPLACE INTO baseline_sheets VALUES (?,?,?,?)',
                         (path, owner, encode_baseline(metadata), encode_baseline(coordinates)))


def save_main_baseline(root, path, metadata, coordinates, expected):
    """수정된 v1 시트를 같은 소유자의 main 경로로 옮겨 한 번에 발행한다."""
    target = re.sub(r'-v1(?=\.png$)', '-main', path)
    if target != path:
        target = re.sub(r"-[0-9]+frames-main[.]png$", f"-{len(coordinates['frames'])}frames-main.png", target)
    if target == path:
        save_baseline(root, path, metadata, coordinates, expected)
        return path
    owner = baseline_owner(path)
    source, dest = root / path, root / target
    if not source.resolve().is_relative_to(root.resolve()) or source.is_symlink():
        raise ValueError('베이스라인 경로 오류')
    if len(coordinates['frames']) != metadata['layout']['frame_count']:
        raise ValueError('베이스라인 프레임 수 불일치')
    metadata['image'] = coordinates['image'] = dest.name
    metadata['coordinates'] = dest.stem + '.coordinates.json'
    metadata['image_sha256'] = coordinates['sha256']
    linked = False
    try:
        with baseline_database(root) as db:
            row = db.execute('SELECT metadata, coordinates FROM baseline_sheets WHERE path=?', (path,)).fetchone()
            if not row or baseline_digest(*map(json.loads,row)) != expected:
                raise ValueError('베이스라인 변경 충돌')
            if sha256(source.read_bytes()).hexdigest() != coordinates['sha256']:
                raise ValueError('베이스라인 이미지 해시 불일치')
            if dest.exists() or db.execute('SELECT 1 FROM baseline_sheets WHERE path=?',(target,)).fetchone():
                raise ValueError('이미 같은 이름의 main 시트가 있습니다.')
            dest.hardlink_to(source)
            linked = True
            db.execute('UPDATE baseline_sheets SET path=?,metadata=?,coordinates=? WHERE path=? AND owner=?',
                       (target,encode_baseline(metadata),encode_baseline(coordinates),path,owner))
    except Exception:
        if linked:
            dest.unlink()
        raise
    source.unlink()
    return target
