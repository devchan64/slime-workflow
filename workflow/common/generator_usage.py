"""생성기 사용설명의 명시적 도메인 원본."""
from pathlib import Path
from workflow.common.management_catalog import MINIMAX_IMAGE_PROFILES

ROOT = Path(__file__).resolve().parents[2]
GENERATOR_USAGE_PATHS = {
    'story-editor': ROOT / 'docs/tools/story-editor/README.md',
    'asset-editor': ROOT / 'generators/asset-editor/README.md',
    'sprite-sheet-editor': ROOT / 'docs/tools/sprite-sheet-editor/README.md',
    'wan22-animate2': ROOT / 'generators/wan_animate2/README.md',
    'wan22-vace': ROOT / 'generators/wan_vace/README.md',
    'minimax-h3-i2v': ROOT / 'generators/minimax_h3/README.md',
    'minimax-h3-ref2va': ROOT / 'workflow/generators/minimax_h3_ref2va/README.md',
    'minimax-h3-mannequin': ROOT / 'generators/minimax_h3_mannequin/README.md',
    'minimax-h3-building': ROOT / 'generators/minimax_h3_building/README.md',
    'minimax-h3-image': ROOT / 'generators/minimax_h3_image/README.md',
    'wan22-i2v': ROOT / 'generators/wan_i2v/README.md',
    'wan21-t2v': ROOT / 'generators/wan21_t2v/README.md',
    'wan21-i2v': ROOT / 'generators/wan21_i2v/README.md',
    'qwen-image-layered': ROOT / 'workflow/generators/qwen_image_layered/README.md',
    'kimodo': ROOT / 'generators/kimodo/README.md',
}

for name in MINIMAX_IMAGE_PROFILES:
    GENERATOR_USAGE_PATHS[f'minimax-h3-{name}'] = ROOT / 'generators' / f'minimax_h3_{name}' / 'README.md'

def read_generator_usage(generator):
    path = GENERATOR_USAGE_PATHS.get(generator)
    if path is None:
        raise ValueError('등록되지 않은 생성기입니다.')
    try:
        return path.read_text(encoding='utf-8')
    except (OSError, UnicodeError) as error:
        raise OSError('사용설명을 읽을 수 없습니다. 생성기 README.md와 읽기 권한을 확인하세요.') from error
