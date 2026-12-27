"""스프라이트 편집기 명령과 요청별 필수 필드. 등록 순서는 CLI 도움말과 공유한다."""

SPRITE_SOURCE_COMMAND = 'sprite-source'
SPRITE_SAVE_COMMAND = 'sprite-save'
SPRITE_LOAD_COMMAND = 'sprite-load'
SPRITE_HISTORY_COMMAND = 'sprite-history'
SPRITE_HISTORY_RESET_COMMAND = 'sprite-history-reset'
SPRITE_DELETE_COMMAND = 'sprite-history-delete'

SPRITE_REQUEST_FIELDS = {
    SPRITE_SOURCE_COMMAND: {'id'},
    SPRITE_SAVE_COMMAND: {'id', 'document'},
    SPRITE_LOAD_COMMAND: {'id'},
    SPRITE_HISTORY_COMMAND: {'id'},
    SPRITE_HISTORY_RESET_COMMAND: {'id'},
    SPRITE_DELETE_COMMAND: {'id', 'revision'},
}
SPRITE_DOCUMENT_COMMANDS = tuple(SPRITE_REQUEST_FIELDS)
