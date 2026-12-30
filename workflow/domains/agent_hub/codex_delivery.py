"""명시적으로 등록한 보드 요청의 최종 답변만 Codex 대화에 전달한다."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
import os
import re
import shutil
import sqlite3
import subprocess
import time
import threading
import uuid
from pathlib import Path

if __package__:
    from .message_contract import ANTIGRAVITY_AGENT_ID, CODEX_AGENT_ID
else:
    from message_contract import ANTIGRAVITY_AGENT_ID, CODEX_AGENT_ID

REQUEST_KINDS = ('question', 'review_request')
REPLY_KINDS = ('info', 'review_result')
FINAL_STATUSES = ('완료', '실패')
DELIVERY_STATUS_PATTERN = re.compile(
    rf'(?m)^전달 상태: (진행 중|{"|".join(map(re.escape, FINAL_STATUSES))})\s*$'
)
REGISTER_COMMAND = 'register'
ONCE_COMMAND = 'once'
STATUS_COMMAND = 'status'
WATCH_COMMAND = 'watch'


def connect(path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        stat = os.fstat(fd)
        if stat.st_uid != os.getuid() or stat.st_mode & 0o077:
            raise ValueError('전달 상태 DB는 소유자만 접근할 수 있어야 합니다.')
    finally:
        os.close(fd)
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('CREATE TABLE IF NOT EXISTS bindings (request_id INTEGER PRIMARY KEY, thread_id TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS deliveries (message_id INTEGER PRIMARY KEY, request_id INTEGER NOT NULL UNIQUE, thread_id TEXT NOT NULL, status TEXT NOT NULL, detail TEXT NOT NULL DEFAULT \'\')')
    db.execute('CREATE TABLE IF NOT EXISTS app_bindings (request_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, thread_id TEXT NOT NULL, send_status TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS app_deliveries (request_id TEXT PRIMARY KEY, status TEXT NOT NULL, step_index INTEGER NOT NULL, detail TEXT NOT NULL DEFAULT \'\')')
    return db


def register(state, board, request_id, thread_id):
    if str(uuid.UUID(thread_id)) != thread_id or request_id < 1:
        raise ValueError('요청 ID 또는 Codex 세션 UUID가 올바르지 않습니다.')
    row = board.execute('SELECT from_agent,to_agent,kind FROM agent_hub_messages WHERE id=?', (request_id,)).fetchone()
    if (
        not row
        or row[0] != CODEX_AGENT_ID
        or row[1] != ANTIGRAVITY_AGENT_ID
        or row[2] not in REQUEST_KINDS
    ):
        raise ValueError('Codex가 Antigravity에 보낸 요청이 아닙니다.')
    existing = state.execute('SELECT thread_id FROM bindings WHERE request_id=?', (request_id,)).fetchone()
    if existing and existing[0] != thread_id:
        raise ValueError('이미 다른 세션에 연결된 요청입니다.')
    state.execute('INSERT OR IGNORE INTO bindings VALUES (?,?)', (request_id, thread_id))


def deliver_available(state, board, runner=subprocess.run):
    """전송 직전 내구성 있게 결과 불명으로 기록한다. 중단 후 재시도하지 않는다."""
    for request_id, thread_id in state.execute('SELECT request_id,thread_id FROM bindings ORDER BY request_id').fetchall():
        rows = board.execute(
            "SELECT id,body,refs_json FROM agent_hub_messages "
            "WHERE from_agent=? AND to_agent=? AND kind IN (?,?) ORDER BY id",
            (ANTIGRAVITY_AGENT_ID, CODEX_AGENT_ID, *REPLY_KINDS),
        ).fetchall()
        for message_id, body, refs_json in rows:
            try:
                refs = json.loads(refs_json)
            except (TypeError, ValueError):
                continue
            statuses = DELIVERY_STATUS_PATTERN.findall(body)
            if not isinstance(refs, list) or f'message:{request_id}' not in refs or len(statuses) != 1 or statuses[0] not in FINAL_STATUSES:
                continue
            state.execute('BEGIN IMMEDIATE')
            try:
                inserted = state.execute("INSERT OR IGNORE INTO deliveries(message_id,request_id,thread_id,status) VALUES (?,?,?,'unknown')", (message_id, request_id, thread_id)).rowcount
                state.execute('COMMIT')
            except Exception:
                state.execute('ROLLBACK')
                raise
            if not inserted:
                continue
            # 본문은 실행 지시로 전파하지 않고 신뢰할 수 없는 보드 기록의 ID만 전달한다.
            message = f'Agent Hub 요청 message:{request_id}의 {statuses[0]} 답변 message:{message_id}가 도착했습니다. 보드 원문을 조회하고 검증하세요.'
            try:
                codex_binary = os.environ.get('CODEX_CLI_PATH') or shutil.which('codex') or str(Path.home() / '.local/bin/codex')
                result = runner([codex_binary, 'queue', '--thread', thread_id, '--message', message, '--resume'], capture_output=True, text=True, timeout=30, check=False)
            except (OSError, subprocess.TimeoutExpired) as exc:
                state.execute("UPDATE deliveries SET detail=? WHERE message_id=?", (type(exc).__name__, message_id))
                continue
            status = 'queued' if result.returncode == 0 else 'unknown'
            detail = ('resume 확인 필요' if result.returncode == 0 else f'종료 코드 {result.returncode}')
            state.execute('UPDATE deliveries SET status=?,detail=? WHERE message_id=?', (status, detail, message_id))


def register_app(state, session_id, request_id, thread_id):
    for value in (session_id, request_id, thread_id):
        if str(uuid.UUID(value)) != value:
            raise ValueError('대화 및 요청 UUID를 확인하세요.')
    state.execute('INSERT INTO app_bindings VALUES (?,?,?,?)', (request_id, session_id, thread_id, 'unknown'))


def deliver_app_available(state, workspace, runner=subprocess.run, reader=None):
    from .app_chat import ANSWERED_TURN_STATUS, app_turn
    reader = reader or app_turn
    for request_id, session_id, thread_id in state.execute("SELECT request_id,session_id,thread_id FROM app_bindings WHERE send_status='sent'").fetchall():
        if state.execute('SELECT 1 FROM app_deliveries WHERE request_id=?', (request_id,)).fetchone():
            continue
        result = reader(workspace, session_id, request_id)
        response = result.get('response', '')
        if (result.get('status') != ANSWERED_TURN_STATUS or result.get('response_truncated') is not False
                or not isinstance(response, str) or not response.lstrip().startswith('[최종 결과]')):
            continue
        step = result['step_index']
        inserted = state.execute("INSERT OR IGNORE INTO app_deliveries VALUES (?,'unknown',?,'')", (request_id, step)).rowcount
        if not inserted:
            continue
        message = f'Antigravity 앱 요청 {request_id}의 최종 결과가 도착했습니다. 앱 대화 {session_id}에서 해당 요청의 회신을 조회하고 검증하세요.'
        try:
            binary = os.environ.get('CODEX_CLI_PATH') or shutil.which('codex') or str(Path.home() / '.local/bin/codex')
            outcome = runner([binary, 'queue', '--thread', thread_id, '--message', message, '--resume'], capture_output=True, text=True, timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            state.execute('UPDATE app_deliveries SET detail=? WHERE request_id=?', (type(exc).__name__, request_id))
            continue
        state.execute('UPDATE app_deliveries SET status=?,detail=? WHERE request_id=?',
                      ('queued' if outcome.returncode == 0 else 'unknown', 'resume 확인 필요' if outcome.returncode == 0 else f'종료 코드 {outcome.returncode}', request_id))


def start_gateway_delivery(workflow_root, stop_event, log):
    """게이트웨이 수명에 종속된 감시기. 상태 DB에 등록된 요청만 전달한다."""
    from .image_delivery import deliver_images
    from ..hermes_agent.report_delivery import deliver_reviews
    from ..hermes_agent.report_review import DATABASE
    root = Path(workflow_root)
    board_path = root / '.local/hermes-workflows/runs.sqlite3'
    state_path = root / '.local/agent-hub-delivery/state.sqlite'
    def watch():
        while not stop_event.is_set():
            try:
                if board_path.is_file():
                    with closing(connect(state_path)) as state, closing(sqlite3.connect(f'{board_path.resolve().as_uri()}?mode=ro', uri=True)) as board:
                        deliver_available(state, board)
                        deliver_app_available(state, root.parent)
            except (OSError, ValueError, sqlite3.Error) as exc:
                log('agent-hub-delivery-error', f'{type(exc).__name__}: {exc}')
            try:
                deliver_reviews(DATABASE)
            except (OSError, ValueError, sqlite3.Error) as exc:
                log('report-delivery-error', f'{type(exc).__name__}: {exc}')
            try:
                deliver_images(root)
            except (OSError, ValueError, sqlite3.Error) as exc:
                log('image-delivery-error', f'{type(exc).__name__}: {exc}')
            stop_event.wait(5)
    thread = threading.Thread(target=watch, name='agent-hub-codex-delivery', daemon=True)
    thread.start()
    return thread


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--board', type=Path, required=True)
    parser.add_argument('--state', type=Path, required=True)
    sub = parser.add_subparsers(dest='command', required=True)
    bind = sub.add_parser(REGISTER_COMMAND)
    bind.add_argument('--request', type=int, required=True)
    bind.add_argument('--thread', required=True)
    sub.add_parser(ONCE_COMMAND)
    sub.add_parser(WATCH_COMMAND)
    sub.add_parser(STATUS_COMMAND)
    args = parser.parse_args()
    if not args.board.is_file():
        parser.error('기존 보드 DB가 필요합니다.')
    board = sqlite3.connect(f'{args.board.resolve().as_uri()}?mode=ro', uri=True)
    state = connect(args.state)
    if args.command == REGISTER_COMMAND:
        register(state, board, args.request, args.thread)
    elif args.command == STATUS_COMMAND:
        for row in state.execute('SELECT message_id,request_id,thread_id,status,detail FROM deliveries ORDER BY message_id'):
            print(json.dumps(dict(zip(('message_id','request_id','thread_id','status','detail'), row)), ensure_ascii=False))
    elif args.command == ONCE_COMMAND:
        deliver_available(state, board)
    else:
        while True:
            deliver_available(state, board)
            time.sleep(5)


if __name__ == '__main__':
    main()
