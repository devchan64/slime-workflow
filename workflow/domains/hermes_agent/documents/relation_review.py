"""원고 수정 영수증에 포함할 규칙 관계 검토 대상을 계산한다."""
from collections import Counter, defaultdict
from pathlib import Path
from difflib import SequenceMatcher
from hashlib import sha256
import json

RELATION_PENDING_STATUS = 'pending'
RELATION_QUEUED_STATUS = 'queued'
RELATION_FAILED_STATUS = 'failed'
RELATION_APPROVED_STATUS = 'approved'
RELATION_REJECTED_STATUS = 'rejected'
RELATION_RECHECK_STATUS = 'recheck'
NO_RELATION_STATUS = 'no_relation'
RETRYABLE_STATUSES = (RELATION_QUEUED_STATUS, RELATION_FAILED_STATUS)


def passage_at(path, revision, line, source):
    identity = json.dumps([path, revision, line], ensure_ascii=False).encode()
    return {'id': sha256(identity).hexdigest(), 'path': path, 'revision': revision,
            'line': line, 'source': source}


def changed_passages(changes):
    """수정 판본에서 새로 추가되거나 교체된 본문 줄의 정확한 위치를 보존한다."""
    passages = []
    for change in changes:
        path = change['path']
        if not path.endswith('.md'):
            continue
        before = (change['before'] or '').splitlines()
        after = change['after'].splitlines()
        for operation, _, _, start, end in SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
            if operation not in ('replace', 'insert'):
                continue
            for index in range(start, end):
                source = after[index]
                if not source.strip() or source.lstrip().startswith('#'):
                    continue
                passages.append(passage_at(path, change['after_hash'], index + 1, source))
    return passages


def suggest_passage_relation(passage, rules):
    """실행 중인 고정 헤르메스 모델에서 원문 인용을 포함한 제안 하나를 받는다."""
    from .runtime import request_structured_result

    no_relation = 'NONE'
    schema = {
        'type': 'object',
        'properties': {
            'rule': {'type': 'string', 'enum': [*rules, no_relation]},
            'citation': {'type': 'string'},
        },
        'required': ['rule', 'citation'],
        'additionalProperties': False,
    }
    result = request_structured_result(
        '원고가 직접 설명하는 규칙 하나를 고르고 근거를 원문 그대로 인용하세요. '
        '단어만 겹치거나 관련 규칙이 없으면 NONE과 빈 인용문을 반환하세요.',
        {'rules': {key: value['title'] for key, value in rules.items()}, 'passage': passage['source']},
        schema, 384,
    )
    rule, citation = result['rule'], result['citation']
    if rule == no_relation:
        if citation:
            raise ValueError('관계 없음 판정에는 인용문이 없어야 합니다.')
        return None
    if rule not in rules or not citation.strip() or citation not in passage['source']:
        raise ValueError('원고와 규칙에서 제안의 근거를 확인할 수 없습니다.')
    return {'rule': rule, 'rule_path': rules[rule]['path'], 'rule_revision': rules[rule]['hash'],
            'citation': citation}


def relation_database(config):
    from contextlib import closing
    import sqlite3
    from pathlib import Path

    db = sqlite3.connect(Path(config['state_root']) / 'relation-review.sqlite3', timeout=10)
    db.row_factory = sqlite3.Row
    db.execute('''CREATE TABLE IF NOT EXISTS passage (
        id TEXT PRIMARY KEY, path TEXT NOT NULL, revision TEXT NOT NULL, line INTEGER NOT NULL,
        source TEXT NOT NULL, model TEXT NOT NULL, status TEXT NOT NULL, suggestion TEXT, error TEXT)''')
    db.execute('''CREATE TABLE IF NOT EXISTS decision (
        passage_id TEXT NOT NULL, status TEXT NOT NULL, recorded_at TEXT DEFAULT CURRENT_TIMESTAMP)''')
    with db:
        db.execute('BEGIN IMMEDIATE')
        if 'suggestion' not in {col['name'] for col in db.execute('PRAGMA table_info(decision)')}:
            db.execute('ALTER TABLE decision ADD COLUMN suggestion TEXT')
        migration_params = (RELATION_RECHECK_STATUS, RELATION_PENDING_STATUS, *RETRYABLE_STATUSES)
        legacy = """status IN (?,?,?) AND
                    replace(replace(replace(lower(model), '-', ''), ' ', ''), '_', '') LIKE '%llama3%'"""
        db.execute(f"INSERT INTO decision(passage_id,status) SELECT id,? FROM passage WHERE {legacy}", migration_params)
        db.execute(f"UPDATE passage SET status=? WHERE {legacy}", migration_params)
    return closing(db)


