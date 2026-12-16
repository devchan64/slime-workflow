"""Resolve receipts and recovery status for previously submitted instructions."""
import hashlib
import json

from .live_instruction_store import transition


def recovery_id(request_id):
    return 'recovery_' + hashlib.sha256(request_id.encode()).hexdigest()


def annotate_recoveries(rows, session):
    """Expose an existing recovery without treating it as a new delivery."""
    queue = {item.get('request_id'): item for item in session.get('chat_queue', []) if isinstance(item, dict)}
    messages = {item.get('request_id'): item for item in session.get('messages', []) if isinstance(item, dict)}
    for row in rows:
        if row.get('state') != 'undelivered' or not isinstance(row.get('request_id'), str):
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
        if state not in ('accepted', 'delivering', 'pending', 'unknown'):
            continue
        try:
            job = manager.resolve_hermes_job_path(row['job_id'])
            path = job / 'live-control' / 'settled.json'
            receipt = None
            if not path.parent.is_symlink() and not path.is_symlink() and path.is_file() and path.stat().st_size <= 100000:
                receipts = json.loads(path.read_text())
                if isinstance(receipts, list):
                    receipt = next((item for item in receipts if isinstance(item, dict) and item.get('request_id') == row['request_id']), None)
            if state in ('accepted', 'delivering', 'unknown') and receipt and receipt.get('state') in ('applied', 'undelivered'):
                row.update(transition(store, session_id, row['request_id'], state, receipt['state']))
                continue
            status_path = job / 'status.json'
            if status_path.is_symlink() or not status_path.is_file():
                continue
            status = json.loads(status_path.read_text())
            if state != 'unknown' and isinstance(status, dict) and status.get('status') in ('completed', 'failed', 'cancelled', 'canceled'):
                outcome = 'undelivered' if state == 'pending' else 'unknown'
                row.update(transition(store, session_id, row['request_id'], state, outcome))
        except (ValueError, OSError, TypeError, KeyError):
            continue
    return rows
