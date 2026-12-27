"""건물 카탈로그 검증과 직교투영 가이드에 공통으로 쓰는 규격."""

GABLE_ROOF = 'gable'
HIP_ROOF = 'hip'
SHED_ROOF = 'shed'
ROOF_LABELS = {GABLE_ROOF: '박공', HIP_ROOF: '우진각', SHED_ROOF: '외쪽'}

SOUTH_ENTRANCE = 'south'
EAST_ENTRANCE = 'east'
ENTRANCE_DIRECTIONS = (SOUTH_ENTRANCE, EAST_ENTRANCE)


def entrance_wall_span(structure):
    """남쪽 출입구는 너비 축, 동쪽 출입구는 깊이 축에 놓인다."""
    return structure['width'] if structure['entrance'] == SOUTH_ENTRANCE else structure['depth']
