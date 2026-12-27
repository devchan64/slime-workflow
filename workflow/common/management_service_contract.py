"""게이트웨이와 MCP가 명령별 전송 조건을 정할 때 공유하는 서비스와 명령 이름."""

AGENT_HUB_SERVICE = 'agent-hub'
HUB_COMMAND_PREFIX = 'agent-hub-'
CHARACTER_ANIMATION_SERVICE = 'character-animation'
BUILDING_REPLACE_COMMAND = 'building-replace'
BUILDING_REPLACE_PREVIEW_COMMAND = 'building-replace-preview'

BUILDING_IMAGE_COMMANDS = (BUILDING_REPLACE_PREVIEW_COMMAND, BUILDING_REPLACE_COMMAND)
HUB_CONVERSATION_COMMANDS = (
    HUB_COMMAND_PREFIX + 'chat-with-peer',
    HUB_COMMAND_PREFIX + 'ask-peer-review',
)
