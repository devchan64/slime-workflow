"""Gateway operations for persisted, versioned MiniMax form instances."""
from workflow.common.gpu_job_contract import MINIMAX_IMAGE_SERVICE, MINIMAX_VIDEO_SERVICE
from workflow.common.management_commands import GENERATION_COMMAND_NAME
from workflow.domains.hermes_agent.command_ids import (
    MINIMAX_FORM_CREATE_COMMAND,
    MINIMAX_FORM_LIST_COMMAND,
    MINIMAX_FORM_PREPARE_COMMAND,
    MINIMAX_FORM_READ_COMMAND,
    MINIMAX_FORM_SAVE_COMMAND,
    MINIMAX_FORM_SUBMIT_COMMAND,
    MINIMAX_FORM_UPDATE_COMMAND,
)
from workflow.domains.hermes_agent.delegation_states import (
    DELEGATION_RECEIPT_ACCEPTED,
    DELEGATION_RECEIPT_NOT_FOUND,
    DELEGATION_RECEIPT_REJECTED,
    DELEGATION_RECEIPT_UNKNOWN,
)
from workflow.domains.hermes_agent.minimax_form_contract import (
    MINIMAX_EXTERNAL_RECEIPT,
    MINIMAX_FORM_EDITING,
    MINIMAX_FORM_SUBMITTING,
    MINIMAX_PROMPT_FIELD,
)
from pathlib import Path
import hashlib

from workflow.domains.hermes_agent.proposal_receipt import proposal_request_id
from workflow.domains.hermes_agent.minimax_form_store import MiniMaxFormStore
from workflow.domains.hermes_agent.minimax_submission import resolve_proposal, submission_digest, submit_from_proposal
from workflow.domains.hermes_agent.delegation_store import HermesDelegationStore


