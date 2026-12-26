"""에셋별 공통 앵커·접지 크기·표시 높이 계약."""
from decimal import Decimal, ROUND_HALF_UP
import math
import re

from slime_engine.geometry import rectangle_cells

POSITION = 'position'
TEXTURE_KEY = 'textureKey'
BUILDING_ORIGIN = 'origin'
BUILDING_WIDTH = 'width'
BUILDING_HEIGHT = 'height'
FOOTPRINT_COLUMNS = 'groundFootprintColumns'
FOOTPRINT_ROWS = 'groundFootprintRows'
BLOCKS_MOVEMENT = 'billboardBlocksMovement'

SPRITE_ANCHOR_FIELD_NAMES = {'anchorX', 'anchorY'}
BUILDING_SIZE_FIELD_NAMES = {'displayWidthAdjustment', 'displayHeightAdjustment'}
SPRITE_LAYOUT_FIELD_NAMES = {FOOTPRINT_COLUMNS, FOOTPRINT_ROWS, 'displayHeight'}
BILLBOARD_PLACEMENT_FIELD_NAMES = {'billboardPlacementAnchor', BLOCKS_MOVEMENT}
BUILDING_GRADIENT_LIMITS = {'shadowGradientStart': 1.5, 'shadowLength': 256, 'shadowOpacity': 1}
BILLBOARD_SHADOW_DEFAULTS = {'shadowOffsetColumn':0, 'shadowOffsetRow':0, 'shadowScaleX':1, 'shadowScaleY':1}
BILLBOARD_GRADIENT_LIMITS = {'shadowGradientStart': 1.5, 'shadowLengthRatio': 1, 'shadowOpacity': 1}
BILLBOARD_SHADOW_FIELD_NAMES = set(BILLBOARD_SHADOW_DEFAULTS) | BILLBOARD_GRADIENT_LIMITS.keys()

SPRITE_DECIMAL_PRECISION = Decimal('0.01')
SPRITE_DECIMAL_FIELDS = SPRITE_ANCHOR_FIELD_NAMES | {'displayHeight'} | BILLBOARD_SHADOW_FIELD_NAMES


def normalize_sprite_property_precision(current_property_values):
    """유효 범위를 먼저 검사하고 연속값만 소수점 둘째 자리로 반올림한다."""
    validate_sprite_display_properties({'precision-check': current_property_values})
    current_normalized_values = dict(current_property_values)
    for current_field_name in SPRITE_DECIMAL_FIELDS & current_property_values.keys():
        current_rounded_value = float(Decimal(str(current_property_values[current_field_name])).quantize(Decimal('0.000001') if current_field_name in ('shadowScaleX','shadowScaleY') and current_property_values.get('shadowSizeVersion',1)==2 else SPRITE_DECIMAL_PRECISION, rounding=ROUND_HALF_UP))
        current_normalized_values[current_field_name] = 0.0 if current_rounded_value == 0 else current_rounded_value
    validate_sprite_display_properties({'precision-check': current_normalized_values})
    return current_normalized_values


def calculate_billboard_blocking_state(current_property_values):
    """에셋 공용 통행 차단 선택을 점유 크기와 무관하게 보존한다."""
    return current_property_values.get(BLOCKS_MOVEMENT, False)


def calculate_billboard_intersection_properties(current_property_values):
    """수동 앵커와 명시적인 통행 차단 선택을 보존한다."""
    return {**current_property_values,
            BLOCKS_MOVEMENT: calculate_billboard_blocking_state(current_property_values)}


