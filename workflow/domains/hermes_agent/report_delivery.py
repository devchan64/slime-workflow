"""리포트 승인과 같은 DB 트랜잭션에 알림을 저장하고 게이트웨이에서 전달한다."""
from contextlib import closing
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
from uuid import UUID

THREAD_FIELD = 'notify_thread_id'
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


def register(db, report_id, thread_id):
    if not isinstance(thread_id, str) or str(UUID(thread_id)) != thread_id:
        raise ValueError('알림 대상 Codex 세션 UUID를 확인하세요.')
    db.execute('INSERT OR IGNORE INTO report_targets VALUES (?,?)', (report_id, thread_id))
    if target_for(db, report_id) != thread_id:
        raise ValueError('이미 다른 세션에 연결된 리포트입니다.')


def target_for(db, report_id):
    row = db.execute('SELECT thread_id FROM report_targets WHERE report_id=?', (report_id,)).fetchone()
    return row[0] if row else None


def status(db, report_id):
    events = db.execute('SELECT id,approved_count,status,detail FROM report_notifications WHERE report_id=? ORDER BY id', (report_id,))
    return {'report_id': report_id, THREAD_FIELD: target_for(db, report_id),
            'notifications': [dict(id=i, approved_count=count, status=state, detail=detail)
                              for i, count, state, detail in events]}


def record_approval(db, report_id, count):
    """답변 묶음당 한 번만 기록한다. 사용자 답변의 중복 검사는 transition에서 맡는다."""
    if count and target_for(db, report_id):
        db.execute('INSERT INTO report_notifications(report_id,approved_count,status) VALUES (?,?,?)',
                   (report_id, count, WAITING))


def queue_notice(thread_id, report_id, count, runner):
    message = (f'검수 리포트 {report_id}에서 {count}건이 새로 승인됐습니다. '
               'get_review_report로 최신 승인 항목과 메모를 확인하고 기존 작업 범위에서만 진행하세요. '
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
        rows = db.execute('''SELECT id,report_id,thread_id,approved_count FROM report_notifications
                             JOIN report_targets USING(report_id) WHERE status=? ORDER BY id''', (WAITING,)).fetchall()
        for event_id, report_id, thread_id, count in rows:
            claimed = db.execute('UPDATE report_notifications SET status=? WHERE id=? AND status=?',
                                 (UNKNOWN, event_id, WAITING)).rowcount
            if claimed:
                state, detail = queue_notice(thread_id, report_id, count, runner)
                db.execute('UPDATE report_notifications SET status=?,detail=? WHERE id=?', (state, detail, event_id))
