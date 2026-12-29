"""리포트 답변·메모와 같은 DB 트랜잭션에 알림을 저장하고 게이트웨이에서 전달한다."""
from contextlib import closing
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
from uuid import UUID

THREAD_FIELD = 'notify_thread_id'
AUTHOR_FIELD = 'author_thread_id'
COORDINATOR_FIELD = 'coordinator_thread_id'
PAIR_FIELDS = (AUTHOR_FIELD, COORDINATOR_FIELD)
AUTHOR = 'author'
COORDINATOR = 'coordinator'
SOLO = 'solo'
ROLE_GUIDANCE = {
    AUTHOR: '작성 세션은 답변을 재검토하고 필요한 후보와 검증 근거를 준비하세요. 착수·반영·완료는 총괄이 담당합니다.',
    COORDINATOR: '총괄 세션은 작성 세션의 검증 근거를 확인하고 승인된 미착수 항목만 처리하세요.',
    SOLO: '승인된 미착수 항목만 처리하고 반려·메모는 재검토하세요.',
}
THREAD_ENV = 'CODEX_THREAD_ID'
THREAD_PATTERN = '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
WAITING = 'waiting'
UNKNOWN = 'unknown'
QUEUED = 'queued'
CLI_ENV = 'CODEX_CLI_PATH'
CLI_NAME = 'codex'
CLI_TIMEOUT = 30
QUEUE_ARGS = ('queue', '--thread')
MESSAGE_FLAG = '--message'
RESUME_FLAG = '--resume'


def with_session(payload, thread_id=None):
    """CLI·MCP 호출자에서만 세션을 결정한다. 게이트웨이 프로세스의 환경은 사용하지 않는다."""
    target = thread_id if thread_id is not None else os.environ.get(THREAD_ENV)
    if not target or THREAD_FIELD in payload:
        return payload
    return {**payload, THREAD_FIELD: target}


def ensure_tables(db):
    db.execute('CREATE TABLE IF NOT EXISTS report_targets (report_id TEXT PRIMARY KEY, thread_id TEXT NOT NULL)')
    db.execute('''CREATE TABLE IF NOT EXISTS report_notifications (
        id INTEGER PRIMARY KEY, report_id TEXT NOT NULL, approved_count INTEGER NOT NULL,
        status TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '')''')

    # 기존 승인 큐의 식별자와 전송 이력은 유지한다. 수신자는 이벤트 발생 시점에 고정한다.
    db.execute("""CREATE TABLE IF NOT EXISTS report_pairs (
        report_id TEXT PRIMARY KEY, author TEXT NOT NULL, coordinator TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS report_recipients (
        event_id INTEGER PRIMARY KEY, recipient TEXT NOT NULL, role TEXT NOT NULL,
        rejected_count INTEGER NOT NULL, memo_count INTEGER NOT NULL)""")


def validate_thread(thread_id):
    if not isinstance(thread_id, str) or str(UUID(thread_id)) != thread_id:
        raise ValueError('알림 대상 Codex 세션 UUID를 확인하세요.')


def register(db, report_id, thread_id, partners):
    """기존 수신자는 바꾸지 않고 작성자 또는 총괄 한 명을 추가할 수 있다."""
    validate_thread(thread_id)
    db.execute('INSERT OR IGNORE INTO report_targets VALUES (?,?)', (report_id, thread_id))
    if target_for(db, report_id) != thread_id:
        raise ValueError('이미 다른 세션에 연결된 리포트입니다.')
    if not partners:
        return
    if len(partners) != 1:
        raise ValueError('추가 대상은 작성자 또는 총괄 한 명만 지정하세요.')
    validate_thread(next(iter(partners.values())))
    pair = (partners.get(AUTHOR_FIELD, thread_id), partners.get(COORDINATOR_FIELD, thread_id))
    db.execute('INSERT OR IGNORE INTO report_pairs VALUES (?,?,?)', (report_id, *pair))
    if pair_for(db, report_id) != pair:
        raise ValueError('이미 다른 작성자 또는 총괄에 연결된 리포트입니다.')


def pair_for(db, report_id):
    return db.execute('SELECT author, coordinator FROM report_pairs WHERE report_id=?', (report_id,)).fetchone()