def validate_sprite_display_properties(current_property_catalog):
    if not isinstance(current_property_catalog, dict):
        raise ValueError('스프라이트 공통 속성은 매핑이어야 합니다.')
    for current_texture_key, current_property_values in current_property_catalog.items():
        if not isinstance(current_texture_key, str) or not re.fullmatch('[a-z][a-z0-9-]*', current_texture_key):
            raise ValueError('공통 속성의 텍스처 ID 오류')
        if not isinstance(current_property_values, dict) or (set(current_property_values)-BUILDING_GRADIENT_LIMITS.keys()-BILLBOARD_SHADOW_FIELD_NAMES-{'billboardAnchorMode','shadowCoordinateVersion','shadowSizeVersion','shadowShape'}) not in (SPRITE_ANCHOR_FIELD_NAMES, SPRITE_ANCHOR_FIELD_NAMES | BUILDING_SIZE_FIELD_NAMES, SPRITE_ANCHOR_FIELD_NAMES | SPRITE_LAYOUT_FIELD_NAMES, SPRITE_ANCHOR_FIELD_NAMES | SPRITE_LAYOUT_FIELD_NAMES | {BLOCKS_MOVEMENT}, SPRITE_ANCHOR_FIELD_NAMES | SPRITE_LAYOUT_FIELD_NAMES | BILLBOARD_PLACEMENT_FIELD_NAMES):
            raise ValueError('공통 속성 필드 오류')
        if BLOCKS_MOVEMENT in current_property_values:
            if type(current_property_values[BLOCKS_MOVEMENT]) is not bool:
                raise ValueError('빌보드 통행 차단 속성은 불리언이어야 합니다.')
        if 'billboardPlacementAnchor' in current_property_values and current_property_values['billboardPlacementAnchor'] not in ('top','bottom'):
            raise ValueError('빌보드 배치 앵커는 top 또는 bottom이어야 합니다.')
        if 'billboardAnchorMode' in current_property_values and current_property_values['billboardAnchorMode'] not in ('tile-bottom-center','tile-intersection'):
            raise ValueError('알 수 없는 빌보드 앵커 규격')
        if 'shadowCoordinateVersion' in current_property_values and (type(current_property_values['shadowCoordinateVersion']) is not int or current_property_values['shadowCoordinateVersion'] not in (1,2)):
            raise ValueError('지원하지 않는 그림자 좌표 버전')
        if 'shadowSizeVersion' in current_property_values and (type(current_property_values['shadowSizeVersion']) is not int or current_property_values['shadowSizeVersion'] not in (1,2)):
            raise ValueError('지원하지 않는 그림자 크기 버전')
        if 'shadowShape' in current_property_values and current_property_values['shadowShape'] not in ('circle','rectangle'):
            raise ValueError('그림자 형태는 circle 또는 rectangle이어야 합니다.')
        for current_property_name, current_property_value in current_property_values.items():
            if current_property_name in BILLBOARD_PLACEMENT_FIELD_NAMES or current_property_name in ('billboardAnchorMode','shadowCoordinateVersion','shadowSizeVersion','shadowShape'):
                continue
            if type(current_property_value) not in (int, float) or not math.isfinite(current_property_value):
                raise ValueError('공통 속성은 유한한 숫자여야 합니다.')
            if current_property_name in BUILDING_GRADIENT_LIMITS or current_property_name in BILLBOARD_GRADIENT_LIMITS:
                if SPRITE_LAYOUT_FIELD_NAMES <= current_property_values.keys():
                    current_gradient_limits = BILLBOARD_GRADIENT_LIMITS
                elif 'shadowShape' in current_property_values:
                    current_gradient_limits = BUILDING_GRADIENT_LIMITS
                else:
                    raise ValueError('그림자 대상 속성이 누락되었습니다.')
                if current_property_name not in current_gradient_limits or not 0 <= current_property_value <= current_gradient_limits[current_property_name]:
                    raise ValueError('그림자 그라데이션 범위 오류')
            if current_property_name in SPRITE_ANCHOR_FIELD_NAMES and not ((-16 <= current_property_value <= 16) if current_property_values.get('billboardAnchorMode') in ('tile-bottom-center','tile-intersection') else (0 <= current_property_value <= 16 if set(current_property_values)-BUILDING_GRADIENT_LIMITS.keys()-BILLBOARD_SHADOW_FIELD_NAMES-{'shadowShape'} in (SPRITE_ANCHOR_FIELD_NAMES, SPRITE_ANCHOR_FIELD_NAMES | BUILDING_SIZE_FIELD_NAMES) else 0 <= current_property_value <= 1)):
                raise ValueError('앵커 범위 오류')
            if current_property_name in BUILDING_SIZE_FIELD_NAMES and (type(current_property_value) is not int or not -2048 <= current_property_value <= 2048):
                raise ValueError('건물 크기 보정은 -2048~2048 정수여야 합니다.')
            if current_property_name.startswith('groundFootprint') and (type(current_property_value) is not int or not 1 <= current_property_value <= 8):
                raise ValueError('바닥 크기 범위 오류')
            if current_property_name.startswith('shadowOffset') and not -4 <= current_property_value <= 4:
                raise ValueError('그림자 이동은 -4~4타일이어야 합니다.')
            if current_property_name.startswith('shadowScale') and not (0.001 if current_property_values.get('shadowSizeVersion',1)==2 else (0.05 if current_property_name == 'shadowScaleY' else 0.1)) <= current_property_value <= 4:
                raise ValueError('그림자 크기 범위 오류: 점유 배율은 0.001~4, 이전 타일 길이는 열 0.1~4·행 0.05~4입니다.')
            if current_property_name == 'displayHeight' and not 0 < current_property_value <= 1024:
                raise ValueError('표시 높이 범위 오류')
    return current_property_catalog


