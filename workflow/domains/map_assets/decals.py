"""단일 지면 타일 데칼의 명시적인 배치 계약을 검증한다."""
from math import isfinite

from slime_engine.geometry import COLUMN, ROW, rotated_square_fits_cell
from slime_engine.terrain import contains
from workflow.common.sprite_display_properties import POSITION, TEXTURE_KEY

GROUND_DECAL_TEXTURE_KEYS = {'pebble-submerged-stones-v1', 'boar-hoof-pair-v1', 'boar-hoof-trail-v1', 'boar-hoof-worn-v1'}
DECAL_ID = 'id'
ORDER = 'order'
OFFSET_X = 'offsetX'
OFFSET_Y = 'offsetY'
SCALE = 'scale'
ROTATION = 'rotation'
OPACITY = 'opacity'
NUMERIC_FIELDS = (OFFSET_X, OFFSET_Y, SCALE, ROTATION, OPACITY)
GROUND_DECAL_RECORD_FIELDS = {DECAL_ID, TEXTURE_KEY, POSITION, ORDER, *NUMERIC_FIELDS}


def _validate_decal_placement(decal: dict, board: dict) -> None:
    """좌표와 표시 속성을 먼저 검사해 잘못된 값과 타일 경계 침범을 구분한다."""
    cell = decal[POSITION]
    if (not isinstance(cell, dict) or set(cell) != {COLUMN, ROW}
            or any(type(value) is not int for value in cell.values())):
        raise ValueError('데칼 좌표 형식 오류')
    if not contains(board, cell):
        raise ValueError('데칼 맵 범위 초과')
    for field in NUMERIC_FIELDS:
        value = decal[field]
        if type(value) not in (int, float) or not isfinite(value):
            raise ValueError('데칼 유한 수치 오류')
    if (type(decal[ORDER]) is not int or decal[ORDER] < 0 or not 0 < decal[SCALE] <= 1
            or not 0 <= decal[ROTATION] < 360 or not 0 <= decal[OPACITY] <= 1):
        raise ValueError('데칼 수치 범위 오류')
    if not rotated_square_fits_cell(decal[OFFSET_X], decal[OFFSET_Y], decal[SCALE], decal[ROTATION]):
        raise ValueError('데칼은 동일 고도 한 타일 안에 배치해야 합니다.')


def validate_ground_decal_records(current_decal_records, current_column_count, current_row_count):
    if not isinstance(current_decal_records, list):
        raise ValueError('데칼 목록 형식 오류')
    board = dict(columns=current_column_count, rows=current_row_count)
    seen = set()
    for decal in current_decal_records:
        if not isinstance(decal, dict) or set(decal) != GROUND_DECAL_RECORD_FIELDS:
            raise ValueError('데칼 필드 오류')
        identifier = decal[DECAL_ID]
        if not isinstance(identifier, str) or not identifier or identifier in seen:
            raise ValueError('데칼 ID 누락·중복')
        seen.add(identifier)
        if decal[TEXTURE_KEY] not in GROUND_DECAL_TEXTURE_KEYS:
            raise ValueError('미등록 데칼 텍스처')
        _validate_decal_placement(decal, board)
