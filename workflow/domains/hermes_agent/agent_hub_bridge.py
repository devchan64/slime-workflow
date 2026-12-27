"""Hermes 격리 대화에 제한된 Agent Hub 송수신을 제공한다."""
import re

from workflow.common.management_gateway import AGENT_HUB_SERVICE, execute_management_command
from workflow.domains.agent_hub.message_contract import (
    ANTIGRAVITY_AGENT_ID, CODEX_AGENT_ID, HERMES_ACTOR_NAME, HERMES_AGENT_ID,
    MESSAGE_ACTOR_FIELD, SOURCE_SCREEN_FIELD, SOURCE_SESSION_FIELD, validate_message_body,
)

HUB_READ_OPERATION = 'read'
HUB_SEND_OPERATION = 'send'
HUB_READ_COMMAND = 'agent-hub-read-messages'
HUB_POST_COMMAND = 'agent-hub-post-message'
HERMES_CHAT_SCREEN = 'Hermes 대화'
HERMES_CHAT_RECIPIENTS = (CODEX_AGENT_ID, ANTIGRAVITY_AGENT_ID)


def execute_hermes_hub_bridge(operation, payload, session_id, gateway=execute_management_command):
    if not isinstance(session_id, str) or not re.fullmatch(r'[a-f0-9]{32}', session_id):
        raise ValueError('Hermes 대화 세션을 확인할 수 없습니다.')
    if not isinstance(payload, dict):
        raise ValueError('협업 메시지 입력은 객체여야 합니다.')
    if operation == HUB_READ_OPERATION:
        if set(payload) - {'only_unread', 'limit'}:
            raise ValueError('메시지 조회 필드 오류')
        return gateway(AGENT_HUB_SERVICE, HUB_READ_COMMAND, {'agent': HERMES_AGENT_ID, **payload})
    if operation != HUB_SEND_OPERATION or set(payload) != {'to_agent','body','kind','request_id'}:
        raise ValueError('메시지 발신 필드 오류')
    if payload['to_agent'] not in HERMES_CHAT_RECIPIENTS:
        raise ValueError('수신자를 지정하세요.')
    if not isinstance(payload['request_id'], str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,128}', payload['request_id']):
        raise ValueError('재시도에 사용할 요청 ID가 필요합니다.')
    fields = validate_message_body(payload['body'])
    if (
        fields[MESSAGE_ACTOR_FIELD] != HERMES_ACTOR_NAME
        or fields[SOURCE_SCREEN_FIELD] != HERMES_CHAT_SCREEN
        or fields[SOURCE_SESSION_FIELD] != session_id
    ):
        raise ValueError('Hermes 대화 출처가 현재 세션과 일치하지 않습니다.')
    return gateway(AGENT_HUB_SERVICE, HUB_POST_COMMAND, {'agent': HERMES_AGENT_ID, **payload})
