"""독립 Hermes 세션 생성 접수의 중복·응답 유실 경계.

실제 전송과 프로세스 수명은 호출자가 제공한다. 이 모듈은 운영 경로에
자동 연결되지 않으며, 세션 생성 응답을 대화 완료나 영속화로 취급하지 않는다.
"""
from workflow.domains.hermes_agent.session_contract import (
    INDEPENDENT_RESPONSE_INTERRUPTED,
    INDEPENDENT_RESPONSE_STREAMING,
    INDEPENDENT_SUCCESS_VERIFIED,
    SESSION_ANSWER_RECORDED,
    SESSION_BINDING_ATTACHED,
    SESSION_BINDING_PENDING,
)
import hashlib
import json
import re
import sqlite3


def create_independent_session(store, session_id, request_id, rpc_call):
    """접수 기록 뒤 한 번만 RPC를 호출한다. 유실·오류 시 자동 재호출하지 않는다.

    rpc_call은 (method, params)를 받아 JSON-RPC 결과 객체를 반환한다.
    실패 응답도 서버 상태가 확실하지 않으므로 pending을 보존한다.
    """
    binding = store.begin_independent_session_binding(session_id, request_id)
    if binding['duplicate']:
        return {'state': binding['state'], 'duplicate': True,
                **({'stored_session_id': binding['stored_session_id'], 'resume_required': True}
                   if binding['state'] == SESSION_BINDING_ATTACHED else {})}

    # Hermes의 키 공간은 서버 전체에 공유되므로 SLIME 세션과 접수를 함께 묶는다.
    key = 'slime-' + hashlib.sha256((session_id + ':' + request_id).encode()).hexdigest()
    try:
        response = rpc_call('session.create', {'idempotency_key': key, 'source': 'tool'})
    except Exception:
        return {'state': SESSION_BINDING_PENDING, 'duplicate': False, 'reason': 'response_unconfirmed'}
    if (not isinstance(response, dict) or not isinstance(response.get('stored_session_id'), str)
            or not isinstance(response.get('session_id'), str)
            or not re.fullmatch(r'[0-9a-f]{8}', response['session_id'])):
        return {'state': SESSION_BINDING_PENDING, 'duplicate': False, 'reason': 'response_unconfirmed'}
    try:
        store._validate_independent_binding({'version': 1, 'request_id': request_id, 'state': SESSION_BINDING_ATTACHED,
                                             'stored_session_id': response['stored_session_id']})
    except ValueError:
        return {'state': SESSION_BINDING_PENDING, 'duplicate': False, 'reason': 'response_unconfirmed'}
    attached = store.attach_independent_session(session_id, request_id, response['stored_session_id'])
    transport = getattr(rpc_call, '__self__', None)
    register = getattr(transport, 'register_runtime_session', None)
    if callable(register) and not register(session_id, attached['stored_session_id'], response['session_id']):
        return {'state': SESSION_BINDING_ATTACHED, 'duplicate': attached['duplicate'],
                'stored_session_id': attached['stored_session_id'], 'resume_required': True}
    return {'state': SESSION_BINDING_ATTACHED, 'duplicate': attached['duplicate'],
            'stored_session_id': attached['stored_session_id'], 'runtime_session_id': response['session_id']}


