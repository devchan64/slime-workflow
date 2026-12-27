"""접수 시 정책에 따라 영상 제안의 생성기를 확정한다."""
from .context_runtime import USER_MESSAGE_ROLE
from .proposal_selection_contract import (
    EXPLICIT_SERVICE_FIELD,
    FIRST_FRAME_MODE,
    VIDEO_EDIT_MODE,
)
from .task_guide_catalog import MINIMAX_PREFERENCE_KEY
from workflow.common.gpu_job_contract import (
    DWPOSE_GENERATOR_SERVICE,
    MINIMAX_REFERENCE_SERVICE,
    MINIMAX_VIDEO_SERVICE,
)
import re

_ALIASES = {
    MINIMAX_VIDEO_SERVICE: (MINIMAX_VIDEO_SERVICE, 'minimax i2v', '미니맥스 i2v'),
    MINIMAX_REFERENCE_SERVICE: (MINIMAX_REFERENCE_SERVICE, 'ref2va', '미니맥스 영상 편집'),
    DWPOSE_GENERATOR_SERVICE: (DWPOSE_GENERATOR_SERVICE,),
}


def _mentioned_video_services(request, mode):
    """최근 메시지 세 개 중 사용자 발화와 현재 요청만 명시적 선택 근거로 쓴다."""
    context = request.get('context') or {}
    messages = context.get('messages', []) if isinstance(context, dict) else []
    texts = []
    if isinstance(messages, list):
        for message in messages[-3:]:
            if isinstance(message, dict) and message.get('role') == USER_MESSAGE_ROLE:
                texts.append(message.get('content'))
    texts.append(request.get('prompt'))
    text = '\n'.join(value for value in texts if isinstance(value, str)).casefold()
    mentioned = {
        service for service, aliases in _ALIASES.items()
        if any(re.search(r'(?<![a-z0-9])' + re.escape(alias) + r'(?![a-z0-9])', text) for alias in aliases)
    }
    if not mentioned and re.search(r'(?<![a-z0-9])(?:minimax|mini max)(?![a-z0-9])|미니\s*맥스', text):
        mentioned.add(MINIMAX_REFERENCE_SERVICE if mode == VIDEO_EDIT_MODE else MINIMAX_VIDEO_SERVICE)
    return text, mentioned


def select_video_proposal(proposal, request):
    """이전 기록은 보존하고 신규 기록은 명시 여부와 정책을 검증한다."""
    if proposal.get('service') not in _ALIASES:
        raise ValueError('지원하지 않는 영상 생성기입니다.')
    if MINIMAX_PREFERENCE_KEY not in request:
        return proposal
    preferred = request[MINIMAX_PREFERENCE_KEY]
    if type(preferred) is not bool or type(proposal.get(EXPLICIT_SERVICE_FIELD)) is not bool:
        raise ValueError('생성기 선택 또는 게이트웨이 정책을 확인할 수 없습니다. 요청을 다시 확인하세요.')
    text, mentioned = _mentioned_video_services(request, proposal.get('mode'))
    explicit = proposal[EXPLICIT_SERVICE_FIELD]
    service = proposal['service']
    if (
        re.search('(?<![a-z0-9])(?:wan(?:2[12])?|vace|animate-?2|fun[ -]control)(?![a-z0-9])|완\\s*모델', text)
        or (mentioned and (len(mentioned) != 1 or not explicit or service not in mentioned))
        or (explicit and service not in mentioned)
    ):
        raise ValueError('사용자가 지정한 영상 생성기를 확정할 수 없습니다. 생성기를 명확히 지정해 주세요.')
    result = {key: value for key, value in proposal.items() if key != EXPLICIT_SERVICE_FIELD}
    if explicit:
        result['selection_reason'] = '사용자가 생성기를 지정했습니다.'
    elif preferred and proposal['mode'] == FIRST_FRAME_MODE and service == MINIMAX_VIDEO_SERVICE:
        result['selection_reason'] = 'MiniMax 우선 정책과 첫 프레임 입력을 적용했습니다.'
    else:
        result['selection_reason'] = '요청 형식과 기존 선택을 적용했습니다.'
    return result
