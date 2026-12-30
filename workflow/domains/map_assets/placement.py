"""중심 앵커 장식의 접지 영역을 보수적으로 검사한다."""
from workflow.domains.map_assets.placement_contract import BILLBOARD_KIND, PLACEMENT_KINDS
from workflow.domains.map_assets.source_contract import RETIRED_LIFECYCLE_STATUS
from math import isfinite

from slime_engine.battlefield import PlacementIssue, placement_issue
from slime_engine.billboard import BLOCKS_MOVEMENT, ANCHOR_MODE, ANCHOR_X, CONTACT_MODES, contact_cells
from slime_engine.geometry import COLUMN, ROW, point, rectangle_cells
from workflow.common.sprite_display_properties import FOOTPRINT_COLUMNS, FOOTPRINT_ROWS, POSITION, TEXTURE_KEY


BILLBOARD_TEXTURE_KEY = 'billboardTextureKey'
SCENERY_WARNING = '통행 장식이 이동을 차단하거나 차단 칸과 겹칩니다.'
PLACEMENT_WARNINGS = {
    PlacementIssue.UNKNOWN_ROLE: '알 수 없는 전장 배치 역할입니다.',
    PlacementIssue.SCENERY_BLOCKS: SCENERY_WARNING,
    PlacementIssue.SCENERY_OVERLAP: SCENERY_WARNING,
    PlacementIssue.INVALID_LINKS: '장애물 차단 좌표의 형식·중복·배치 원점 포함 여부를 확인하세요.',
    PlacementIssue.OUTSIDE_FOOTPRINT: '장애물의 차단 칸이 점유 범위를 벗어납니다.',
    PlacementIssue.NOT_BLOCKED: '장애물의 차단 칸이 지형과 일치하지 않습니다.',
}


def battlefield_placement_warning(
    record: dict, catalog: dict, blocked: set[tuple[int, int]], *, bounds: tuple[int, int] | None = None,
) -> str | None:
    """팔레트 후보와 속성 미리보기에 같은 전장 규칙을 적용한다. 크기를 넘기면 경계도 검사한다."""
    texture = record.get(TEXTURE_KEY)
    properties = catalog.get(texture) if isinstance(texture, str) else None
    if not properties or FOOTPRINT_COLUMNS not in properties or FOOTPRINT_ROWS not in properties:
        return f'전투필드 빌보드 점유 정보가 없습니다: {texture}'
    position = record.get(POSITION)
    if not isinstance(position, dict) or any(type(position.get(axis)) is not int for axis in (COLUMN, ROW)):
        return f'전투필드 빌보드 위치 오류: {texture}'
    footprint = calculate_centered_footprint_cells(
        point(position), properties[FOOTPRINT_COLUMNS], properties[FOOTPRINT_ROWS],
    )
    if bounds is not None:
        columns, rows = bounds
        if any(not (0 <= x < columns and 0 <= y < rows) for x, y in footprint):
            return f'전투필드 빌보드 점유 범위가 필드 밖입니다: {texture}'
    issue = placement_issue(record, footprint, blocked, blocks_movement=properties.get(BLOCKS_MOVEMENT, False))
    return PLACEMENT_WARNINGS[issue] if issue is not None else None


def calculate_centered_footprint_cells(current_cell_position, current_footprint_columns, current_footprint_rows):
    """기준 셀부터 열·행 증가 방향으로 선언한 개수만큼 반환한다."""
    if any(type(current_dimension_value) is not int or current_dimension_value < 1 for current_dimension_value in (current_footprint_columns, current_footprint_rows)):
        raise ValueError('장식 점유 폭은 양의 정수여야 합니다.')
    origin = dict(column=current_cell_position[0], row=current_cell_position[1])
    return set(rectangle_cells(origin, current_footprint_columns, current_footprint_rows))


def validate_scenery_ground_placement(current_ground_cells, current_elevation_rows, current_reserved_cells):
    """실제 점유 타일의 고도 일치를 검사한다. 점유 밖의 단차는 허용한다."""
    if not current_ground_cells or not current_elevation_rows or not current_elevation_rows[0]:
        raise ValueError('접지 셀과 고도 행이 필요합니다.')
    current_column_count = len(current_elevation_rows[0])
    if any(len(current_elevation_row) != current_column_count for current_elevation_row in current_elevation_rows):
        raise ValueError('고도 행의 너비가 일치해야 합니다.')
    if any(not (0 <= current_column_index < current_column_count and 0 <= current_row_index < len(current_elevation_rows)) for current_column_index, current_row_index in current_ground_cells):
        return '맵 경계 침범'
    if current_ground_cells & current_reserved_cells:
        return '예약 영역 중첩'
    if len({current_elevation_rows[current_row_index][current_column_index] for current_column_index, current_row_index in current_ground_cells}) != 1:
        return '접지 영역 고도 불일치'
    return None


