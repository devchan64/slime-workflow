"""워크플로 서버의 시트별 표시 라벨."""
from .sheet_commands import SHEET_SEARCH_COMMAND
from contextlib import closing
from pathlib import Path
import sqlite3

DATABASE = Path(__file__).resolve().parents[3] / '.local/sprite-labels.sqlite3'


def labels_for(source):
    if not DATABASE.exists():
        return {}
    with closing(sqlite3.connect(DATABASE)) as db:
        ensure_table(db)
        return dict(db.execute('SELECT path, label FROM labels WHERE source=?', (source,)))


def ensure_table(db):
    db.execute('CREATE TABLE IF NOT EXISTS labels(source TEXT, path TEXT, label TEXT, PRIMARY KEY(source,path))')


def save_label(payload):
    from .sprite_sheet_editor import execute_sprite_asset_command
    if (not isinstance(payload, dict) or set(payload) != {'source','path','sha256','previous','label'}
            or not all(isinstance(v, str) for v in payload.values())):
        raise ValueError('라벨 변경 입력을 확인하세요.')
    source, path, label = payload['source'], payload['path'], payload['label'].strip()
    if payload['label'] and (not label or len(label)>120 or not payload['label'].isprintable()):
        raise ValueError('라벨은 한 줄로 1~120자를 입력하세요.')
    items = execute_sprite_asset_command(SHEET_SEARCH_COMMAND, {'source':source, 'query':''})['items']
    if not any(i['path']==path and i['sha256']==payload['sha256'] for i in items):
        raise ValueError('시트가 변경되었습니다. 다시 검색하세요.')
    DATABASE.parent.mkdir(exist_ok=True)
    with closing(sqlite3.connect(DATABASE)) as db, db:
        ensure_table(db)
        db.execute('BEGIN IMMEDIATE')
        key = (source, path)
        row = db.execute('SELECT label FROM labels WHERE source=? AND path=?', key).fetchone()
        if (row[0] if row else '') != payload['previous']:
            raise ValueError('라벨이 변경되었습니다. 다시 검색하세요.')
        if label:
            db.execute('INSERT OR REPLACE INTO labels VALUES(?,?,?)', (*key,label))
        else:
            db.execute('DELETE FROM labels WHERE source=? AND path=?', key)
    return {'displayLabel':label}
