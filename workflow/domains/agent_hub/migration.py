"""Import the legacy hub into the workflow DB without changing the source."""
from pathlib import Path
import sqlite3

from .store import HubStore

TABLES = ('agents', 'tasks', 'messages', 'notes', 'path_locks')


def import_legacy_hub(source: Path, destination: Path, workspace_root: Path) -> dict:
    source = Path(source).resolve(strict=True)
    destination = Path(destination).resolve(strict=True)
    if source == destination:
        raise ValueError('원본과 대상 DB가 같습니다.')
    # Do not initialize or migrate unrelated schemas; establish hub tables first.
    HubStore(destination, workspace_root)
    conn = sqlite3.connect(destination, timeout=15, isolation_level=None, uri=True)
    try:
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('ATTACH DATABASE ? AS legacy', (source.as_uri() + '?mode=ro',))
        conn.execute('BEGIN IMMEDIATE')
        conn.execute('CREATE TABLE IF NOT EXISTS agent_hub_migration (source TEXT PRIMARY KEY, imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)')
        if conn.execute('SELECT 1 FROM agent_hub_migration WHERE source=?', (str(source),)).fetchone():
            conn.execute('COMMIT')
            return {'status': 'already_imported'}
        for table in TABLES:
            existing = conn.execute(f'SELECT count(*) FROM agent_hub_{table}').fetchone()[0]
            if existing:
                raise ValueError(f'대상 agent_hub_{table}에 이미 데이터가 있어 이전을 중단합니다.')
            columns = [row[1] for row in conn.execute(f'PRAGMA legacy.table_info({table})')]
            target_columns = [row[1] for row in conn.execute(f'PRAGMA main.table_info(agent_hub_{table})')]
            if not columns or columns != target_columns:
                raise ValueError(f'{table} 스키마가 일치하지 않습니다.')
            conn.execute(f'INSERT INTO agent_hub_{table} SELECT * FROM legacy.{table}')
        if conn.execute('PRAGMA foreign_key_check').fetchone():
            raise ValueError('이전 결과 외래 키 검증 실패')
        conn.execute('INSERT INTO agent_hub_migration(source) VALUES (?)', (str(source),))
        counts = {t: conn.execute(f'SELECT count(*) FROM agent_hub_{t}').fetchone()[0] for t in TABLES}
        conn.execute('COMMIT')
        return {'status': 'imported', 'counts': counts}
    except BaseException:
        if conn.in_transaction:
            conn.execute('ROLLBACK')
        raise
    finally:
        conn.close()
