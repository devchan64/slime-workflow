"""프론트엔드 map-sprite-dimensions.mjs와 같은 정적 맵 이미지 상한을 등록 전에 적용한다."""
from pathlib import PurePosixPath
from workflow.common.asset_contract import RETIRED_LIFECYCLE_STATUS

MAX_MAP_SPRITE_SIZE = 512
MAP_IMAGE_DIRECTORIES = ('assets/billboards/', 'assets/buildings/')
PNG_SUFFIX = '.png'
ANIMATION_SUFFIX = '.animation.json'
LIFECYCLE_FIELD = 'lifecycle_status'


def validate_changed_map_sprites(changed, registrations):
    """메타데이터만 폐기한 경우에도 남는 PNG가 정적 이미지로 바뀐다."""
    for path in changed:
        if path.endswith(ANIMATION_SUFFIX):
            path = path.removesuffix(ANIMATION_SUFFIX) + PNG_SUFFIX
        entry = registrations.get(path)
        if entry and not is_retired(entry):
            validate_map_sprite_size(path, entry.get('width'), entry.get('height'), registrations)


def validate_map_sprite_size(path, width, height, registrations):
    """활성 시트는 소비자가 프레임별로 검사한다. 폐기 이력과 다른 이미지에는 적용하지 않는다."""
    if not path.startswith(MAP_IMAGE_DIRECTORIES) or not path.endswith(PNG_SUFFIX):
        return
    metadata_path = str(PurePosixPath(path).with_suffix(ANIMATION_SUFFIX))
    metadata = registrations.get(metadata_path)
    if metadata and not is_retired(metadata):
        return
    if not all(type(value) is int and value > 0 for value in (width, height)):
        raise ValueError(f'PNG 등록 크기 오류: {path}')
    if max(width, height) > MAX_MAP_SPRITE_SIZE:
        raise ValueError(f'정적 빌보드·건물 PNG는 긴 변 {MAX_MAP_SPRITE_SIZE}px 이하로 등록하세요. {path} ({width}×{height})')


def is_retired(entry):
    return entry.get('source', {}).get(LIFECYCLE_FIELD) == RETIRED_LIFECYCLE_STATUS
