"""지도 종류별 원본 경로와 배치 가능한 오브젝트 종류."""

TOWN_KIND = 'town'
FIELD_KIND = 'field'
DECORATION_KIND = 'decoration'
BILLBOARD_KIND = 'billboard'
CENTER_TILE_ANCHOR = 'center'
BATTLEFIELD_DIRECTORY = 'battlefields'
FIELD_DIRECTORY = 'field_tiles'
CITY_DIRECTORY = 'city_layouts'

ANCHOR_MAP_KINDS = (TOWN_KIND, FIELD_KIND)
PLACEMENT_KINDS = (DECORATION_KIND, BILLBOARD_KIND)
INDEX_GROUPS = {
    FIELD_DIRECTORY: 'maps',
    CITY_DIRECTORY: 'layouts',
    BATTLEFIELD_DIRECTORY: 'battlefields',
}
MAP_ROOT = 'assets/maps/'
MAP_SUFFIX = '.yaml'


def anchor_map_path(kind: str, identifier: str) -> str:
    '''편집기가 검증한 도시·야외 지도 ID로 등록부 상대 경로를 만든다.'''
    directory = CITY_DIRECTORY if kind == TOWN_KIND else FIELD_DIRECTORY
    return MAP_ROOT + directory + '/' + identifier + MAP_SUFFIX
