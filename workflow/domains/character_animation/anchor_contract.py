"""앵커 좌표 모드와 저장·조회 명령 및 이력 파일 규칙."""

ANCHOR_SAVE_COMMAND = 'anchor-save'
ANCHOR_LOAD_COMMAND = 'anchor-load'
ANCHOR_HISTORY_COMMAND = 'anchor-history'
ANCHOR_HISTORY_RESET_COMMAND = 'anchor-history-reset'
HIDDEN_HISTORY_FILENAME = 'history-hidden.json'
ANCHOR_RESULT_FILENAME = 'result.json'
COORDINATES_FILENAME = 'coordinates.json'
ANCHOR_REQUEST_FILENAME = 'request.json'
ANCHOR_MODE = 'anchor'
FOOT_CENTERS_MODE = 'foot-centers'
ENDPOINTS_MODE = 'endpoints'
ANIMATION_ANCHOR_ARTIFACT = 'character-animation-anchor-review'
STANDING_ANCHOR_ARTIFACT = 'character-standing-anchor-review'

ANCHOR_HISTORY_COMMANDS = (ANCHOR_HISTORY_COMMAND, ANCHOR_HISTORY_RESET_COMMAND)
POINTS_PER_MODE = {ANCHOR_MODE: 1, FOOT_CENTERS_MODE: 2, ENDPOINTS_MODE: 4}
