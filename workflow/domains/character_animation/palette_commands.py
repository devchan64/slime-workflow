"""팔레트 관리 명령과 CLI 표시 순서. 전체 삭제는 미리보기 결과를 확인한 뒤 요청한다."""

PALETTE_RESET_PREVIEW_COMMAND = 'palette-reset-preview'
PALETTE_RESET_COMMAND = 'palette-reset'
PALETTE_MARKER_COMMAND = 'palette-marker'
PALETTE_DELETE_COMMAND = 'palette-delete'
PALETTE_RESIZE_COMMAND = 'palette-resize'
PALETTE_SAVE_COMMAND = 'palette-save'
PALETTE_HISTORY_COMMAND = 'palette-history'
PALETTE_LOAD_COMMAND = 'palette-load'
PALETTE_RESET_ACTION = 'reset'

SPRITE_PALETTE_HELP = {
    PALETTE_RESET_PREVIEW_COMMAND: '팔레트 전체 이력 삭제 대상 및 제외 건수 조회',
    PALETTE_RESET_COMMAND: '조회한 팔레트 이력 전체 영구 삭제 (action=reset, expected_jobs 필요)',
    PALETTE_MARKER_COMMAND: '선택한 팔레트 이력의 별표 설정 또는 해제',
    PALETTE_DELETE_COMMAND: '선택한 팔레트 이력 한 건을 영구 삭제',
    PALETTE_RESIZE_COMMAND: '이력 id 또는 투명 png와 목표 프레임 width·height, optimize·cleanup JSON',
    PALETTE_SAVE_COMMAND: '원본 source, 축소 전 before, 결과 result의 PNG Base64와 settings를 담은 JSON',
    PALETTE_HISTORY_COMMAND: '스프라이트 팔레트 생성 이력 조회용 빈 JSON 객체 {}',
    PALETTE_LOAD_COMMAND: '이력 id와 image(source, before, result 중 하나)를 담은 JSON',
}
SPRITE_PALETTE_COMMANDS = tuple(SPRITE_PALETTE_HELP)

PALETTE_FRINGE = 'fringe'
PALETTE_RESULT_IMAGE = 'result'