def register_revision(config, changes, passages):
    from .prepare import MODEL_UPSTREAM_NAME

    candidates = {p['id']: p for p in passages}
    with relation_database(config) as db, db:
        for change in changes:
            path, revision = change['path'], change['after_hash']
            before_counts = Counter((change['before'] or '').splitlines())
            positions = defaultdict(list)
            for line, source in enumerate(change['after'].splitlines(), 1):
                positions[source].append(line)
            rows = db.execute("SELECT * FROM passage WHERE path=? AND revision<>? AND status<>? AND (status<>? OR revision=?)",
                              (path, revision, RELATION_REJECTED_STATUS, RELATION_RECHECK_STATUS, change['before_hash'])).fetchall()
            for row in rows:
                if row['status'] != RELATION_RECHECK_STATUS:
                    db.execute("INSERT INTO decision(passage_id,status,suggestion) VALUES (?,?,?)", (row['id'], RELATION_RECHECK_STATUS, row['suggestion']))
                    db.execute("UPDATE passage SET status=? WHERE id=?", (RELATION_RECHECK_STATUS, row['id']))
                if row['revision'] != change['before_hash']:
                    continue
                source = row['source']
                lines = positions.get(source, [])
                unique = len(lines) == 1 and before_counts[source] == 1
                for line in lines:
                    current = passage_at(path, revision, line, source)
                    candidates[current['id']] = current
                    if unique and row['status'] == RELATION_APPROVED_STATUS:
                        db.execute("""INSERT INTO passage(id,path,revision,line,source,model,status,suggestion)
                                      VALUES (?,?,?,?,?,?,?,?)
                                      ON CONFLICT(id) DO UPDATE SET status=excluded.status,suggestion=excluded.suggestion,
                                      model=excluded.model,error=NULL""",
                                   (current['id'], path, revision, line, source, row['model'], RELATION_APPROVED_STATUS, row['suggestion']))
                        db.execute("INSERT INTO decision(passage_id,status) VALUES (?,?)", (current['id'], RELATION_APPROVED_STATUS))
        for p in candidates.values():
            db.execute("""INSERT INTO passage(id,path,revision,line,source,model,status) VALUES (?,?,?,?,?,?,?)
                          ON CONFLICT(id) DO UPDATE SET status=excluded.status,error=NULL WHERE passage.status=?""",
                       (p['id'], p['path'], p['revision'], p['line'], p['source'], MODEL_UPSTREAM_NAME,
                        RELATION_QUEUED_STATUS, RELATION_RECHECK_STATUS))
        for change in changes:
            dependents = db.execute("""SELECT * FROM passage WHERE status IN (?,?)
                                       AND json_extract(suggestion,'$.rule_path')=?""", (RELATION_PENDING_STATUS, RELATION_APPROVED_STATUS, change['path'])).fetchall()
            refresh_rule_status(db, config, dependents)
    return list(candidates)


def refresh_rule_status(db, config, rows):
    from .documents import resolve_workspace_read

    revisions = {}
    for row in rows:
        if row['status'] not in (RELATION_APPROVED_STATUS, RELATION_PENDING_STATUS):
            continue
        proposal = json.loads(row['suggestion'])
        path = proposal['rule_path']
        if path not in revisions:
            try:
                revisions[path] = sha256(resolve_workspace_read(config, path).read_bytes()).hexdigest()
            except FileNotFoundError:
                revisions[path] = None
        if revisions[path] != proposal['rule_revision']:
            db.execute("UPDATE passage SET status=? WHERE id=?", (RELATION_RECHECK_STATUS, row['id']))
            db.execute("INSERT INTO decision(passage_id,status,suggestion) VALUES (?,?,?)", (row['id'], RELATION_RECHECK_STATUS, row['suggestion']))




def list_reviews(config, offset=0):
    if type(offset) is not int or offset < 0:
        raise ValueError('검토 목록 위치 오류')
    with relation_database(config) as db, db:
        db.execute("BEGIN IMMEDIATE")
        records = db.execute('SELECT * FROM passage ORDER BY rowid DESC LIMIT 21 OFFSET ?', (offset,)).fetchall()
        refresh_rule_status(db, config, records[:20])
        items = []
        for record in records[:20]:
            row = dict(db.execute('SELECT * FROM passage WHERE id=?', (record['id'],)).fetchone())
            row['suggestion'] = json.loads(row['suggestion']) if row['suggestion'] else None
            if row['status'] == RELATION_RECHECK_STATUS:
                from .documents import resolve_workspace_read
                path = resolve_workspace_read(config, row['path'])
                row['can_retry'] = path.is_file() and sha256(path.read_bytes()).hexdigest() == row['revision']
            row['history'] = [dict(entry) for entry in db.execute(
                'SELECT status,recorded_at,suggestion FROM decision WHERE passage_id=? ORDER BY rowid', (row['id'],))]
            for event in row['history']:
                event['suggestion'] = json.loads(event['suggestion']) if event['suggestion'] else None
            items.append(row)
        return {'items': items, 'next_offset': offset + 20 if len(records) > 20 else None}


