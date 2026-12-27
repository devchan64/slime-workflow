"""Agent Hub v1 협업 메시지 본문 검증."""
from __future__ import annotations

import re

CODEX_AGENT_ID = 'codex'
ANTIGRAVITY_AGENT_ID = 'antigravity'
HERMES_AGENT_ID = 'hermes'
ALL_AGENT_TARGET = 'all'
CURRENT_AGENT_TARGET = 'me'
DEFAULT_PEER_TARGET = 'peer'
HERMES_ACTOR_NAME = 'Hermes'
AGENT_DISPLAY_NAMES = {
    CODEX_AGENT_ID: 'Codex',
    ANTIGRAVITY_AGENT_ID: 'Antigravity',
    HERMES_AGENT_ID: HERMES_ACTOR_NAME,
}
MESSAGE_TARGET_IDS = (*AGENT_DISPLAY_NAMES, ALL_AGENT_TARGET)
MESSAGE_ACTOR_FIELD = '작업 주체'
SOURCE_SCREEN_FIELD = '출처 화면'
SOURCE_SESSION_FIELD = '출처 세션 ID'
FIELDS = (MESSAGE_ACTOR_FIELD, SOURCE_SCREEN_FIELD, SOURCE_SESSION_FIELD, '응답 대상·기대 결과', '목적·내용', '관련 기록', '확인 상태')
HEADERS = ('[Agent Hub 협업 요청 v1]', '[Agent Hub 협업 답변 v1]')
ACTORS = tuple(AGENT_DISPLAY_NAMES.values())


def validate_message_body(body: str) -> dict[str, str]:
    """필수 필드를 검사한다. 본문 출처 정보는 발신자의 주장으로만 취급한다."""
    if not isinstance(body, str) or len(body) > 32000:
        raise ValueError('메시지 본문은 32000자 이하 문자열이어야 합니다.')
    lines = body.strip().splitlines()
    if not lines or lines[0].strip() not in HEADERS:
        raise ValueError('Agent Hub 요청 또는 답변 v1 머리글이 필요합니다.')
    values = {}
    active = None
    for line in lines[1:]:
        match = next((field for field in FIELDS if line.startswith(field + ':')), None)
        if match:
            if match in values:
                raise ValueError(f'중복 항목: {match}')
            values[match] = line[len(match) + 1:].strip()
            active = match
        elif active is not None:
            values[active] += '\n' + line
        elif line.strip():
            raise ValueError('필수 항목 앞에 예상하지 않은 내용이 있습니다.')
    for field in FIELDS:
        if not values.get(field, '').strip():
            raise ValueError(f'필수 항목을 입력하세요: {field}')
    if values[MESSAGE_ACTOR_FIELD] not in ACTORS:
        raise ValueError('작업 주체는 Codex, Antigravity 또는 Hermes여야 합니다.')
    if lines[0].strip() == HEADERS[1] and not re.search(r'(?<![A-Za-z0-9_])message:[1-9][0-9]*(?![A-Za-z0-9_])', values['관련 기록']):
        raise ValueError('답변의 관련 기록에는 원본 message:ID가 필요합니다.')
    return values


def format_system_message(actor: str, target: str, content: str, *, related: str = '없음', session: str = '확인 불가', reply: bool = False) -> str:
    """내부 생성 메시지도 동일한 형식으로 기록한다."""
    name = AGENT_DISPLAY_NAMES.get(actor)
    if not name or target not in MESSAGE_TARGET_IDS:
        raise ValueError('메시지 참여자 오류')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', session or ''):
        session = '확인 불가'
    value = '\n'.join('  ' + line for line in (content.strip() or '(내용 없음)').splitlines())
    return (f'[Agent Hub 협업 {"답변" if reply else "요청"} v1]\n작업 주체: {name}\n'
            f'출처 화면: 시스템 생성\n출처 세션 ID: {session or "확인 불가"}\n'
            f'응답 대상·기대 결과: {target}\n목적·내용:\n{value}\n관련 기록: {related}\n확인 상태: 시스템 기록')
