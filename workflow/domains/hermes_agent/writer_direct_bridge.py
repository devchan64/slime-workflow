"""Bounded writer edit submission from the current Hermes user request."""
from .documents.job_contract import APPLICATION_APPLIED_STATUS
from .command_ids import (
    RELATION_APPROVE_COMMAND,
    RELATION_REJECT_COMMAND,
    RELATION_RETRY_COMMAND,
    STORY_APPLY_COMMAND,
    STORY_BODY_PROPOSAL_COMMAND,
    STORY_MEMBERSHIP_PROPOSAL_COMMAND,
)
import hashlib
import json
import re


COMMANDS_WITHOUT_GPU_HANDOFF = (
    STORY_MEMBERSHIP_PROPOSAL_COMMAND,
    STORY_BODY_PROPOSAL_COMMAND,
    STORY_APPLY_COMMAND,
    RELATION_APPROVE_COMMAND,
    RELATION_REJECT_COMMAND,
)
RELATION_ACTIONS = {'관계 승인': RELATION_APPROVE_COMMAND, '관계 기각': RELATION_REJECT_COMMAND,
                    '관계 재추출': RELATION_RETRY_COMMAND}
DOCUMENT_ACTION_HEADERS = ('장면 본문 제안', '장면 소속 제안', '장면 제안 적용', *RELATION_ACTIONS)


def writer_direct_request_id(job_id):
    if not isinstance(job_id, str) or not job_id:
        raise ValueError('작업 식별자 오류')
    return 'writer_direct_' + hashlib.sha256(job_id.encode()).hexdigest()[:40]


def submit_requested_edit(user_prompt, job_id, dispatch):
    if not isinstance(user_prompt, str) or not 0 < len(user_prompt) <= 6000:
        raise ValueError('사용자 지시 오류')
    action_header_text, _, action_payload_text = user_prompt.partition('\n')
    if action_header_text in DOCUMENT_ACTION_HEADERS:
        from generators.writer_agent.documents import parse_unique_json
        action_payload_record = parse_unique_json(action_payload_text)
        if not isinstance(action_payload_record, dict):
            raise ValueError('장면 요청 JSON 객체가 필요합니다.')
        if action_header_text in RELATION_ACTIONS:
            identifier = action_payload_record.get('id')
            if set(action_payload_record) != {'id'} or not isinstance(identifier, str) or not re.fullmatch('[0-9a-f]{64}', identifier):
                raise ValueError('조회한 관계 ID가 필요합니다.')
            return dispatch(RELATION_ACTIONS[action_header_text], {'id': identifier})
        if action_header_text == '장면 소속 제안':
            if set(action_payload_record) != {'scene_id','revision','source_hash','event_id'}:
                raise ValueError('장면 소속 제안 필드 오류')
            proposal_result_record = dispatch(STORY_MEMBERSHIP_PROPOSAL_COMMAND, action_payload_record)
            return {key: proposal_result_record[key] for key in ('scene_id', 'id', 'proposal_hash')}
        if action_header_text == '장면 본문 제안':
            if set(action_payload_record) != {'scene_id','revision','source_hash','before','after'}:
                raise ValueError('장면 본문 제안 필드 오류')
            proposal_result_record = dispatch(STORY_BODY_PROPOSAL_COMMAND, action_payload_record)
            return {key: proposal_result_record[key] for key in ('scene_id', 'id', 'proposal_hash')}
        if set(action_payload_record) != {'id','proposal_hash'}:
            raise ValueError('장면 적용 필드 오류')
        identifier = action_payload_record['id']
        if not isinstance(identifier, str) or not re.fullmatch(r'[0-9]{8}-[0-9]{6}-[0-9a-f]{8}', identifier):
            raise ValueError('장면 제안 ID 오류')
        receipt = dispatch(STORY_APPLY_COMMAND, action_payload_record)
        if receipt.get('status') != APPLICATION_APPLIED_STATUS:
            raise ValueError('장면 적용 완료를 확인할 수 없습니다.')
        return {'id': identifier, 'status': APPLICATION_APPLIED_STATUS}
    # Authorization is a structured user-authored first line, never a phrase
    # inferred from an arbitrary quoted sentence or model-generated tool input.
    match = re.fullmatch(r'(?:헤르메스 문서 수정|작가 AI 직접 접수): ([A-Za-z0-9_-]+(?:/[A-Za-z0-9_.-]+)+\.md)\n수정 지시: ([^\n]+)', user_prompt.strip())
    if not match:
        raise ValueError('직접 접수에는 대상 경로와 수정 지시를 정해진 형식으로 명시해야 합니다.')
    path, instruction = match.groups()
    # The first line authorizes a proposal; preserve ordinary negative
    # constraints in the edit itself, but reject cancellation of the job.
    if re.search(r'(?:작업|접수|실행|생성|요청)\s*(?:은|는|을|를|이|가)?\s*(?:(?:실행|접수|생성)\s*)?(?:하지\s*(?:마|말|않)|하지\s*않|금지|취소|보류|중단)|(?:실행|접수|생성)\s*(?:을|를)?\s*(?:하지\s*(?:마|말|않)|금지|취소|보류|중단)|\b(?:do not|never|don.t)\s+(?:run|submit|execute|generate)\b', instruction, re.I):
        raise ValueError('실행 여부가 불명확한 지시는 직접 접수하지 않습니다.')
    request_id = writer_direct_request_id(job_id)
    request = {'mode':'edit', 'target_path':path, 'prompt':instruction}
    result = dispatch('hermes-delegate-writer', {'request_id':request_id, 'request':request})
    if not isinstance(result, dict) or result.get('state') not in ('accepted', 'unknown'):
        raise ValueError('작가 접수 결과를 확인할 수 없습니다.')
    return {'request_id':request_id, **result}


