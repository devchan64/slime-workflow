"""Kimodo GPU 양도 확인의 입력·세션·모델을 하나의 검토값으로 고정한다."""
from workflow.common.gpu_job_contract import (
    HERMES_SERVICE_NAME,
    KIMODO_GENERATOR_SERVICE,
    MINIMAX_IMAGE_SERVICE,
    WRITER_AGENT_SERVICE,
)
from workflow.common.hermes_model_routing import COMPLEX_MODEL
from workflow.domains.hermes_agent.gpu_handoff_contract import (
    HANDOFF_TARGET_REQUEST,
    RESERVATION_ENTRY_RECORDED,
    RESERVATION_LIST_AVAILABLE,
    RESIDENT_MODEL_READY,
)
import hashlib
import hmac
import re

from generators.kimodo.contracts import validate_kimodo_request
from workflow.domains.hermes_agent.gpu_handoff_store import GpuHandoffStore, _canonical_input
from workflow.domains.hermes_agent.resident_queue import inspect_resident
from workflow.domains.hermes_agent.session_store import HermesSessionStore
from workflow.domains.hermes_agent.management_observer import read_hermes_gpu_reservation_snapshot


def _review_hash(session_id, resident_id, request, service=KIMODO_GENERATOR_SERVICE):
    binding = {'session_id':session_id, 'resident_id':resident_id, 'model':COMPLEX_MODEL,
               'service':service, 'request':request}
    return hashlib.sha256(_canonical_input(binding)).hexdigest()


def preview_handoff(session_id, resident_id, service, request, *, session_store=None, resident_inspector=inspect_resident,
                           reservation_snapshot=read_hermes_gpu_reservation_snapshot):
    """승인 없이 확인 대상과 유효한 상주 모델만 읽는다."""
    (session_store or HermesSessionStore()).read_session_record(session_id)
    if service == KIMODO_GENERATOR_SERVICE:
        validate_kimodo_request(request)
    elif service == MINIMAX_IMAGE_SERVICE:
        from .gpu_handoff_minimax_image import verify_form
        verify_form(session_id,request)
    elif service == WRITER_AGENT_SERVICE:
        from workflow.domains.hermes_agent.gpu_handoff_writer import validate_bound_writer_request
        validate_bound_writer_request(request)
    else:
        from workflow.domains.hermes_agent.video_operations import HERMES_VIDEO_SERVICES, validate_hermes_video_request
        from workflow.domains.hermes_agent.audio_operations import HERMES_AUDIO_SERVICES, validate_hermes_audio_request
        if service in HERMES_VIDEO_SERVICES:
            validate_hermes_video_request(service, request)
        elif service in HERMES_AUDIO_SERVICES:
            validate_hermes_audio_request(service, request)
        else:
            raise ValueError('지원하지 않는 GPU 양도 서비스입니다.')
    input_bytes = _canonical_input(request)
    resident = resident_inspector(resident_id, session_id)
    if not isinstance(resident, dict) or resident.get('state') != RESIDENT_MODEL_READY or resident.get('model') != COMPLEX_MODEL or resident.get('gpu_loaded') is not True or resident.get('reservation_verified') is not True:
        raise ValueError('해제할 Qwen 3.8 상주 모델과 GPU 예약을 확인할 수 없습니다.')
    reservations = reservation_snapshot()
    if (not isinstance(reservations, dict) or reservations.get('status') != RESERVATION_LIST_AVAILABLE or reservations.get('truncated') is not False
            or not isinstance(reservations.get('records'), list)
            or any(not isinstance(item, dict) or item.get('state') != RESERVATION_ENTRY_RECORDED or not isinstance(item.get('service'), str) for item in reservations['records'])):
        raise ValueError('GPU 예약 전체를 확인할 수 없어 양도를 검토할 수 없습니다.')
    if sum(item['service'] == HERMES_SERVICE_NAME for item in reservations['records']) != 1:
        raise ValueError('다른 헤르메스 GPU 작업이 있거나 예약이 확인되지 않습니다. 해당 작업이 끝난 뒤 다시 검토하세요.')
    return {'session_id':session_id, 'resident_id':resident_id, 'service':service, 'model':COMPLEX_MODEL,
            'input_digest':hashlib.sha256(input_bytes).hexdigest(), 'review_hash':_review_hash(session_id, resident_id, request, service),
            'sequence':['wait_and_release', 'generate', 'reload']}


def approve_handoff(request_id, session_id, resident_id, service, request, review_hash, *, confirmed,
                           store=None, session_store=None, resident_inspector=inspect_resident,
                           reservation_snapshot=read_hermes_gpu_reservation_snapshot, resident_conflict_check=None, writer_receipt_store=None):
    """명시적 확인과 동일 검토값이 있을 때만 재시작 가능한 양도를 저장한다."""
    if confirmed is not True or not isinstance(review_hash, str) or not re.fullmatch(r'[a-f0-9]{64}', review_hash):
        raise ValueError('해제와 작업 후 재적재에 대한 명시적 확인이 필요합니다.')
    expected = _review_hash(session_id, resident_id, request, service)
    if not hmac.compare_digest(review_hash, expected):
        raise ValueError('검토한 세션, 모델 또는 생성 입력이 변경되었습니다.')
    store = store or GpuHandoffStore()
    existing = store.read(request_id)
    if existing is not None:
        if (existing['session_id'] != session_id or existing['resident_id'] != resident_id
                or existing['service'] != service or existing[HANDOFF_TARGET_REQUEST] != request):
            raise ValueError('같은 접수 ID를 다른 확인 대상에 사용할 수 없습니다.')
        return {**existing, 'duplicate':True}
    review = preview_handoff(session_id, resident_id, service, request, session_store=session_store,
                                   resident_inspector=resident_inspector, reservation_snapshot=reservation_snapshot)
    if resident_conflict_check is None:
        from workflow.domains.hermes_agent.resident_queue import ensure_no_other_active_residents
        resident_conflict_check = ensure_no_other_active_residents
    def precommit():
        resident_conflict_check(resident_id)
        if service==WRITER_AGENT_SERVICE:
            from workflow.domains.hermes_agent.gpu_handoff_writer import ensure_writer_target_unclaimed
            ensure_writer_target_unclaimed(request_id,writer_receipt_store)
    return store.approve(request_id, session_id, service, review['input_digest'], target_request=request,
                         resident_id=resident_id, confirmed=True, precommit_check=precommit)


def preview_kimodo_handoff(session_id, resident_id, request, **kwargs):
    return preview_handoff(session_id, resident_id, KIMODO_GENERATOR_SERVICE, request, **kwargs)


def approve_kimodo_handoff(request_id, session_id, resident_id, request, review_hash, **kwargs):
    return approve_handoff(request_id, session_id, resident_id, KIMODO_GENERATOR_SERVICE, request, review_hash, **kwargs)