def calculate_billboard_support_cells(current_object_record, current_property_values):
    """렌더러의 교차점과 수동 아랫변 중심이 닿는 지면 셀을 반환한다."""
    origin = point(current_object_record[POSITION])
    footprint = calculate_centered_footprint_cells(
        origin, current_property_values[FOOTPRINT_COLUMNS], current_property_values[FOOTPRINT_ROWS],
    )
    # 추가 접지점은 고도 검사에만 사용하며 이동 차단 영역을 넓히지 않는다.
    return footprint | contact_cells(origin, current_property_values)


def validate_billboard_support_elevations(current_object_record, current_property_values, current_elevation_rows):
    current_support_cells = calculate_billboard_support_cells(current_object_record, current_property_values)
    current_failure_reason = validate_scenery_ground_placement(current_support_cells, current_elevation_rows, set())
    if current_failure_reason:
        return '배치 기준점·아랫변 접지 ' + current_failure_reason
    return None


def validate_scenery_object_collisions(current_object_records, current_property_catalog, current_elevation_rows):
    """장식 접지 충돌을 모아 예외로 반환한다. 화면 위쪽 실루엣 겹침은 제외한다."""
    current_cell_owners = {}
    current_error_messages = []
    for current_object_record in current_object_records:
        if current_object_record['kind'] not in PLACEMENT_KINDS:
            continue
        current_object_position = current_object_record[POSITION]
        current_property_values = current_property_catalog[current_object_record['textureKey']]
        current_ground_cells = calculate_centered_footprint_cells(
            point(current_object_position),
            current_property_values[FOOTPRINT_COLUMNS], current_property_values[FOOTPRINT_ROWS])
        current_failure_reason = validate_billboard_support_elevations(current_object_record, current_property_values, current_elevation_rows)
        if current_failure_reason:
            current_error_messages.append(f"{current_object_record['id']}: {current_failure_reason} · {current_object_position}")
        for current_ground_cell in sorted(current_ground_cells):
            for current_previous_owner in current_cell_owners.get(current_ground_cell, []):
                current_error_messages.append(f"{current_previous_owner} ↔ {current_object_record['id']}: 점유 영역 충돌 · {current_ground_cell}")
            current_cell_owners.setdefault(current_ground_cell, []).append(current_object_record['id'])
    if current_error_messages:
        raise ValueError('장식 배치 검수 실패:\n' + '\n'.join(current_error_messages))


SCENERY_ALPHA_VISIBLE_THRESHOLD = 16


def validate_scenery_image_footprint(current_texture_key, current_source_image, current_property_values, current_tile_width):
    """이미지 유효성만 확인한다. 입체 실루엣을 바닥 접촉면으로 추정하지 않는다."""
    current_numeric_values = (current_property_values['displayHeight'], current_property_values[ANCHOR_X], current_tile_width)
    manual = current_property_values.get(ANCHOR_MODE) in CONTACT_MODES
    minimum, maximum = (-16, 16) if manual else (0, 1)
    height, anchor_x, tile_width = current_numeric_values
    if (any(type(value) not in (int, float) or not isfinite(value) for value in current_numeric_values)
            or height <= 0 or tile_width <= 0 or not minimum <= anchor_x <= maximum):
        raise ValueError('이미지 접지 검사 크기·앵커 값이 잘못되었습니다.')
    calculate_centered_footprint_cells((0, 0), current_property_values[FOOTPRINT_COLUMNS], current_property_values[FOOTPRINT_ROWS])
    current_alpha_image = current_source_image.convert('RGBA').getchannel('A').point(lambda current_alpha_value: 255 if current_alpha_value >= SCENERY_ALPHA_VISIBLE_THRESHOLD else 0)
    if current_alpha_image.getbbox() is None:
        raise ValueError(f'{current_texture_key}: 불투명 영역이 없는 이미지')