def execute_minimax_form_command(command, payload, *, sessions, read_job, dispatch, forms=None, receipts=None, resolve_job_path=None):
    fields = {
        MINIMAX_FORM_CREATE_COMMAND: {'session_id', 'form_id', 'proposal_job_id', 'service', 'request'},
        MINIMAX_FORM_PREPARE_COMMAND: {'session_id', 'proposal_job_id', 'service'},
        MINIMAX_FORM_LIST_COMMAND: {'session_id'},
        MINIMAX_FORM_READ_COMMAND: {'session_id', 'form_id'},
        MINIMAX_FORM_SAVE_COMMAND: {'session_id', 'form_id', 'revision', 'request'},
        MINIMAX_FORM_UPDATE_COMMAND: {'session_id', 'form_id', 'revision', 'request'},
        MINIMAX_FORM_SUBMIT_COMMAND: {'session_id', 'form_id', 'revision'},
    }
    if command not in fields or not isinstance(payload, dict) or set(payload) != fields[command]:
        raise ValueError('폼 명령 입력 형식 오류')
    session_id = payload['session_id']
    sessions.read_session_record(session_id)
    forms = forms or MiniMaxFormStore(Path(sessions.session_storage_root) / 'minimax-forms.sqlite3')
    def reconcile(form):
        """다른 경로의 접수는 표시만 하고, 같은 요청의 승인만 폼에 기록한다."""
        if form['state'] == MINIMAX_FORM_EDITING:
            expected = proposal_request_id(session_id, form['source_job_id'], form['service'])
            receipt = (receipts or HermesDelegationStore()).read_service_delegation(expected, form['service'])
            if receipt.get('state') in (DELEGATION_RECEIPT_ACCEPTED, DELEGATION_RECEIPT_UNKNOWN, DELEGATION_RECEIPT_REJECTED):
                return {**form, 'state':MINIMAX_EXTERNAL_RECEIPT, 'receipt_state':receipt['state'], 'job_id':receipt.get('job_id')}
            return form
        if form['state'] != MINIMAX_FORM_SUBMITTING:
            return form
        expected = proposal_request_id(session_id, form['source_job_id'], form['service'])
        if form.get('request_id') != expected:
            raise ValueError('폼 접수 ID가 제안과 일치하지 않습니다.')
        receipt = (receipts or HermesDelegationStore()).read_service_delegation(
            expected, form['service'], expected_request_sha256=submission_digest(form['service'], form['request']))
        if receipt.get('state') == DELEGATION_RECEIPT_ACCEPTED:
            return forms.mark_accepted(session_id, form['form_id'], expected, receipt['job_id'])
        # Absence or an indeterminate receipt cannot prove that dispatch did not
        # reach the generator. Keep the pinned version and never dispatch here.
        return {**form, 'receipt_state':receipt.get('state', DELEGATION_RECEIPT_UNKNOWN)}
    if command == MINIMAX_FORM_LIST_COMMAND:
        rows = forms.list(session_id)
        for index, row in enumerate(rows):
            if row['state'] in (MINIMAX_FORM_EDITING, MINIMAX_FORM_SUBMITTING):
                recovered = reconcile(forms.read(session_id, row['form_id']))
                rows[index] = {key:value for key,value in recovered.items() if key not in ('request', 'sha256')}
        return {'forms': rows}
    if command == MINIMAX_FORM_PREPARE_COMMAND:
        service, job = payload['service'], payload['proposal_job_id']
        request_id = proposal_request_id(session_id, job, service)
        origin = {'session_id':session_id, 'proposal_job_id':job, 'request_id':request_id}
        proposal, _ = resolve_proposal(origin, service, sessions=sessions, read_job=read_job)
        form_id = hashlib.sha256(('minimax-form:' + request_id).encode()).hexdigest()[:32]
        if service == MINIMAX_IMAGE_SERVICE:
            request = {'action':GENERATION_COMMAND_NAME, MINIMAX_PROMPT_FIELD:proposal[MINIMAX_PROMPT_FIELD], 'images':[], 'width':proposal['width'],
                       'height':proposal['height'], 'steps':6, 'seed':proposal['seed']}
        else:
            request = {'action':GENERATION_COMMAND_NAME, MINIMAX_PROMPT_FIELD:proposal[MINIMAX_PROMPT_FIELD], 'images':[], 'width':1344, 'height':768,
                       'frames':124, 'steps':4, 'turbo':True, 'seed':42}
        # A previous submission through the legacy proposal path must not appear
        # as a fresh editable form.  Unknown/rejected receipts need reconciliation.
        existing = next((item for item in forms.list(session_id) if item['form_id'] == form_id), None)
        if (
            not existing
            and (receipts or HermesDelegationStore()).read_service_delegation(request_id, service).get('state') != DELEGATION_RECEIPT_NOT_FOUND
        ):
            raise ValueError('기존 접수가 있어 폼을 새로 만들 수 없습니다. 원 접수 상태를 확인하세요.')
        if service == MINIMAX_IMAGE_SERVICE and resolve_job_path:
            from workflow.domains.hermes_agent.proposal_references import proposal_reference_paths, snapshot_reference_images
            detail = read_job(job)
            session = sessions.read_session_record(session_id)
            message = next(item for item in session['messages'] if item.get('job_id') == job)
            paths = proposal_reference_paths(message, detail, detail.get('final_response') or '')
            if paths:
                request['images'] = snapshot_reference_images(resolve_job_path(job), paths)
                if existing:
                    current = reconcile(forms.read(session_id, form_id))
                    pristine = {**request, 'images':[]}
                    if current['state'] == MINIMAX_FORM_EDITING and current['revision'] == 1 and current['request'] == pristine:
                        return forms.save(session_id, form_id, current['revision'], request)
                    return current
        return forms.create(session_id, form_id, service, job, request)
    form_id = payload['form_id']
    if command == MINIMAX_FORM_CREATE_COMMAND:
        service, job = payload['service'], payload['proposal_job_id']
        request_id = proposal_request_id(session_id, job, service)
        expected_form_id = hashlib.sha256(('minimax-form:' + request_id).encode()).hexdigest()[:32]
        if form_id != expected_form_id:
            raise ValueError('폼 ID가 원 제안과 일치하지 않습니다.')
        resolve_proposal({'session_id':session_id, 'proposal_job_id':job, 'request_id':request_id}, service,
                         sessions=sessions, read_job=read_job)
        existing = next((item for item in forms.list(session_id) if item['form_id'] == form_id), None)
        if (
            not existing
            and (receipts or HermesDelegationStore()).read_service_delegation(request_id, service).get('state') != DELEGATION_RECEIPT_NOT_FOUND
        ):
            raise ValueError('기존 접수가 있어 폼을 새로 만들 수 없습니다. 원 접수 상태를 확인하세요.')
        return forms.create(session_id, form_id, service, job, payload['request'])
    if command == MINIMAX_FORM_READ_COMMAND:
        return reconcile(forms.read(session_id, form_id))
    if command == MINIMAX_FORM_SAVE_COMMAND:
        if reconcile(forms.read(session_id, form_id))['state'] != MINIMAX_FORM_EDITING:
            raise ValueError('기존 접수 상태를 확인하세요.')
        return forms.save(session_id, form_id, payload['revision'], payload['request'])
    if command == MINIMAX_FORM_UPDATE_COMMAND:
        changes = payload['request']
        if not isinstance(changes, dict) or not changes or set(changes) - {MINIMAX_PROMPT_FIELD, 'seed', 'width', 'height'}:
            raise ValueError('변경할 프롬프트·시드·크기만 전달하세요.')
        form = reconcile(forms.read(session_id, form_id))
        if form['revision'] != payload['revision'] or form['state'] != MINIMAX_FORM_EDITING:
            raise ValueError('폼이 변경됐거나 접수가 시작됐습니다. 최신 상태를 확인하세요.')
        request = {**form['request'], **changes}
        prompt, seed = request.get(MINIMAX_PROMPT_FIELD), request.get('seed')
        max_seed = 2147483647 if form['service'] == MINIMAX_VIDEO_SERVICE else 4294967295
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 8000 or type(seed) is not int or not 0 <= seed <= max_seed:
            raise ValueError('프롬프트 또는 시드를 확인하세요.')
        width, height = request.get('width'), request.get('height')
        if form['service'] == MINIMAX_IMAGE_SERVICE:
            if any(type(size) is not int or not 480 <= size <= 2048 or size % 32 for size in (width, height)):
                raise ValueError('이미지 크기는 480~2048의 32배수여야 합니다.')
        else:
            from generators.minimax_h3.contracts import SUPPORTED_VIDEO_RESOLUTIONS
            if type(width) is not int or type(height) is not int or (width, height) not in SUPPORTED_VIDEO_RESOLUTIONS:
                raise ValueError('영상 크기는 1920×1088, 1280×1280, 1280×1024, 1024×1024, 1024×768, 1344×768, 768×1344, 768×1024, 512×768 또는 768×768이어야 합니다.')
        if MINIMAX_PROMPT_FIELD in changes:
            request.pop('expected_prompt_sha256', None)
        return forms.save(session_id, form_id, payload['revision'], request)
    form = reconcile(forms.read(session_id, form_id))
    if form['state'] == MINIMAX_EXTERNAL_RECEIPT:
        raise ValueError('기존 접수 상태를 확인하세요.')
    service, job = form['service'], form['source_job_id']
    request_id = proposal_request_id(session_id, job, service)
    origin = {'session_id':session_id, 'proposal_job_id':job, 'request_id':request_id}
    _, manager = resolve_proposal(origin, service, sessions=sessions, read_job=read_job)
    manager.validate_generation_request(form['request'])
    form = forms.pin_submission(session_id, form_id, payload['revision'], request_id)
    result = submit_from_proposal({**origin, 'service':service, 'request':form['request']}, sessions=sessions,
                                  read_job=read_job, dispatch=dispatch, store=receipts)
    if result.get('state') == DELEGATION_RECEIPT_ACCEPTED:
        forms.mark_accepted(session_id, form_id, request_id, result['job_id'])
    return result
