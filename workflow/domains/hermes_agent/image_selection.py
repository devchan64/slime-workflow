"""접수된 정책과 사용자 지시를 검증해 일반 이미지 생성기를 선택한다."""
from .proposal_selection_contract import EXPLICIT_SERVICE_FIELD
from .task_guide_catalog import MINIMAX_PREFERENCE_KEY
from workflow.common.gpu_job_contract import MINIMAX_IMAGE_SERVICE
import re


def select_image_proposal(proposal, request):
    from workflow.domains.hermes_agent.delegation_proposal import validate_image_proposal_for_service
    if request.get('image_selection_version') != 1:
        return validate_image_proposal_for_service(proposal)
    preferred = request.get(MINIMAX_PREFERENCE_KEY)
    explicit = proposal.get(EXPLICIT_SERVICE_FIELD)
    if type(preferred) is not bool or type(explicit) is not bool:
        raise ValueError('이미지 생성기 지정 여부를 확인할 수 없습니다. 다시 요청하세요.')
    # 대화 이력에는 사용자 발화로 기록된 내부 보고서도 있어 현재 요청만 근거로 쓴다.
    prompt = request.get('prompt', '')
    text = prompt.casefold() if isinstance(prompt, str) else ''
    has_mini = bool(re.search(r'(?<![a-z0-9])(?:minimax|mini\s+max)(?![a-z0-9])|미니\s*맥스', text))
    has_flux = bool(re.search(r'(?<![a-z0-9])flux(?:-[a-z]+)?(?![a-z0-9])|플럭스', text))
    if has_flux or has_mini != explicit:
        raise ValueError('지정한 이미지 생성기를 확정할 수 없습니다. 다시 확인해 주세요.')
    result = {key: value for key, value in proposal.items() if key != EXPLICIT_SERVICE_FIELD}
    result.setdefault('service', MINIMAX_IMAGE_SERVICE)
    result['selection_reason'] = 'MiniMax H3 이미지 생성기를 사용합니다.'
    return validate_image_proposal_for_service(result)
