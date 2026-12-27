"""독립 Hermes의 검증된 답변을 기존 SLIME 세션에 반영한다."""
from workflow.domains.hermes_agent.session_contract import (
    INDEPENDENT_SUCCESS_VERIFIED,
    SESSION_BINDING_ATTACHED,
)
import json


def record_verified_answer(store, admission, journal, session_id, request_id):
    """제출 행과 일치하는 성공 이벤트의 본문을 기록한다.

    이벤트의 성공은 실행기·GPU·하위 작업의 종료 증거가 아니다. 저장 전후
    장애로 재호출되더라도 같은 답변은 한 번만 대화에 추가한다.
    """
    admission._request(session_id, request_id)
    if admission.db is not journal.db:
        raise ValueError('Hermes 이벤트와 접수 저장소가 다릅니다.')
    result = admission.reconcile_recorded_success(session_id, request_id)
    if result['result'] != INDEPENDENT_SUCCESS_VERIFIED:
        return {'state': 'unconfirmed', 'reason': 'success_event_missing', 'execution_finished': False}
    row = admission.db.execute('''SELECT runtime_session_id, server_epoch, result_epoch, result_seq, fingerprint
        FROM independent_admission WHERE session_id=? AND request_id=?''', (session_id, request_id)).fetchone()
    if row is None or row[1] != row[2] or row[3] is None:
        raise ValueError('독립 Hermes 답변 연결을 확인할 수 없습니다.')
    event_row = admission.db.execute('SELECT payload FROM hermes_event_record WHERE session_id=? AND epoch=? AND seq=?',
                                     (row[0], row[2], row[3])).fetchone()
    if event_row is None:
        raise ValueError('독립 Hermes 답변 이벤트를 찾을 수 없습니다.')
    try:
        event = json.loads(event_row[0])
        text = event['payload']['text']
    except (ValueError, TypeError, KeyError):
        raise ValueError('독립 Hermes 답변 이벤트가 손상되었습니다.') from None
    session = store.read_session_record(session_id)
    binding = session.get('independent_hermes_binding')
    store._validate_independent_binding(binding)
    if binding['state'] != SESSION_BINDING_ATTACHED:
        raise ValueError('독립 Hermes 대화 연결을 확인할 수 없습니다.')
    return store.record_independent_answer(session_id, request_id, binding['stored_session_id'], row[0],
                                           row[2], row[3], row[4], text)