def validate_registered_scenery_images(current_object_records, current_property_catalog, current_tile_width, current_tile_height, current_elevation_rows, current_billboard_scale=1, current_image_manifest=None):
    """원본 속성은 보존하고 렌더 배율을 반영한 이미지 접지를 검사한다."""
    if not isinstance(current_billboard_scale, (int, float)) or isinstance(current_billboard_scale, bool) or not isfinite(current_billboard_scale) or current_billboard_scale <= 0:
        raise ValueError("빌보드 렌더 배율은 양수여야 합니다.")
    current_property_catalog = {current_texture_key: {**current_property_values, "displayHeight": current_property_values["displayHeight"] * current_billboard_scale} for current_texture_key, current_property_values in current_property_catalog.items()}
    from pathlib import Path
    from PIL import Image
    from workflow.common.map_tile_assets import load_registered_tiles, resolve_registered_sprite
    current_source_catalog = load_registered_tiles() if current_image_manifest is None else None
    current_texture_paths = {}
    current_database_images = {}
    for current_asset_path, current_asset_record in (current_source_catalog[1].items() if current_source_catalog else ()):
        if (current_asset_record.get('source', {}).get('lifecycle_status') != RETIRED_LIFECYCLE_STATUS
                and (current_asset_record['managementId'].startswith('image.scenery.') or current_asset_path.startswith('assets/billboards/'))):
            current_texture_name = current_asset_record.get('source', {}).get(BILLBOARD_TEXTURE_KEY, Path(current_asset_path).stem)
            if current_texture_name in current_texture_paths:
                raise ValueError('지형지물 텍스처 ID 중복: ' + current_texture_name)
            current_texture_paths[current_texture_name] = current_asset_path
    current_error_messages = []
    for current_object_record in current_object_records:
        if current_object_record['kind'] not in PLACEMENT_KINDS:
            continue
        current_texture_key = current_object_record['textureKey']
        current_frame_size = current_object_record.get('frameSize') if current_object_record['kind'] == BILLBOARD_KIND else None
        if current_image_manifest is not None:
            from io import BytesIO
            from workflow.domains.map_assets.database_images import read_database_published_image
            if current_texture_key not in current_image_manifest:
                raise ValueError('DB 맵 이미지 등록 누락: '+current_texture_key)
            if current_texture_key not in current_database_images:
                current_database_images[current_texture_key] = read_database_published_image(current_image_manifest[current_texture_key]['sha256'])[0]
            current_image_input = BytesIO(current_database_images[current_texture_key])
        else:
            if current_texture_key not in current_texture_paths:
                raise ValueError('지형지물 이미지 등록 누락: ' + current_texture_key)
            current_image_input, _ = resolve_registered_sprite(current_texture_paths[current_texture_key], current_source_catalog)
        with Image.open(current_image_input) as current_source_image:
            if current_object_record['kind'] == BILLBOARD_KIND:
                if type(current_frame_size) is not int or current_frame_size <= 0 or current_source_image.width % current_frame_size or current_source_image.height % current_frame_size:
                    raise ValueError(f'{current_texture_key}: 빌보드 프레임 크기 오류')
                current_frame_images = [current_source_image.crop((current_column_offset, current_row_offset, current_column_offset+current_frame_size, current_row_offset+current_frame_size)) for current_row_offset in range(0, current_source_image.height, current_frame_size) for current_column_offset in range(0, current_source_image.width, current_frame_size)]
            else:
                current_frame_images = [current_source_image]
            for current_frame_index, current_frame_image in enumerate(current_frame_images):
                try:
                    validate_scenery_image_footprint(current_texture_key, current_frame_image, current_property_catalog[current_texture_key], current_tile_width)
                except ValueError as current_validation_error:
                    current_error_messages.append(f'{current_validation_error} · 프레임 {current_frame_index}')
                try:
                    validate_image_contact_elevations(current_object_record, current_frame_image, current_property_catalog[current_texture_key], current_elevation_rows, current_tile_width, current_tile_height)
                except ValueError as current_validation_error:
                    current_error_messages.append(f'{current_validation_error} · 프레임 {current_frame_index}')
    if current_error_messages:
        raise ValueError('장식 이미지 점유 검수 실패:\n' + '\n'.join(current_error_messages))


def validate_image_contact_elevations(current_object_record, current_source_image, current_property_values, current_elevation_rows, current_tile_width, current_tile_height):
    """바닥 타일 점유 계약으로 고도를 검사한다. 이미지 크기는 점유 칸 수를 바꾸지 않는다."""
    if not isfinite(current_tile_height) or current_tile_height <= 0:
        raise ValueError('바닥 타일 높이는 양수여야 합니다.')
    validate_scenery_image_footprint(current_object_record['textureKey'], current_source_image, current_property_values, current_tile_width)
    current_ground_cells = calculate_centered_footprint_cells(
        point(current_object_record[POSITION]),
        current_property_values[FOOTPRINT_COLUMNS], current_property_values[FOOTPRINT_ROWS])
    current_failure_reason = validate_billboard_support_elevations(current_object_record, current_property_values, current_elevation_rows)
    if current_failure_reason:
        raise ValueError(f"{current_object_record['id']} / {current_object_record['textureKey']}: 타일 {current_failure_reason} · 점유 셀 {sorted(current_ground_cells)}")
    return current_ground_cells