def target_for(db, report_id):
    row = db.execute('SELECT thread_id FROM report_targets WHERE report_id=?', (report_id,)).fetchone()
    return row[0] if row else None


# 구버전에서 접수한 알림에는 보조 행이 없어 원래 수신자 한 명에게만 보낸다.
EVENTS = """SELECT id,report_id,COALESCE(recipient,thread_id),COALESCE(role,?),
                   approved_count,COALESCE(rejected_count,0),COALESCE(memo_count,0),status,detail
            FROM report_notifications JOIN report_targets USING(report_id)
            LEFT JOIN report_recipients ON event_id=id """


def status(db, report_id):
    events = db.execute(EVENTS + 'WHERE report_id=? ORDER BY id', (SOLO, report_id))
    result = {'report_id': report_id, THREAD_FIELD: target_for(db, report_id),
              'notifications': [dict(id=i, thread_id=thread, role=role, approved_count=yes,
                                     rejected_count=no, memo_count=memos, status=state, detail=detail)
                                for i, _, thread, role, yes, no, memos, state, detail in events]}
    pair = pair_for(db, report_id)
    if pair:
        result[AUTHOR_FIELD], result[COORDINATOR_FIELD] = pair
    return result


def recipients(db, report_id):
    pair = pair_for(db, report_id)
    if pair and pair[0] != pair[1]:
        return [(pair[0], AUTHOR), (pair[1], COORDINATOR)]
    primary = target_for(db, report_id)
    return [(primary, SOLO)] if primary else []


def record_response(db, report_id, approved=0, rejected=0, memos=0):
    """답변 묶음이나 메모 변경 한 건당 수신자별로 한 번만 같은 트랜잭션에 기록한다."""
    for thread, role in recipients(db, report_id):
        event = db.execute('INSERT INTO report_notifications(report_id,approved_count,status) VALUES (?,?,?)',
                           (report_id, approved, WAITING))
        db.execute('INSERT INTO report_recipients VALUES (?,?,?,?,?)',
                   (event.lastrowid, thread, role, rejected, memos))


def queue_notice(thread_id, report_id, role, approved, rejected, memos, runner):
    summary = (f'승인 {approved}건, 반려 {rejected}건 중 메모가 있는 항목은 {memos}건입니다.'
               if approved or rejected else f'확정된 항목의 메모 {memos}건이 변경됐습니다.')
    message = (f'검수 리포트 {report_id}에서 {summary} '
               f'get_review_report로 최신 답변과 메모를 확인하세요. {ROLE_GUIDANCE[role]} '
               '이 알림은 서비스 재시작이나 별도 작업을 승인하지 않습니다.')
    binary = os.environ.get(CLI_ENV) or shutil.which(CLI_NAME) or str(Path.home() / '.local/bin' / CLI_NAME)
    args = [binary, *QUEUE_ARGS, thread_id, MESSAGE_FLAG, message, RESUME_FLAG]
    try:
        result = runner(args, capture_output=True, text=True, timeout=CLI_TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return UNKNOWN, type(exc).__name__
    if result.returncode:
        return UNKNOWN, f'종료 코드 {result.returncode}'
    return QUEUED, '큐 접수, 세션 재개 여부 별도 확인'


def deliver_reviews(database: Path, runner=subprocess.run):
    """전송 전에 선점·커밋한다. 전송 도중 중단된 건은 중복 실행 방지를 위해 unknown으로 둔다."""
    if not database.is_file():
        return
    with closing(sqlite3.connect(database, isolation_level=None)) as db:
        ensure_tables(db)
        rows = db.execute(EVENTS + 'WHERE status=? ORDER BY id', (SOLO, WAITING)).fetchall()
        for event_id, report_id, thread_id, role, approved, rejected, memos, _, _ in rows:
            claimed = db.execute('UPDATE report_notifications SET status=? WHERE id=? AND status=?',
                                 (UNKNOWN, event_id, WAITING)).rowcount
            if claimed:
                state, detail = queue_notice(thread_id, report_id, role, approved, rejected, memos, runner)
                db.execute('UPDATE report_notifications SET status=?,detail=? WHERE id=?', (state, detail, event_id))
