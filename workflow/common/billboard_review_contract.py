"""공용 빌보드 그림자 조회 계약."""
SHADOW_TEXTURES = 'shadowTextures'
SHADOW_REVIEW = 'shadowReview'
MAX_TEXTURES = 20


def validate_shadow_textures(textures):
    if (not isinstance(textures, list) or not 1 <= len(textures) <= MAX_TEXTURES
            or any(not isinstance(key, str) or not 1 <= len(key) <= 96 for key in textures)
            or len(set(textures)) != len(textures)):
        raise ValueError('그림자 검수에는 중복 없는 빌보드 ID 1~20개가 필요합니다.')


SHADOW_OPTIONS = 'shadowOptions'
CONTACT_POINTS = 'points'
TERRAIN = 'terrain'
MAP_PLACEMENTS = 'mapPlacements'
PLACEMENT_REVIEW = 'placementReview'
WALL_REVIEW = 'wallReview'
COURTYARD_WALL = 'field-dry-wall-v1'
PREVIEW_SURFACES = 'previewSurfaces'
ROTATION = 'rotation'
REVIEWED = 'reviewedFingerprint'
SURFACE_KINDS = ('field', 'town')
FLAT = 'flat'
CONTACT_REASONS = ('empty', 'split', 'invisible', 'clipped')
MAX_SURFACE = 24
MAX_POINTS = 8


def validate_shadow_options(textures, options):
    import re
    if not isinstance(options, dict) or set(options) - set(textures):
        raise ValueError('그림자 조건의 대상 ID를 확인하세요.')
    for settings in options.values():
        if not isinstance(settings, dict) or set(settings) - {CONTACT_POINTS, TERRAIN, ROTATION, REVIEWED, MAP_PLACEMENTS, PREVIEW_SURFACES}:
            raise ValueError('그림자 검수 조건 오류')
        if any(type(settings.get(key, False)) is not bool for key in (MAP_PLACEMENTS, PREVIEW_SURFACES)):
            raise ValueError('실제 맵 검수 옵션은 불리언이어야 합니다.')
        if settings.get(PREVIEW_SURFACES) and not settings.get(MAP_PLACEMENTS):
            raise ValueError('미리보기 고도는 실제 맵 검수에서만 지원합니다.')
        if settings.get(MAP_PLACEMENTS) and TERRAIN in settings:
            raise ValueError('실제 배치와 수동 지형은 따로 검수하세요.')
        rotation = settings.get(ROTATION, 0)
        if type(rotation) is not int or rotation not in range(4):
            raise ValueError('회전은 0~3 사분회전입니다.')
        if REVIEWED in settings and (not isinstance(settings[REVIEWED], str)
                                     or not re.fullmatch('[a-f0-9]{64}', settings[REVIEWED])):
            raise ValueError('검수 지문 오류')
        if CONTACT_POINTS in settings:
            points = settings[CONTACT_POINTS]
            if (not isinstance(points, list) or not 1 <= len(points) <= MAX_POINTS
                    or any(not isinstance(p, dict) or set(p) != {'x','y'}
                           or any(type(v) not in (int, float) or not 0 <= v < 4096 for v in p.values())
                           for p in points)):
                raise ValueError('확인한 원본 접지점 1~8개를 지정하세요.')
        if TERRAIN in settings:
            validate_review_surface(settings[TERRAIN])


def validate_review_surface(surface):
    if (not isinstance(surface, dict) or set(surface) != {'kind','position','elevations'}
            or surface['kind'] not in SURFACE_KINDS):
        raise ValueError('지형 종류와 기준 셀, 고도 배열이 필요합니다.')
    grid = surface['elevations']
    if (not isinstance(grid, list) or not 1 <= len(grid) <= MAX_SURFACE
            or any(not isinstance(row, list) or not 1 <= len(row) <= MAX_SURFACE
                   or len(row) != len(grid[0]) or any(type(h) is not int or abs(h) > 1024 for h in row)
                   for row in grid)):
        raise ValueError('고도는 최대 24×24 직사각형 정수 배열입니다.')
    cell = surface['position']
    if (not isinstance(cell, dict) or set(cell) != {'column','row'}
            or any(type(v) is not int for v in cell.values())
            or not 0 <= cell['column'] < len(grid[0]) or not 0 <= cell['row'] < len(grid)):
        raise ValueError('기준 셀이 검수 지형 밖입니다.')
