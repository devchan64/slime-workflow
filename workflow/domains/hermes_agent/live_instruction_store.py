"""Durable receipts for instructions addressed to one active Hermes turn.

A delivery with an uncertain outcome must never be replayed automatically.
"""
from datetime import datetime, timezone

from workflow.domains.hermes_agent.session_store import write_record_atomically

_TRANSITIONS = {
    'pending': {'undelivered'},
    'delivering': {'applied', 'undelivered', 'unknown'},
    'accepted': {'applied', 'undelivered', 'unknown'},
    'unknown': {'applied', 'undelivered'}, 'applied': set(), 'undelivered': set(),
}


def transition(store, session_id, request_id, expected, state):
    if expected not in _TRANSITIONS or state not in _TRANSITIONS[expected]:
        raise ValueError('허용되지 않는 지시 상태 전환')
    with store.hold_session_storage_lock():
        record = store.read_session_record_locked(session_id)
        row = next((item for item in record.get('live_instructions', []) if item.get('request_id') == request_id), None)
        if row is None or row.get('state') != expected:
            raise ValueError('지시 상태가 변경되었습니다.')
        row['state'] = state
        row['updated_at'] = datetime.now(timezone.utc).isoformat()
        write_record_atomically(store.resolve_session_record_path(session_id), record)
        return dict(row)
