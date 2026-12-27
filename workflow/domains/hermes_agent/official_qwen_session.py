"""공식 Qwen 빈 세션 연결 조합. 운영 게이트웨이에는 아직 등록하지 않는다.

호출자는 공식 클라이언트 연결·프로필·주체를 인증하고 객체의 수명을 관리한다.
기존 대화 문맥 이전과 서버 재시작 후의 자격 증명 복구는 지원하지 않는다.
"""
from workflow.domains.hermes_agent.gpu_handoff_contract import RESIDENT_MODEL_READY
from workflow.domains.hermes_agent.session_contract import (
    BINDING_DISPATCH_SENDING,
    OFFICIAL_EXECUTION_OWNER,
    OFFICIAL_RECEIPT_TERMINAL,
    OFFICIAL_TURN_COMPLETED,
    OFFICIAL_TURN_RECEIVED,
    OFFICIAL_TURN_SENDING,
    SESSION_BINDING_ATTACHED,
    USER_MESSAGE_ROLE,
)
import hashlib

from workflow.domains.hermes_agent.official_context_snapshot import prepare_context_snapshot
from workflow.domains.hermes_agent.official_qwen_listener import OfficialQwenListener
from workflow.domains.hermes_agent.official_session_protocol import create_qwen_params, local_session_id, submit_params, parse_receipt
from workflow.domains.hermes_agent.resident_queue import inspect_resident
from workflow.domains.hermes_agent.official_gateway_connection import VerifiedOfficialGateway


