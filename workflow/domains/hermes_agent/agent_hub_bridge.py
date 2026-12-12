"""Hermes 격리 대화에 제한된 Agent Hub 송수신을 제공한다."""
import re

from workflow.common.management_gateway import execute_management_command
from workflow.domains.agent_hub.message_contract import validate_message_body


def execute_hermes_hub_bridge(operation, payload, session_id, gateway=execute_management_command):
    if not isinstance(session_id, str) or not re.fullmatch(r'[a-f0-9]{32}', session_id):
        raise ValueError('Hermes 대화 세션을 확인할 수 없습니다.')
    if not isinstance(payload, dict):
        raise ValueError('협업 메시지 입력은 객체여야 합니다.')
    if operation == 'read':
        if set(payload) - {'only_unread', 'limit'}:
            raise ValueError('메시지 조회 필드 오류')
        return gateway('agent-hub', 'agent-hub-read-messages', {'agent':'hermes', **payload})
    if operation != 'send' or set(payload) != {'to_agent','body','kind','request_id'}:
        raise ValueError('메시지 발신 필드 오류')
    if payload['to_agent'] not in ('codex','antigravity'):
        raise ValueError('수신자를 지정하세요.')
    if not isinstance(payload['request_id'], str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,128}', payload['request_id']):
        raise ValueError('재시도에 사용할 요청 ID가 필요합니다.')
    fields = validate_message_body(payload['body'])
    if fields['작업 주체'] != 'Hermes' or fields['출처 화면'] != 'Hermes 대화' or fields['출처 세션 ID'] != session_id:
        raise ValueError('Hermes 대화 출처가 현재 세션과 일치하지 않습니다.')
    return gateway('agent-hub','agent-hub-post-message', {'agent':'hermes', **payload})