def apply_sprite_display_properties(current_map_data, current_property_catalog):
    """맵 원본의 표시 속성 재정의를 거절하고 에셋 공용값만 해석한다."""
    for current_object_record in current_map_data.get('objects', []):
        if current_object_record.get('kind') == 'ward-tower':
            current_tower_properties = current_property_catalog.get('ward-tower-v1')
            if current_tower_properties is not None:
                current_object_record.update(current_tower_properties)
            continue
        current_texture_key = current_object_record.get(TEXTURE_KEY)
        if current_texture_key is None:
            continue
        current_shared_properties = current_property_catalog.get(current_texture_key)
        if current_shared_properties is None or (set(current_shared_properties)-BILLBOARD_SHADOW_FIELD_NAMES-{'billboardAnchorMode','shadowCoordinateVersion','shadowSizeVersion','shadowShape'}) not in (SPRITE_ANCHOR_FIELD_NAMES | SPRITE_LAYOUT_FIELD_NAMES, SPRITE_ANCHOR_FIELD_NAMES | SPRITE_LAYOUT_FIELD_NAMES | {BLOCKS_MOVEMENT}, SPRITE_ANCHOR_FIELD_NAMES | SPRITE_LAYOUT_FIELD_NAMES | BILLBOARD_PLACEMENT_FIELD_NAMES):
            raise ValueError(f'빌보드 공용 속성 누락: {current_texture_key}')
        current_override_fields = set(current_object_record) & (SPRITE_ANCHOR_FIELD_NAMES | SPRITE_LAYOUT_FIELD_NAMES | BILLBOARD_PLACEMENT_FIELD_NAMES | BILLBOARD_SHADOW_FIELD_NAMES | {'billboardAnchorMode','shadowCoordinateVersion','shadowSizeVersion','shadowShape'})
        if current_override_fields:
            raise ValueError(f'맵별 빌보드 공용 속성 재정의 금지: {current_texture_key}: {sorted(current_override_fields)}')
        current_shared_properties = calculate_billboard_intersection_properties(current_shared_properties)
        current_object_record.update(current_shared_properties)
        current_object_record.setdefault(BLOCKS_MOVEMENT, False)
        if current_shared_properties.get('billboardAnchorMode') in ('tile-bottom-center','tile-intersection'):
            current_object_record['billboardPlacementAnchor'] = 'top' if current_shared_properties['anchorY'] < .5 else 'bottom'
    for current_ground_record in current_map_data.get('groundOverrides', []):
        if set(current_ground_record) - {POSITION, TEXTURE_KEY}:
            raise ValueError('타일 배치는 위치·원본 선택만 지정할 수 있습니다. 표시 속성은 공용 렌더러를 사용합니다.')
    for current_building_record in current_map_data.get('buildings', []):
        current_sprite_record = current_building_record.get('sprite', {})
        current_texture_key = current_sprite_record.get(TEXTURE_KEY)
        current_shared_properties = current_property_catalog.get(current_texture_key)
        if current_shared_properties is None or not SPRITE_ANCHOR_FIELD_NAMES <= set(current_shared_properties):
            raise ValueError(f'건물 공용 속성 누락: {current_texture_key}')
        if set(current_sprite_record) & (SPRITE_ANCHOR_FIELD_NAMES | BUILDING_SIZE_FIELD_NAMES):
            raise ValueError(f'맵별 건물 앵커 재정의 금지: {current_texture_key}')
        current_sprite_record.update({current_property_name: current_property_value for current_property_name, current_property_value in current_shared_properties.items() if current_property_name in SPRITE_ANCHOR_FIELD_NAMES | BUILDING_SIZE_FIELD_NAMES | BILLBOARD_SHADOW_FIELD_NAMES | BUILDING_GRADIENT_LIMITS.keys() | {'shadowShape'}})


def collect_billboard_blocked_cells(current_object_records):
    """통행 차단을 선택한 빌보드의 점유 셀 전체를 차단한다."""
    current_blocked_cells = set()
    for current_object_record in current_object_records:
        if not calculate_billboard_blocking_state(current_object_record):
            continue
        current_blocked_cells.update(rectangle_cells(
            current_object_record[POSITION],
            current_object_record[FOOTPRINT_COLUMNS],
            current_object_record[FOOTPRINT_ROWS],
        ))
    return current_blocked_cells