def dispatch_session_writer(session_id, dispatch, command, payload):
    if session_id is None or command in COMMANDS_WITHOUT_GPU_HANDOFF:
        return dispatch(command, payload)
    from workflow.domains.hermes_agent.gpu_handoff_store import GpuHandoffStore
    from workflow.domains.hermes_agent.resident_queue import find_session_resident
    def checked_dispatch():
        if find_session_resident(session_id):
            raise ValueError('상주 모델의 GPU 양도 절차가 필요합니다. 작가 제안을 검토하세요.')
        return dispatch(command, payload)
    return GpuHandoffStore().run_without_open_session_handoff(session_id, checked_dispatch)


def serve_writer_connections(listener, user_prompt, job_id, dispatch):
    accepted_scene_receipt = None
    while True:
        try:
            client, _ = listener.accept()
        except OSError:
            return
        with client:
            client.settimeout(30)
            try:
                data = b''
                while b'\n' not in data and len(data) <= 128:
                    chunk = client.recv(129 - len(data))
                    if not chunk:
                        break
                    data += chunk
                if data != b'submit\n':
                    raise ValueError('요청 형식 오류')
                if accepted_scene_receipt is None:
                    result = submit_requested_edit(user_prompt, job_id, dispatch)
                    if user_prompt.partition('\n')[0] in DOCUMENT_ACTION_HEADERS:
                        accepted_scene_receipt = result
                else:
                    result = accepted_scene_receipt
            except ValueError as error:
                if str(error) == '상주 모델의 GPU 양도 절차가 필요합니다. 작가 제안을 검토하세요.':
                    result = {'error':'상주 모델의 GPU 양도 절차가 필요합니다. 작가 제안을 검토하세요.'}
                else:
                    result = {'error':'작가 접수 결과를 확인할 수 없습니다. 접수 이력을 확인하세요.'}
            except (OSError, RuntimeError, TypeError, KeyError):
                result = {'error':'작가 접수 결과를 확인할 수 없습니다. 접수 이력을 확인하세요.'}
            try:
                client.sendall(json.dumps(result, ensure_ascii=False).encode() + b'\n')
            except OSError:
                pass