def decide_relation(config, identifier, decision):
    from pathlib import Path
    from .documents import resolve_workspace_read

    if decision not in (RELATION_APPROVED_STATUS, RELATION_REJECTED_STATUS):
        raise ValueError('관계 승인 또는 기각을 선택하세요.')
    with relation_database(config) as db, db:
        row = db.execute('SELECT * FROM passage WHERE id=?', (identifier,)).fetchone()
        if row is None or row['status'] not in (RELATION_PENDING_STATUS, decision):
            raise ValueError('현재 검토할 수 없는 관계입니다.')
        proposal = json.loads(row['suggestion'])
        for path, revision in [(row['path'], row['revision']), (proposal['rule_path'], proposal['rule_revision'])]:
            if sha256(resolve_workspace_read(config, path).read_bytes()).hexdigest() != revision:
                raise ValueError('원문 또는 규칙 판본이 변경되었습니다.')
        if row['status'] != decision:
            db.execute('UPDATE passage SET status=? WHERE id=?', (decision, identifier))
            db.execute('INSERT INTO decision(passage_id,status) VALUES (?,?)', (identifier, decision))
        return {'id': identifier, 'status': decision}


def schedule_relations(config, identifiers):
    import threading
    if identifiers:
        threading.Thread(target=process_relations, args=(config, identifiers),
                         name='hermes-document-relations', daemon=True).start()


def retry_relation(config, identifier):
    with relation_database(config) as db, db:
        row = db.execute('SELECT * FROM passage WHERE id=?', (identifier,)).fetchone()
        if row and row['status'] == RELATION_RECHECK_STATUS:
            from .documents import resolve_workspace_read
            source = resolve_workspace_read(config, row['path'])
            if not source.is_file() or sha256(source.read_bytes()).hexdigest() != row['revision']:
                raise ValueError('재추출에는 현재 원고 판본이 필요합니다.')
        elif not row or row['status'] not in RETRYABLE_STATUSES:
            raise ValueError('다시 추출할 수 있는 관계 검토 건을 선택하세요.')
        db.execute("UPDATE passage SET status=?,error=NULL WHERE id=?", (RELATION_QUEUED_STATUS, identifier))
    schedule_relations(config, [identifier])
    return {'id': identifier, 'status': RELATION_QUEUED_STATUS}


def process_relations(config, identifiers):
    import fcntl
    from pathlib import Path
    # 한 작업 공간의 중복 접수는 이전 결과가 기록된 뒤 다시 상태를 확인한다.
    with (Path(config['state_root']) / 'relation-worker.lock').open('a') as worker_lock:
        fcntl.flock(worker_lock, fcntl.LOCK_EX)
        _process_relations(config, identifiers)


def _process_relations(config, identifiers):
    from pathlib import Path
    from . import prepare, runtime
    from .documents import scan_workspace_documents

    with relation_database(config) as db:
        rows = [row for identifier in identifiers if (row := db.execute(
            "SELECT * FROM passage WHERE id=? AND status IN (?,?)", (identifier, *RETRYABLE_STATUSES)).fetchone())]
        if not rows:
            return
        try:
            from .design_references import rule_documents
            rules = rule_documents(scan_workspace_documents(config))
            if not rules:
                raise ValueError('후보 규칙이 없습니다.')
            with prepare.lock_gpu_runtime(), runtime.start_managed_server(Path(config['state_root'])):
                for row in rows:
                    suggestion = suggest_passage_relation(row, rules)
                    with db:
                        db.execute("""UPDATE passage SET suggestion=?, status=?,error=NULL
                                      WHERE id=? AND status IN (?,?)""",
                                   (json.dumps(suggestion, ensure_ascii=False), RELATION_PENDING_STATUS if suggestion else NO_RELATION_STATUS,
                                    row['id'], *RETRYABLE_STATUSES))
        except Exception as error:
            with db:
                db.executemany("UPDATE passage SET status=?,error=? WHERE id=? AND status IN (?,?)",
                               [(RELATION_FAILED_STATUS, str(error), row['id'], *RETRYABLE_STATUSES) for row in rows])


def attach_approved_relations(config, documents, ranked_chunks):
    """혼합 검색 순서와 후보를 유지하고 현재 판본의 승인 근거만 표시한다."""
    from pathlib import Path

    if not (Path(config['state_root']) / 'relation-review.sqlite3').exists():
        return ranked_chunks
    with relation_database(config) as db:
        for chunk in ranked_chunks:
            document = documents[chunk['path']]
            records = db.execute("SELECT * FROM passage WHERE status=? AND path=? AND revision=?",
                                 (RELATION_APPROVED_STATUS, chunk['path'], document['hash']))
            first_line = document['text'].count('\n', 0, chunk['start']) + 1
            last_line = document['text'].count('\n', 0, max(chunk['start'], chunk['end'] - 1)) + 1
            for row in records:
                if first_line <= row['line'] <= last_line:
                    proposal = json.loads(row['suggestion'])
                    if documents.get(proposal['rule_path'], {}).get('hash') == proposal['rule_revision']:
                        chunk.setdefault('approved_relations', []).append({
                            'id': row['id'], 'source_revision': row['revision'], 'line': row['line'], **proposal})
    return ranked_chunks
