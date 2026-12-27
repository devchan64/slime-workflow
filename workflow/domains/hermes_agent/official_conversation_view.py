"""기존 대화 조회에 공개할 공식 접수의 제한된 상태를 만든다."""
from workflow.domains.hermes_agent.session_contract import (
    ASSISTANT_MESSAGE_ROLE,
    BINDING_DISPATCH_SENDING,
    OFFICIAL_EXECUTION_OWNER,
    OFFICIAL_RECEIPT_TERMINAL,
    OFFICIAL_TURN_PREPARED,
    OFFICIAL_TURN_RECEIVED,
    SESSION_BINDING_ATTACHED,
    USER_MESSAGE_ROLE,
)
from workflow.domains.hermes_agent.session_store import HermesSessionStore
from workflow.domains.hermes_agent.official_session_protocol import submit_params


def official_binding_view(session):
    binding = session.get('official_hermes_binding')
    if binding is None:
        return None
    try:
        HermesSessionStore._validate_official_binding(session['id'], binding)
    except (KeyError, TypeError, ValueError):
        return {'state':'unavailable'}
    return {'state': binding['state']}


def official_turn_view(session, row):
    if row.get('execution_owner') != OFFICIAL_EXECUTION_OWNER:
        return None
    result = {'state':'unavailable'}
    binding = session.get('official_hermes_binding')
    try:
        HermesSessionStore._validate_official_binding(session['id'], binding)
        if binding['state'] != SESSION_BINDING_ATTACHED or row.get('role') != USER_MESSAGE_ROLE or row.get('job_id') is not None:
            return result
        turn = row.get('official_turn')
        if not isinstance(turn, dict):
            return result
        expected = submit_params(session['id'], row.get('request_id'), binding['stored_session_id'], row.get('text'))
        if turn.get('submission_id') != expected['submission_id']:
            return result
        state = turn.get('state')
        if (
            state in (OFFICIAL_TURN_PREPARED, BINDING_DISPATCH_SENDING)
            and set(turn) == {'state', 'submission_id'}
            and isinstance(turn['submission_id'], str)
        ):
            return {'state':state}
        keys = {'state', 'submission_id', 'admission_id', 'receipt_status', 'outcome', 'sequence', 'authority_epoch', 'execution_generation'}
        if (state != OFFICIAL_TURN_RECEIVED or set(turn) != keys or not isinstance(turn['submission_id'], str)
                or not isinstance(turn['admission_id'], str) or not turn['admission_id']
                or turn['receipt_status'] not in ('queued', 'started', 'unknown', OFFICIAL_RECEIPT_TERMINAL)
                or type(turn['sequence']) is not int or turn['sequence'] < 1
                or type(turn['authority_epoch']) is not int or turn['authority_epoch'] < 0
                or (turn['execution_generation'] is not None and (type(turn['execution_generation']) is not int or turn['execution_generation'] < 0))
                or (turn['outcome'] is not None and not isinstance(turn['outcome'], str))):
            return result
        identity = {'admission_id':turn['admission_id'], 'sequence':turn['sequence'],
                    'session_id':binding['stored_session_id'], 'authority_epoch':turn['authority_epoch']}
        notices = [item for item in session['messages'] if isinstance(item, dict)
                   and item.get('official_hermes_result') == identity]
        if len(notices) > 1:
            return result
        if notices:
            if (
                notices[0].get('result_notice') is not True
                or notices[0].get('role') != ASSISTANT_MESSAGE_ROLE
                or not isinstance(notices[0].get('text'), str)
            ):
                return result
            return {'state':'answer_recorded'}
        return {'state':OFFICIAL_TURN_RECEIVED, 'receipt_status':turn['receipt_status']}
    except (KeyError, TypeError, ValueError):
        return result
