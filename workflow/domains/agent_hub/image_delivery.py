"""로컬 MiniMax 이미지 작업의 종료를 접수한 Codex 대화에 한 번 전달한다."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys

from workflow.common.generation_storage import resolve_generation_paths
from workflow.common.gpu_job_contract import (
    MINIMAX_IMAGE_SERVICE, TERMINAL_WORKER_STATES, WORKER_STATUS_FILENAME,
    WORKER_COMPLETED_STATE, WORKER_CANCELLED_STATE, WORKER_FAILED_STATE,
)
from workflow.common.management_gateway import DEFAULT_JOB_ID_PATTERN
from workflow.domains.hermes_agent import report_delivery as delivery
from .codex_delivery import connect

ROOT = Path(__file__).resolve().parents[3]
STATE = Path('.local/agent-hub-delivery/state.sqlite')
LABELS = {WORKER_COMPLETED_STATE: '완료', WORKER_FAILED_STATE: '실패', WORKER_CANCELLED_STATE: '취소'}
REGISTER = 'register'
STATUS = 'status'
MAX_BATCH = 32


def open_state(root):
    db = connect(root / STATE)
    db.execute('''CREATE TABLE IF NOT EXISTS image_notices (
        jobs TEXT PRIMARY KEY, thread_id TEXT NOT NULL, state TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '', checked_at INTEGER)''')
    return db


def validate_jobs(ids):
    if not 1 <= len(ids) <= MAX_BATCH or any(
        not isinstance(job, str) or not re.fullmatch(DEFAULT_JOB_ID_PATTERN, job) for job in ids
    ):
        raise ValueError('MiniMax 작업 ID를 확인하세요.')
    return sorted(set(ids))


def register(root, thread, ids):
    """정렬된 작업 묶음으로 중복 접수를 막고 최초 수신자를 유지한다."""
    delivery.validate_thread(thread)
    ids = validate_jobs(ids)
    jobs, _ = resolve_generation_paths(root, MINIMAX_IMAGE_SERVICE)
    for job in ids:
        if (jobs / job).is_symlink() or not (jobs / job / WORKER_STATUS_FILENAME).is_file():
            raise ValueError(f'로컬 이미지 작업을 찾을 수 없습니다. {job}')
    key = json.dumps(ids)
    with closing(open_state(root)) as db:
        db.execute('INSERT OR IGNORE INTO image_notices(jobs,thread_id,state) VALUES (?,?,?)',
                   (key, thread, delivery.WAITING))
        owner, state = db.execute('SELECT thread_id,state FROM image_notices WHERE jobs=?', (key,)).fetchone()
        if owner != thread:
            raise ValueError('이미 다른 세션에 연결된 묶음입니다.')
        return state


def bind_detached(response):
    """이미 생성이 접수됐으므로 연결 오류가 나도 원래 영수증을 반환한다."""
    thread = os.environ.get(delivery.THREAD_ENV)
    if not thread or not isinstance(response, dict) or not response.get('id'):
        return
    try:
        register(ROOT, thread, [response['id']])
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f'이미지 접수 완료, 채팅 알림 등록 실패. 재생성하지 말고 기존 ID를 연결하세요. {exc}', file=sys.stderr)


def completion_message(directory, ids):
    """작업 원문이나 로그는 지시문에 포함하지 않는다."""
    results = []
    for job in validate_jobs(ids):
        path = directory / job / WORKER_STATUS_FILENAME
        if path.parent.is_symlink() or path.is_symlink():
            return None
        try:
            record = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None
        status = record.get('status') if isinstance(record, dict) else None
        if status not in TERMINAL_WORKER_STATES:
            return None
        results.append(f'{job} {LABELS[status]}')
    return ('MiniMax H3 이미지 생성 작업이 종료됐습니다. ' + ', '.join(results) +
            '. 이 대화의 기존 요청과 작업 ID를 대조하고 완료된 원본을 확인해 검수와 요청된 후속 작업을 진행한 뒤 '
            '결과를 보고하세요. 실패·취소는 구분하고 재생성, 채택, 등록, 발행을 추가로 승인하는 지시가 아닙니다.')


def send(thread, message, runner):
    binary = os.environ.get(delivery.CLI_ENV) or shutil.which(delivery.CLI_NAME) or str(
        Path.home() / '.local/bin' / delivery.CLI_NAME)
    args = [binary, *delivery.QUEUE_ARGS, thread, delivery.MESSAGE_FLAG, message, delivery.RESUME_FLAG]
    try:
        result = runner(args, capture_output=True, text=True, timeout=delivery.CLI_TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return delivery.UNKNOWN, type(exc).__name__
    if result.returncode:
        return delivery.UNKNOWN, f'종료 코드 {result.returncode}'
    return delivery.QUEUED, '세션 재개 별도 확인' if not result.stderr else 'CLI 경고, 세션 재개 확인 필요'


def deliver_images(root, runner=subprocess.run):
    """대기 중인 묶음만 조회한다. 전송 직전 선점 후 중단되면 재전송하지 않는다."""
    with closing(open_state(root)) as db:
        rows = db.execute('SELECT jobs,thread_id FROM image_notices WHERE state=?', (delivery.WAITING,)).fetchall()
        if not rows:
            return
        directory, _ = resolve_generation_paths(root, MINIMAX_IMAGE_SERVICE)
        for key, thread in rows:
            delivery.validate_thread(thread)
            message = completion_message(directory, json.loads(key))
            if not message:
                db.execute('UPDATE image_notices SET checked_at=unixepoch() WHERE jobs=? AND state=? '
                           'AND (checked_at IS NULL OR checked_at<unixepoch()-60)', (key, delivery.WAITING))
                continue
            claim = db.execute('UPDATE image_notices SET state=?,checked_at=unixepoch() WHERE jobs=? AND state=?',
                               (delivery.UNKNOWN, key, delivery.WAITING))
            if claim.rowcount:
                state, detail = send(thread, message, runner)
                db.execute('UPDATE image_notices SET state=?,detail=? WHERE jobs=?', (state, detail, key))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser(REGISTER).add_argument('jobs', nargs='+')
    sub.add_parser(STATUS)
    args = parser.parse_args()
    thread = os.environ.get(delivery.THREAD_ENV)
    delivery.validate_thread(thread)
    if args.command == REGISTER:
        print(register(ROOT, thread, args.jobs))
    else:
        with closing(open_state(ROOT)) as db:
            for row in db.execute('SELECT jobs,state,detail,checked_at FROM image_notices WHERE thread_id=?', (thread,)):
                print(*row)


if __name__ == '__main__':
    main()
