"""관리도구 UI 파일의 도메인별 경로. 외부 URL은 변경하지 않는다."""
from pathlib import Path

REVIEW_UI_DIRECTORY = Path(__file__).resolve().parent
REVIEW_UI_FILES = {
    'sprite-editor.html': 'ui/character_animation/sprite-editor.html',
    'sprite-editor.js': 'ui/character_animation/sprite-editor.js',
    'terrain-layout.html': 'ui/game/terrain-layout.html',
    'management.css': 'ui/shared/management.css',
    'generation-progress.js': 'ui/shared/generation-progress.js',
    'generation-studio.css': 'ui/shared/generation-studio.css',
    'management-workflow.js': 'ui/shared/management-workflow.js',
    'review-ui.css': 'ui/shared/review-ui.css',
    'isloon-map-review.html': 'ui/map/isloon-map-review.html',
    'frame-manager.html': 'ui/asset_review/frame-manager.html',
    'walk-sheet.html': 'ui/asset_review/walk-sheet.html',
    'gpu-queue-confirmation.js': 'ui/shared/gpu-queue-confirmation.js',
    'gpu-status.js': 'ui/shared/gpu-status.js',
}
REVIEW_STATIC_ASSETS = {
    '/management/gpu-queue-confirmation.js': ('gpu-queue-confirmation.js', 'text/javascript'),
    '/management/gpu-status.js': ('gpu-status.js', 'text/javascript'),
    '/management/style.css': ('management.css', 'text/css; charset=utf-8'),
    '/management/studio.css': ('management.css', 'text/css; charset=utf-8'),
    '/management/workflow-ui.js': ('management-workflow.js', 'text/javascript; charset=utf-8'),
}


def resolve_review_ui_asset(asset_file_name: str) -> Path:
    if asset_file_name not in REVIEW_UI_FILES:
        raise ValueError("등록되지 않은 관리도구 UI 파일")
    return REVIEW_UI_DIRECTORY / REVIEW_UI_FILES[asset_file_name]


def read_review_shared_styles():
    """단독 HTML 검수에서도 전역 스타일과 검수 배치를 함께 제공한다."""
    return resolve_review_ui_asset('management.css').read_text()+'\n'+resolve_review_ui_asset('review-ui.css').read_text()


def read_animation_anchor_template():
    """공통 앵커 컴포넌트를 독립 실행 가능한 HTML로 조립한다."""
    component_directory = REVIEW_UI_DIRECTORY/'ui/shared/animation-anchor-editor'
    template_source_text = (component_directory/'editor.html').read_text()
    component_script_text = (component_directory.parent/'saved-record-history.js').read_text()+'\n'+(component_directory/'editor.js').read_text()
    component_style_text = (component_directory/'editor.css').read_text()
    return template_source_text.replace('<style></style>', '<style>'+component_style_text+'</style>', 1).replace('__ANCHOR_EDITOR_SCRIPT__', component_script_text)

def native_game_review_document(title):
    """게시된 v2 번들의 직접 마운트 모듈을 현재 문서 주소에서 연다."""
    from html import escape
    loader = (REVIEW_UI_DIRECTORY / 'ui/game/game_native_loader.js').read_text(encoding='utf-8')
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title><link rel="stylesheet" href="/management/style.css"></head>
<body><div id="game-review" aria-busy="true">게임 검수 화면을 불러오는 중입니다.</div>
<script type="module">{loader}
mountNativeGameReview(document.getElementById('game-review'), new URL(location.href));
</script></body></html>"""