class OfficialQwenSessionCoordinator:
    """서버 수신 여부가 불명확한 경우에도 리스너를 유지하며 자동 재접수하지 않는다."""
    def __init__(self):
        self._listeners = {}
        self._gateways = {}
        self._residents = {}

    async def create(self, store, session_id, request_id, *, gateway, resident_id, read_job, root=None):
        """검증된 공식 연결만 사용한다. 이 함수는 토큰을 반환하지 않는다."""
        if not isinstance(gateway, VerifiedOfficialGateway) or not callable(read_job):
            raise ValueError('검증된 공식 연결과 작업 조회가 필요합니다.')
        await gateway.verify_current()
        profile_id, principal_id = gateway.profile_id, gateway.principal_id
        # 원문 주입이 미구현이므로 기존 대화를 빈 공식 세션으로 연결하지 않는다.
        initial = prepare_context_snapshot(store.read_session_record(session_id), read_job)
        if initial['messages']:
            raise ValueError('기존 대화 문맥의 공식 이관이 아직 지원되지 않습니다.')
        if inspect_resident(resident_id, session_id, **({'root': root} if root is not None else {})).get('state') != RESIDENT_MODEL_READY:
            raise ValueError('이 세션의 Qwen GPU 예약 준비가 확인되지 않았습니다.')
        binding = store.begin_official_session_binding(session_id, request_id, profile_id, principal_id, read_job=read_job)
        if binding['duplicate']:
            state = ('reconnect_required' if binding['state'] == SESSION_BINDING_ATTACHED else
                     'unconfirmed' if binding['dispatch_state'] == BINDING_DISPATCH_SENDING else 'prepared')
            return {'state': state, 'duplicate': True,
                    'listener_owned': (session_id, request_id) in self._listeners}
        listener = OfficialQwenListener(session_id, resident_id, root=root)
        self._listeners[(session_id, request_id)] = listener
        try:
            # 의도 저장 직후 추가된 결과 알림을 포함해 다시 확인한다.
            if prepare_context_snapshot(store.read_session_record(session_id), read_job)['messages']:
                raise ValueError('기존 대화 문맥이 변경되었습니다.')
            params = create_qwen_params(session_id, request_id, listener.credentials())
            marked = store.mark_official_session_sending(session_id, request_id, read_job=read_job)
        except BaseException:
            # 전송 상태 기록의 동기화가 실패했을 수 있다. 기록 확인 없이 자동 취소하지 않는다.
            if listener.close(timeout=0):
                self._listeners.pop((session_id, request_id), None)
            raise
        if marked['duplicate']:
            return {'state': 'unconfirmed', 'duplicate': True}
        try:
            response = await gateway.rpc('session.create', **params)
            await gateway.verify_current()
        except Exception:
            return {'state': 'unconfirmed', 'duplicate': False}
        expected = local_session_id(profile_id, principal_id, session_id, request_id)
        if (not isinstance(response, dict) or response.get('session_id') != expected
                or response.get('stored_session_id') != expected or response.get('running') is not False
                or response.get('messages') != [] or response.get('pending') != []
                or response.get('prompts') != [] or response.get('open_requests') != []
                or not isinstance(response.get('subscription_id'), str) or not response['subscription_id']):
            return {'state': 'unconfirmed', 'duplicate': False}
        try:
            store.attach_official_session(session_id, request_id, expected, read_job=read_job)
        except (OSError, ValueError):
            return {'state': 'unconfirmed', 'duplicate': False}
        self._gateways[(session_id, request_id)] = gateway
        self._residents[(session_id, request_id)] = resident_id
        return {'state': SESSION_BINDING_ATTACHED, 'duplicate': False, 'stored_session_id': expected}

    async def submit(self, store, session_id, binding_request_id, request_id, text, *, gateway, root=None):
        """현재 소유한 연결에서 한 차례만 접수한다. 완료·결과 전달은 별도다."""
        key = (session_id, binding_request_id)
        listener = self._listeners.get(key)
        if (not isinstance(gateway, VerifiedOfficialGateway) or self._gateways.get(key) is not gateway
                or listener is None or not listener.is_accepting()):
            raise ValueError('현재 공식 Hermes 세션 연결을 확인할 수 없습니다.')
        await gateway.verify_current()
        resident_id = self._residents[key]
        if inspect_resident(resident_id, session_id, **({'root': root} if root is not None else {})).get('state') != RESIDENT_MODEL_READY:
            raise ValueError('이 세션의 Qwen GPU 예약 준비가 확인되지 않았습니다.')
        session = store.read_session_record(session_id)
        binding = session.get('official_hermes_binding')
        store._validate_official_binding(session_id, binding)
        if binding['state'] != SESSION_BINDING_ATTACHED or binding['request_id'] != binding_request_id:
            raise ValueError('공식 Hermes 세션 연결이 다릅니다.')
        params = submit_params(session_id, request_id, binding['stored_session_id'], text)
        claim = store.begin_official_turn(session_id, request_id, text, profile_id=gateway.profile_id,
                                          principal_id=gateway.principal_id)
        if claim['duplicate']:
            return {'state': claim['state'], 'duplicate': True}
        if store.mark_official_turn_sending(session_id, request_id)['duplicate']:
            return {'state':'unconfirmed', 'duplicate':True}
        try:
            response = await gateway.rpc('prompt.submit', **params)
            await gateway.verify_current()
            receipt = parse_receipt(response, expected_profile=gateway.profile_id,
                                    expected_session=binding['stored_session_id'])
            if receipt.authority_epoch != gateway.authority_epoch:
                raise ValueError('공식 접수 세대가 다릅니다.')
            stored = store.record_official_turn_receipt(session_id, request_id, receipt)
        except Exception:
            return {'state':'unconfirmed', 'duplicate':False}
        return {'state':stored['state'], 'receipt_status':stored['receipt_status'], 'duplicate':False}

    async def observe_result(self, store, session_id, binding_request_id, request_id, *, gateway):
        """기록된 접수의 완료 답변만 조회·저장한다. 사용자 GPU 정리를 판정하지 않는다."""
        key = (session_id, binding_request_id)
        if not isinstance(gateway, VerifiedOfficialGateway) or self._gateways.get(key) is not gateway:
            raise ValueError('현재 공식 Hermes 세션 연결을 확인할 수 없습니다.')
        await gateway.verify_current()
        session = store.read_session_record(session_id)
        binding = session.get('official_hermes_binding')
        store._validate_official_binding(session_id, binding)
        if (binding['state'] != SESSION_BINDING_ATTACHED or binding['request_id'] != binding_request_id
                or binding['profile_id'] != gateway.profile_id or binding['principal_id'] != gateway.principal_id):
            raise ValueError('공식 Hermes 세션 소유자를 확인할 수 없습니다.')
        rows = [row for row in session['messages'] if isinstance(row, dict) and row.get('request_id') == request_id]
        if len(rows) != 1 or rows[0].get('execution_owner') != OFFICIAL_EXECUTION_OWNER:
            raise ValueError('공식 대화 접수를 확인할 수 없습니다.')
        turn = rows[0].get('official_turn')
        if not isinstance(turn, dict) or turn.get('state') != OFFICIAL_TURN_RECEIVED or not isinstance(turn.get('admission_id'), str):
            return {'state':'unconfirmed', 'restart_safe':False}
        try:
            response = await gateway.rpc('prompt.receipt', session_id=binding['stored_session_id'],
                                         admission_id=turn['admission_id'], include_result=True)
            await gateway.verify_current()
            receipt = parse_receipt(response, expected_profile=gateway.profile_id,
                                    expected_session=binding['stored_session_id'])
            if (receipt.admission_id != turn['admission_id'] or receipt.sequence != turn.get('sequence')
                    or receipt.authority_epoch != gateway.authority_epoch):
                raise ValueError('공식 접수 식별자가 다릅니다.')
            if receipt.status != OFFICIAL_RECEIPT_TERMINAL or receipt.outcome != OFFICIAL_TURN_COMPLETED:
                return {'state':receipt.status, 'outcome':receipt.outcome, 'restart_safe':False}
            result = response.get('result')
            if (not isinstance(result, dict) or result.get('failed') or result.get('error')
                    or result.get('interrupted') or result.get('completed') is False):
                return {'state':'unconfirmed', 'restart_safe':False}
            return store.record_official_answer(session_id, request_id, receipt, result.get('final_response'))
        except Exception:
            return {'state':'unconfirmed', 'restart_safe':False}

    async def recover_submission(self, store, session_id, binding_request_id, request_id, *, gateway, root=None):
        """동일 연결과 리스너를 소유한 상태에서 유실된 접수 응답을 복구한다.

        공식 서버의 동일 ID·동일 본문 접수 계약을 이용한다. 서버가 이전에 받지
        못했다면 이 호출이 최초 접수하므로, 기록된 사용자의 요청에 한해 사용한다.
        프로세스 재시작 후의 복구 또는 GPU 정리 판정은 지원하지 않는다.
        """
        key = (session_id, binding_request_id)
        listener = self._listeners.get(key)
        if (not isinstance(gateway, VerifiedOfficialGateway) or self._gateways.get(key) is not gateway
                or listener is None or not listener.is_accepting()):
            raise ValueError('현재 공식 Hermes 세션 연결을 확인할 수 없습니다.')
        await gateway.verify_current()
        resident_id = self._residents[key]
        if inspect_resident(resident_id, session_id, **({'root': root} if root is not None else {})).get('state') != RESIDENT_MODEL_READY:
            raise ValueError('이 세션의 Qwen GPU 예약 준비가 확인되지 않았습니다.')
        session = store.read_session_record(session_id)
        binding = session.get('official_hermes_binding')
        store._validate_official_binding(session_id, binding)
        if (binding['state'] != SESSION_BINDING_ATTACHED or binding['request_id'] != binding_request_id
                or binding['profile_id'] != gateway.profile_id or binding['principal_id'] != gateway.principal_id):
            raise ValueError('공식 Hermes 세션 소유자를 확인할 수 없습니다.')
        rows = [row for row in session['messages'] if isinstance(row, dict) and row.get('request_id') == request_id]
        if len(rows) != 1 or rows[0].get('execution_owner') != OFFICIAL_EXECUTION_OWNER:
            raise ValueError('공식 대화 접수를 확인할 수 없습니다.')
        row = rows[0]
        text = row.get('text')
        if (row.get('role') != USER_MESSAGE_ROLE or not isinstance(text, str) or row.get('execution_prompt') != text
                or row.get('official_prompt_sha256') != hashlib.sha256(text.encode('utf-8')).hexdigest()):
            raise ValueError('저장된 공식 대화 본문이 변경되었습니다.')
        params = submit_params(session_id, request_id, binding['stored_session_id'], row.get('text'))
        turn = row.get('official_turn')
        if (not isinstance(turn, dict) or set(turn) != {'state', 'submission_id'}
                or turn['state'] != OFFICIAL_TURN_SENDING or turn['submission_id'] != params['submission_id']):
            raise ValueError('복구할 미확인 전송 기록이 없습니다.')
        try:
            response = await gateway.rpc('prompt.submit', **params)
            await gateway.verify_current()
            receipt = parse_receipt(response, expected_profile=gateway.profile_id,
                                    expected_session=binding['stored_session_id'])
            if receipt.authority_epoch != gateway.authority_epoch:
                raise ValueError('공식 접수 세대가 다릅니다.')
            stored = store.record_official_turn_receipt(session_id, request_id, receipt)
        except Exception:
            return {'state':'unconfirmed'}
        return {'state':stored['state'], 'receipt_status':stored['receipt_status']}

    def listener_status(self, session_id, request_id):
        """비밀값 없이 이 객체가 리스너를 보유하는지만 확인한다."""
        return {'owned': (session_id, request_id) in self._listeners}
