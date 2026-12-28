"""검수 요청은 불변이며 각 항목의 확정·착수·완료를 한 트랜잭션에서 검사한다."""
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
from uuid import uuid4

from . import command_ids as commands, report_delivery as delivery

DATABASE = Path(__file__).resolve().parents[4] / '.qa' / 'reports' / 'reviews.sqlite3'
COMPARISON_ROOT = Path(__file__).resolve().parents[3] / '.tmp/test/report-comparisons'
REFERENCE_FILE = "reference.webp"
COMPARISON_FILES = {'before': 'before.webp', 'after': 'after.webp'}
PAGE = '/management/frame/hermes-agent/?page=reports&report='
IDENTIFIER = re.compile(r'[a-zA-Z0-9_-]{1,80}')
PENDING, APPROVED, REJECTED = 'pending', 'approved', 'rejected'
PROCESSING, DONE = 'processing', 'done'
MAX_ROWS = 100
TITLE_BYTES = 300
HTML_BYTES = 200_000
QUESTION_BYTES = 1200
RESULT_BYTES = 2000
MEMO_LIMIT = 2000
MEMO_REVISION = 'memo_revision'
MEMO = 'memo'
DECISIONS = (APPROVED, REJECTED)
FIELDS = {
    commands.REPORT_BIND_COMMAND: {'report_id', delivery.THREAD_FIELD},
    commands.REPORT_DELIVERY_COMMAND: {'report_id'},
    commands.REPORT_LIST_COMMAND: set(),
    commands.REPORT_GET_COMMAND: {'report_id'},
    commands.REPORT_CREATE_COMMAND: {'report_id', 'title', 'html', 'items'},
    commands.REPORT_MEMO_COMMAND: {'report_id', 'item_id', MEMO, MEMO_REVISION},
    commands.REPORT_ANSWER_COMMAND: {'report_id', 'answers'},
    commands.REPORT_CLAIM_COMMAND: {'report_id', 'item_id'},
    commands.REPORT_FINISH_COMMAND: {'report_id', 'item_id', 'claim_id', 'result'},
}


def _text_schema(byte_limit: int) -> dict:
    """한글 등 다중 바이트 입력의 제한은 글자 수와 구분해 안내한다."""
    return {'type': 'string', 'pattern': r'\S', 'note': f'UTF-8 기준 최대 {byte_limit}바이트'}


ID_SCHEMA = {'type': 'string', 'pattern': f'^{IDENTIFIER.pattern}$'}


def _rows_schema(properties: dict) -> dict:
    return {
        'type': 'array', 'minItems': 1, 'maxItems': MAX_ROWS,
        'note': '한 요청에서 항목 ID는 중복될 수 없습니다.',
        'items': {
            'type': 'object', 'required': list(properties),
            'properties': properties, 'additionalProperties': False,
        },
    }


REPORT_FIELD_SCHEMAS = {
    delivery.THREAD_FIELD: {'type': 'string', 'pattern': delivery.THREAD_PATTERN},
    'report_id': ID_SCHEMA,
    'title': _text_schema(TITLE_BYTES),
    'html': _text_schema(HTML_BYTES),
    'items': _rows_schema({'id': ID_SCHEMA, 'question': _text_schema(QUESTION_BYTES)}),
    'answers': _rows_schema({'id': ID_SCHEMA, 'decision': {'type': 'string', 'enum': list(DECISIONS)}}),
    MEMO: {'type': 'string', 'maxLength': MEMO_LIMIT},
    MEMO_REVISION: {'type': 'integer', 'minimum': 0},
    'item_id': ID_SCHEMA,
    'claim_id': {'type': 'string', 'pattern': '^[0-9a-f]{32}$', 'note': '처리 시작 시 발급된 착수 ID'},
    'result': _text_schema(RESULT_BYTES),
}


def validate_text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value.encode()) > limit:
        raise ValueError(f'빈 문자열 또는 {limit}바이트 초과 입력입니다.')


def validate_id(value):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ValueError('ID는 영문, 숫자, 밑줄, 하이픈 1~80자로 지정하세요.')


def validate_rows(rows, fields):
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
        raise ValueError(f'항목은 1~{MAX_ROWS}개여야 합니다.')
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != fields:
            raise ValueError(f'항목 필드를 확인하세요. {sorted(fields)}')
        validate_id(row['id'])
        if row['id'] in seen:
            raise ValueError('항목 ID가 중복됩니다.')
        seen.add(row['id'])


def create_report(payload, now):
    validate_text(payload['title'], TITLE_BYTES)
    validate_text(payload['html'], HTML_BYTES)
    validate_rows(payload['items'], {'id', 'question'})
    for item in payload['items']:
        validate_text(item['question'], QUESTION_BYTES)
    return {**payload, 'created_at': now, 'path': PAGE + payload['report_id'],
            'items': [{**item, 'status': PENDING} for item in payload['items']]}


def save_review_memo(item, payload, now):
    """기존 리포트의 첫 메모는 0에서 시작한다. 다른 탭의 수정과 답변 상태를 보존한다."""
    memo = payload[MEMO]
    revision = payload[MEMO_REVISION]
    if not item or not isinstance(memo, str) or len(memo) > MEMO_LIMIT:
        raise ValueError(f'검수 항목과 메모 길이({MEMO_LIMIT}자 이하)를 확인하세요.')
    if type(revision) is not int or revision != item.get(MEMO_REVISION, 0):
        raise ValueError('다른 화면에서 메모가 변경됐습니다. 작성 내용을 복사하고 새로고침하세요.')
    item.update(memo=memo, memo_revision=revision + 1, memo_saved_at=now)