def submit_independent_prompt(store, admission, session_id, request_id, runtime_session_id, text, rpc_call):
    """접수·지문을 기록하고 프롬프트를 한 번 전송한다.

    현재 RPC 연결에서 확인한 세션만 허용한다. 이 함수는 종료 판정과
    모델·파일 격리를 수행하지 않는다.
    """
    if not isinstance(runtime_session_id, str) or not re.fullmatch(r'[0-9a-f]{8}', runtime_session_id):
        raise ValueError('Hermes 실행 세션 ID 형식 오류')
    if not isinstance(text, str) or not text.strip() or len(text) > 12000 or len(text.encode()) > 65536:
        raise ValueError('Hermes 대화 입력 형식 오류')
    session = store.read_session_record(session_id)
    binding = session.get('independent_hermes_binding')
    store._validate_independent_binding(binding)
    if binding['state'] != SESSION_BINDING_ATTACHED:
        raise ValueError('독립 Hermes 세션 연결이 확인되지 않았습니다.')
    transport = getattr(rpc_call, '__self__', None)
    owns = getattr(transport, 'owns_runtime_session', None)
    if not callable(owns) or not owns(session_id, binding['stored_session_id'], runtime_session_id):
        raise ValueError('현재 연결에서 이 Hermes 세션의 소유권을 확인할 수 없습니다.')
    epoch_reader = getattr(transport, 'current_epoch', None)
    epoch = epoch_reader() if callable(epoch_reader) else None
    if not isinstance(epoch, str) or not re.fullmatch(r'[0-9a-f]{32}', epoch):
        raise ValueError('현재 서버 이벤트 세대를 확인할 수 없습니다.')
    fingerprint = hashlib.sha256(json.dumps({'runtime_session_id': runtime_session_id, 'text': text},
                                             ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    receipt = admission.admit(session_id, request_id, fingerprint)
    if receipt['duplicate']:
        return receipt
    try:
        store.append_session_request(session_id, request_id, text, execution_owner='independent')
    except (OSError, ValueError):
        from workflow.domains.hermes_agent.independent_admission import AdmissionConflict
        admission.mark_unknown(session_id, request_id)
        raise AdmissionConflict('독립 실행 경로를 대화에 기록할 수 없습니다.') from None
    try:
        result = rpc_call('prompt.submit', {'session_id': runtime_session_id, 'text': text})
    except Exception:
        admission.mark_unknown(session_id, request_id)
        return {'state': 'unknown', 'duplicate': False}
    if (not isinstance(result, dict) or result.get('status') != INDEPENDENT_RESPONSE_STREAMING
            or type(result.get('user_row_id')) is not int or result['user_row_id'] < 1):
        admission.mark_unknown(session_id, request_id)
        return {'state': 'unknown', 'duplicate': False}
    admission.record_submit_receipt(session_id, request_id, runtime_session_id, result['user_row_id'], epoch)
    reconciliation = admission.reconcile_recorded_success(session_id, request_id)
    answer_recorded = False
    history_state = SESSION_BINDING_PENDING
    if reconciliation['result'] == INDEPENDENT_SUCCESS_VERIFIED:
        # 완료 이벤트가 제출 응답보다 먼저 도착해 수신기가 접수를 찾지 못했을 수 있다.
        from workflow.domains.hermes_agent.independent_events import IndependentEventJournal
        from workflow.domains.hermes_agent.independent_history import record_verified_answer
        try:
            history = record_verified_answer(store, admission, IndependentEventJournal(admission.db), session_id, request_id)
            answer_recorded = history['state'] == SESSION_ANSWER_RECORDED
            history_state = SESSION_ANSWER_RECORDED if answer_recorded else 'unconfirmed'
        except (OSError, ValueError, sqlite3.Error):
            # 제출은 이미 확인됐으므로 재전송하지 않고 기록 복구가 필요하다고 보고한다.
            history_state = 'unconfirmed'
    return {'state': 'accepted', 'server_status': result['status'], 'duplicate': False,
            'result_verified': reconciliation['result'] == INDEPENDENT_SUCCESS_VERIFIED,
            'answer_recorded': answer_recorded, 'history_state': history_state}


def interrupt_independent_prompt(store, admission, session_id, request_id, runtime_session_id, rpc_call):
    """확인된 제출을 한 번 중단 요청한다. 응답은 작업 종료의 증거가 아니다."""
    session = store.read_session_record(session_id)
    binding = session.get('independent_hermes_binding')
    store._validate_independent_binding(binding)
    transport = getattr(rpc_call, '__self__', None)
    owns = getattr(transport, 'owns_runtime_session', None)
    epoch_reader = getattr(transport, 'current_epoch', None)
    if (binding['state'] != SESSION_BINDING_ATTACHED or not callable(owns)
            or not owns(session_id, binding['stored_session_id'], runtime_session_id)
            or not callable(epoch_reader)):
        raise ValueError('현재 연결에서 중단 대상 세션의 소유권을 확인할 수 없습니다.')
    epoch = epoch_reader()
    intent = admission.begin_interrupt(session_id, request_id, runtime_session_id, epoch)
    if intent['duplicate']:
        return intent
    try:
        response = rpc_call('session.interrupt', {'session_id': runtime_session_id})
        confirmed = isinstance(response, dict) and response.get('status') == INDEPENDENT_RESPONSE_INTERRUPTED
    except Exception:
        confirmed = False
    return admission.finish_interrupt(session_id, request_id, confirmed)


def reconnect_live_independent_session(store, admission, journal, receiver, rpc, session_id, request_id):
    """같은 서버 세대의 제출 확인된 살아 있는 세션을 재연결하고 재생한다.

    호출자는 인증된 서버 프로세스·RPC 소켓의 신원을 별도로 확인해야 한다.
    재생된 검증 완료 답변은 기존 세션에 반영한다. 미응답 요청 복구나
    실행 종료 판정은 수행하지 않는다.
    """
    from workflow.domains.hermes_agent.independent_events import IndependentEventReceiver, replay_buffered_owned_session
    from workflow.domains.hermes_agent.independent_rpc import IndependentRPC
    admission._request(session_id, request_id)
    if (not isinstance(rpc, IndependentRPC) or not isinstance(receiver, IndependentEventReceiver)
            or rpc._on_event is not receiver or journal.db is not admission.db):
        raise ValueError('Hermes 재연결 저장소 또는 수신기가 다릅니다.')
    session = store.read_session_record(session_id)
    binding = session.get('independent_hermes_binding')
    store._validate_independent_binding(binding)
    if binding['state'] != SESSION_BINDING_ATTACHED:
        raise ValueError('저장된 Hermes 세션 연결이 없습니다.')
    row = admission.db.execute('''SELECT state, runtime_session_id, user_row_id, server_epoch
        FROM independent_admission WHERE session_id=? AND request_id=?''', (session_id, request_id)).fetchone()
    epoch = rpc.current_epoch()
    if (row is None or row[0] not in ('active', 'unknown')
            or not isinstance(row[1], str) or not re.fullmatch(r'[0-9a-f]{8}', row[1])
            or type(row[2]) is not int or row[2] < 1
            or not isinstance(epoch, str) or not re.fullmatch(r'[0-9a-f]{32}', epoch) or row[3] != epoch):
        raise ValueError('같은 서버 세대의 제출 확인을 찾을 수 없습니다.')
    runtime, stored = row[1], binding['stored_session_id']
    other = admission.db.execute('''SELECT 1 FROM independent_admission
        WHERE runtime_session_id=? AND server_epoch=? AND session_id!=? LIMIT 1''',
        (runtime, epoch, session_id)).fetchone()
    if other is not None:
        raise ValueError('Hermes 실행 세션의 소유 기록이 충돌합니다.')
    receiver.hold_session(runtime)
    try:
        expected = {'session_id': runtime, 'stored_session_id': stored, 'epoch': epoch}
        if rpc.call('slime.session.attach', expected) != expected:
            raise ValueError('Hermes 세션 연결 응답이 다릅니다.')
        if rpc.current_epoch() != epoch or not rpc.begin_session_recovery(session_id, stored, runtime):
            raise ValueError('Hermes 세션 소유권을 확인할 수 없습니다.')

        class RecoveryRPC:
            _on_event = receiver
            def current_epoch(self):
                return rpc.current_epoch()
            def owns_runtime_session(self, *args):
                return rpc.owns_recovering_session(*args)
            def call(self, *args):
                return rpc.call(*args)
            def close(self):
                rpc.close()

        replay = replay_buffered_owned_session(journal, RecoveryRPC(), receiver, session_id, stored, runtime)
        from workflow.domains.hermes_agent.independent_history import record_verified_answer
        history = record_verified_answer(store, admission, journal, session_id, request_id)
        if rpc.current_epoch() != epoch or not rpc.finish_session_recovery(session_id, stored, runtime):
            raise ValueError('Hermes 재연결이 완료되기 전에 소유권을 잃었습니다.')
        return {'state': 'reconnected', 'runtime_session_id': runtime, 'last_seq': replay['last_seq'],
                'answer_recorded': history['state'] == SESSION_ANSWER_RECORDED,
                'history_delivered': False, 'restart_safe': False}
    except Exception:
        rpc.close()
        raise
