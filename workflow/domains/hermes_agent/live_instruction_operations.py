"""Resolve receipts and recovery status for previously submitted instructions."""
from workflow.domains.hermes_agent.live_instruction_runtime import (
    LIVE_INSTRUCTION_ACCEPTED,
    LIVE_INSTRUCTION_APPLIED,
    LIVE_INSTRUCTION_DELIVERING,
    LIVE_INSTRUCTION_PENDING,
    LIVE_INSTRUCTION_UNDELIVERED,
    LIVE_INSTRUCTION_UNKNOWN,
)
import hashlib
import json

from .live_instruction_store import transition
from workflow.common.gpu_job_contract import TERMINAL_WORKER_STATES, WORKER_STATUS_FILENAME

CLOSED_JOB_STATUSES = (*TERMINAL_WORKER_STATES, 'canceled')


def recovery_id(request_id):
    return 'recovery_' + hashlib.sha256(request_id.encode()).hexdigest()


def annotate_recoveries(rows, session):
    """Expose an existing recovery without treating it as a new delivery."""
    queue = {item.get('request_id'): item for item in session.get('chat_queue', []) if isinstance(item, dict)}
    messages = {item.get('request_id'): item for item in session.get('messages', []) if isinstance(item, dict)}
    for row in rows:
        if row.get('state') != LIVE_INSTRUCTION_UNDELIVERED or not isinstance(row.get('request_id'), str):
            continue
        identifier = recovery_id(row['request_id'])
        recovered = queue.get(identifier)
        message = messages.get(identifier)
        if recovered or message:
            row['recovery'] = {'state': recovered.get('state', 'dispatched') if recovered else 'dispatched',
                               'job_id': (recovered or {}).get('job_id') or (message or {}).get('job_id')}
    return rows


def settle(manager, store, session_id, rows):
    """Settle from explicit receipts; unknown outcomes are never replayed."""
    for row in rows:
        state = row.get('state')
        if state not in (LIVE_INSTRUCTION_ACCEPTED, LIVE_INSTRUCTION_DELIVERING, LIVE_INSTRUCTION_PENDING, LIVE_INSTRUCTION_UNKNOWN):
            continue
        try:
            job = manager.resolve_hermes_job_path(row['job_id'])
            path = job / 'live-control' / 'settled.json'
            receipt = None
            if not path.parent.is_symlink() and not path.is_symlink() and path.is_file() and path.stat().st_size <= 100000:
                receipts = json.loads(path.read_text())
                if isinstance(receipts, list):
                    receipt = next((item for item in receipts if isinstance(item, dict) and item.get('request_id') == row['request_id']), None)
            if (
                state in (LIVE_INSTRUCTION_ACCEPTED, LIVE_INSTRUCTION_DELIVERING, LIVE_INSTRUCTION_UNKNOWN)
                and receipt
                and receipt.get('state') in (LIVE_INSTRUCTION_APPLIED, LIVE_INSTRUCTION_UNDELIVERED)
            ):
                row.update(transition(store, session_id, row['request_id'], state, receipt['state']))
                continue
            status_path = job / WORKER_STATUS_FILENAME
            if status_path.is_symlink() or not status_path.is_file():
                continue
            status = json.loads(status_path.read_text())
            if state != LIVE_INSTRUCTION_UNKNOWN and isinstance(status, dict) and status.get('status') in CLOSED_JOB_STATUSES:
                outcome = LIVE_INSTRUCTION_UNDELIVERED if state == LIVE_INSTRUCTION_PENDING else LIVE_INSTRUCTION_UNKNOWN
                row.update(transition(store, session_id, row['request_id'], state, outcome))
        except (ValueError, OSError, TypeError, KeyError):
            continue
    return rows