def transition(report, command, payload, now):
    items = {item['id']: item for item in report['items']}
    if command == commands.REPORT_ANSWER_COMMAND:
        validate_rows(payload['answers'], {'id', 'decision'})
        for answer in payload['answers']:
            item = items.get(answer['id'])
            if not item or item['status'] != PENDING or answer['decision'] not in DECISIONS:
                raise ValueError('미응답 항목만 승인 또는 반려할 수 있습니다. 새로고침하세요.')
            if answer['decision'] == APPROVED:
                attachment = comparison_fields(report['report_id'], item['id'])
                if 'comparison' in attachment and not attachment['comparison']:
                    raise ValueError('비교 이미지 두 장을 모두 확인한 뒤 승인하세요.')
            item.update(status=answer['decision'], answered_at=now)
        return

    validate_id(payload['item_id'])
    item = items.get(payload['item_id'])
    if command == commands.REPORT_MEMO_COMMAND:
        save_review_memo(item, payload, now)
        return
    if command == commands.REPORT_CLAIM_COMMAND:
        if not item or item['status'] != APPROVED:
            raise ValueError('처리 전 승인 항목만 시작할 수 있습니다.')
        item.update(status=PROCESSING, started_at=now, claim_id=uuid4().hex)
        return
    if not item or item['status'] != PROCESSING or item['claim_id'] != payload['claim_id']:
        raise ValueError('처리 중인 항목과 착수 ID를 확인하세요.')
    validate_text(payload['result'], RESULT_BYTES)
    item.update(status=DONE, result=payload['result'], finished_at=now)


def comparison_fields(report_id, item_id):
    """첨부 폴더가 없으면 일반 문항이다. 누락·링크·접근 오류는 비교 불가로 표시한다."""
    validate_id(report_id)
    validate_id(item_id)
    directory = COMPARISON_ROOT / report_id / item_id
    try:
        directory.lstat()
    except FileNotFoundError:
        return {}
    except OSError:
        return {'comparison': None}
    try:
        files = {side: directory / name for side, name in COMPARISON_FILES.items()}
        reference = directory / REFERENCE_FILE
        try:
            reference.lstat()
        except FileNotFoundError:
            pass  # 기존 전후 비교 문항은 원화 없이도 열 수 있다.
        else:
            files['reference'] = reference
        if all(path.resolve(strict=True) == path and path.is_file() and path.stat().st_size
               for path in files.values()):
            return {'comparison': {side: str(path) for side, path in files.items()}}
    except (OSError, RuntimeError):
        return {'comparison': None}
    return {'comparison': None}


def attach_comparisons(report):
    """경로는 응답에만 추가한다. DB 본문과 답변은 바꾸지 않는다."""
    for item in report['items']:
        item.update(comparison_fields(report['report_id'], item['id']))
    return report


def report_summary(report):
    """답변 후 착수·완료된 항목도 승인으로 집계한다. 목록에는 본문과 착수 ID를 노출하지 않는다."""
    counts = Counter(item['status'] for item in report['items'])
    return {
        'report_id': report['report_id'], 'title': report['title'],
        'created_at': report['created_at'], 'path': report['path'],
        'progress': {
            'total': len(report['items']),
            'approved': counts[APPROVED] + counts[PROCESSING] + counts[DONE],
            'rejected': counts[REJECTED],
            'processing': counts[PROCESSING],
            'done': counts[DONE],
        },
    }


def execute_review(command, payload, database=DATABASE):
    """같은 ID로 본문을 교체할 수 없다. 묶음 중 한 건이라도 실패하면 전부 롤백한다."""
    bind_on_create = (command == commands.REPORT_CREATE_COMMAND and isinstance(payload, dict)
                      and delivery.THREAD_FIELD in payload)
    if bind_on_create:
        payload = payload.copy()
        target = payload.pop(delivery.THREAD_FIELD)
    if not isinstance(payload, dict) or set(payload) != FIELDS[command]:
        raise ValueError('리포트 요청 필드를 확인하세요.')
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS reports (id TEXT PRIMARY KEY, body TEXT NOT NULL)')
        delivery.ensure_tables(db)
        if command == commands.REPORT_LIST_COMMAND:
            rows = db.execute("SELECT body FROM reports ORDER BY rowid DESC")
            return {'reports': [report_summary(json.loads(body)) for body, in rows]}

        key = payload['report_id']
        validate_id(key)
        if command != commands.REPORT_GET_COMMAND:
            db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT body FROM reports WHERE id=?', (key,)).fetchone()
        now = datetime.now(timezone.utc).isoformat()
        if command == commands.REPORT_CREATE_COMMAND:
            if row:
                raise ValueError('이미 등록된 리포트입니다. 변경본은 새 리비전으로 등록하세요.')
            report = create_report(payload, now)
            if bind_on_create:
                delivery.register(db, key, target)
            db.execute('INSERT INTO reports VALUES (?,?)', (key, json.dumps(report, ensure_ascii=False)))
        else:
            if not row:
                raise ValueError('등록되지 않은 리포트입니다.')
            if command == commands.REPORT_BIND_COMMAND:
                delivery.register(db, key, payload[delivery.THREAD_FIELD])
                return delivery.status(db, key)
            if command == commands.REPORT_DELIVERY_COMMAND:
                return delivery.status(db, key)
            report = json.loads(row[0])
            if command != commands.REPORT_GET_COMMAND:
                transition(report, command, payload, now)
                if command == commands.REPORT_ANSWER_COMMAND:
                    count = sum(answer['decision'] == APPROVED for answer in payload['answers'])
                    delivery.record_approval(db, key, count)
                db.execute('UPDATE reports SET body=? WHERE id=?', (json.dumps(report, ensure_ascii=False), key))
    return attach_comparisons(report)
