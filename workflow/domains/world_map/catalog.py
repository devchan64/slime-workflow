"""등록 원본에서 월드맵 읽기 전용 검수 계약을 구성한다."""
import yaml
from slime_engine.layout import COMPASS, CONNECTIONS, DIRECTION, OPPOSITE_DIRECTION, TARGET, matches_direction
from workflow.common.map_tile_assets import load_registered_tiles, resolve_registered_asset, UniqueAssetYamlLoader
from workflow.common.map_asset_sources import read_registered_map_data, load_review_map_identifiers

IDENTIFIER = 'id'
TARGET_WAYPOINT = 'targetWaypointId'
WORLD_MAP_SOURCE = 'world-map.yaml'
WORLD_ASSET_ROOT = 'assets/ui/world-map'
WORLD_THUMBNAIL_CATALOG_PATH = WORLD_ASSET_ROOT + '/thumbnails.yaml'
THUMBNAIL_DIRECTORY = WORLD_ASSET_ROOT + '/thumbnails'
THUMBNAIL_ID_PREFIX = 'image.ui.world-map.'
THUMBNAIL_ID = 'thumbnailId'
# 게임 클라이언트 src/client/worldMap.ts와 동일한 공유 범위다. 원장에 명시한 경우에만 적용한다.
SHARED_THUMBNAILS = {
    'waterknot': 'reedhaven',
    'potpass': 'stonewarm',
    'moonstone-flat': 'dry-creek',
    'rope-bank': 'clover-bank',
    'reed-knee': 'reed-crossing',
    'white-ledge': 'wind-hills',
    'upper-valley': 'grove',
    'stone-slope': 'broken-quarry',
    'first-hearth': 'cinder-path',
    'basket-road': 'mill-ridge',
    'whiteridge-pass': 'wind-hills',
    'whiteridge': 'stonewarm',
    'windknot-road': 'windrow-road',
    'windknot': 'reedhaven',
    'jaeul-road': 'broken-quarry',
    'jaeul': 'stonewarm',
    'jaeul-sluice': 'crystal-cut',
}
THUMBNAIL_EXTENSION = '.png'
THUMBNAIL_SIZE = 256
THUMBNAIL_FIELDS = {'managementId', 'version', 'path', 'sha256', 'width', 'height'}
THUMBNAIL_IDENTITY_FIELDS = ('managementId', 'version', 'sha256')


def _display_position(map_id: str, node: dict) -> tuple[int, int]:
    """좌표의 정수 여부와 썸네일 소유 맵을 확인한다. 좌표 중복은 전체 목록에서 검사한다."""
    permitted = {THUMBNAIL_ID_PREFIX + map_id}
    if map_id in SHARED_THUMBNAILS:
        permitted.add(THUMBNAIL_ID_PREFIX + SHARED_THUMBNAILS[map_id])
    if (
        not isinstance(node, dict)
        or set(node) != {'column', 'row', THUMBNAIL_ID}
        or type(node['column']) is not int
        or type(node['row']) is not int
        or not isinstance(node[THUMBNAIL_ID], str)
        or node[THUMBNAIL_ID] not in permitted
    ):
        raise ValueError('월드맵 표시 항목 형식 오류: ' + map_id)
    return node['column'], node['row']


def _resolve_thumbnail(map_id: str, thumbnail_id: str, record: dict, root, assets):
    """표시 원본과 목록이 가리키는 이미지가 등록된 버전·해시와 일치해야 허용한다."""
    if (
        not isinstance(record, dict)
        or set(record) != THUMBNAIL_FIELDS
        or record['managementId'] != thumbnail_id
        or type(record['width']) is not int
        or type(record['height']) is not int
        or record['width'] != THUMBNAIL_SIZE
        or record['height'] != THUMBNAIL_SIZE
    ):
        raise ValueError('월드맵 썸네일 항목 오류: ' + map_id)

    path, provenance = resolve_registered_asset(record['path'], root, assets, THUMBNAIL_DIRECTORY)
    if path.suffix != THUMBNAIL_EXTENSION or any(
        record[field] != provenance[field] for field in THUMBNAIL_IDENTITY_FIELDS
    ):
        raise ValueError('월드맵 썸네일 등록 계약 불일치: ' + map_id)
    return path, provenance


def validate_thumbnail_ids(owner_ids, thumbnails: dict) -> None:
    """공유를 해석한 뒤 실제로 쓰는 원본의 누락과 미사용 항목을 함께 보고한다."""
    expected = set(owner_ids)
    missing = sorted(expected - thumbnails.keys())
    extra = sorted(thumbnails.keys() - expected, key=str)
    if missing or extra:
        raise ValueError(f'썸네일 목록과 월드맵이 참조하는 원본 목록이 다릅니다. 누락 {missing}, 미사용 {extra}')


def _thumbnail_owners(nodes, thumbnails):
    """전용 원본이 없다고 자동 대체하지 않는다. 공유 대상도 활성 맵의 전용 원본이어야 한다."""
    owners = {}
    positions = set()
    for map_id, node in nodes.items():
        position = _display_position(map_id, node)
        if position in positions:
            raise ValueError('월드맵 표시 좌표가 중복됩니다.')
        positions.add(position)
        owners[map_id] = node[THUMBNAIL_ID].removeprefix(THUMBNAIL_ID_PREFIX)
    for map_id, owner in owners.items():
        if owners.get(owner) != owner:
            raise ValueError(f'월드맵 썸네일 소유 맵 오류: {map_id} → {owner}')
    validate_thumbnail_ids(owners.values(), thumbnails)
    return owners


def load_world_review_catalog():
    """DB 설정과 무관하게 등록된 월드맵 원본을 일관되게 조회한다."""
    from workflow.common.map_asset_sources import open_registered_map_source_snapshot
    with open_registered_map_source_snapshot():
        return build_world_asset_catalog()


def build_world_asset_catalog():
    current_source_catalog = load_registered_tiles()
    current_assets_root,current_asset_records = current_source_catalog
    current_provenance_records = []
    current_city_identifiers,current_map_identifiers = load_review_map_identifiers(current_source_catalog)
    current_display_document = read_registered_map_data(WORLD_MAP_SOURCE,current_provenance_records,current_source_catalog)
    if set(current_display_document)!={'version','maps'} or type(current_display_document['version']) is not int or current_display_document['version']!=1 or not isinstance(current_display_document['maps'],dict) or set(current_display_document['maps'])!=set(current_map_identifiers):
        raise ValueError('월드맵 표시 원본과 실제 맵 목록이 다릅니다.')
    current_thumbnail_path,current_thumbnail_provenance = resolve_registered_asset(WORLD_THUMBNAIL_CATALOG_PATH,current_assets_root,current_asset_records,WORLD_ASSET_ROOT)
    current_thumbnail_document = yaml.load(current_thumbnail_path.read_text(),Loader=UniqueAssetYamlLoader)
    if not isinstance(current_thumbnail_document,dict) or set(current_thumbnail_document)!={'schema_version','maps'} or type(current_thumbnail_document['schema_version']) is not int or current_thumbnail_document['schema_version']!=1 or not isinstance(current_thumbnail_document['maps'],dict):
        raise ValueError('월드맵 썸네일 목록 형식 오류')
    thumbnail_owners = _thumbnail_owners(current_display_document['maps'], current_thumbnail_document['maps'])
    current_provenance_records.append(current_thumbnail_provenance)
    current_world_nodes = []
    for current_map_identifier in current_map_identifiers:
        current_display_node = current_display_document['maps'][current_map_identifier]
        current_thumbnail_record = current_thumbnail_document['maps'][thumbnail_owners[current_map_identifier]]
        current_image_path, current_image_provenance = _resolve_thumbnail(
            current_map_identifier, current_display_node[THUMBNAIL_ID], current_thumbnail_record,
            current_assets_root, current_asset_records,
        )
        current_provenance_records.append(current_image_provenance)
        current_name_record = read_registered_map_data('map_names/'+current_map_identifier+'.yaml',current_provenance_records,current_source_catalog)
        if set(current_name_record)!={'ko','en'} or any(not isinstance(current_name_value,str) or not current_name_value.strip() for current_name_value in current_name_record.values()):
            raise ValueError('월드맵 이름 형식 오류')
        current_safe_town = current_map_identifier in current_city_identifiers
        current_connection_source = read_registered_map_data(('city_layouts/' if current_safe_town else 'field_waypoints/')+current_map_identifier+'.yaml',current_provenance_records,current_source_catalog)
        current_world_nodes.append(dict(id=current_map_identifier,name=current_name_record['ko'],nameTranslations=current_name_record,safeTown=current_safe_town,
            **current_display_node,connections=[{current_field_name:current_link_record[current_field_name] for current_field_name in (IDENTIFIER, TARGET, DIRECTION)} | ({TARGET_WAYPOINT: current_link_record[TARGET_WAYPOINT]} if TARGET_WAYPOINT in current_link_record else {}) for current_link_record in current_connection_source[CONNECTIONS]],
            thumbnail=dict(current_thumbnail_record,url='/management/map-assets/thumbnails/'+current_image_path.name+'?v='+current_thumbnail_record['sha256'])))
    current_world_lookup = {node[IDENTIFIER]: node for node in current_world_nodes}
    for node in current_world_nodes:
        _resolve_links(node, current_world_lookup)
    current_reachable_maps = {current_world_nodes[0][IDENTIFIER]};current_pending_maps = list(current_reachable_maps)
    for current_map_identifier in current_pending_maps:
        for current_world_link in current_world_lookup[current_map_identifier][CONNECTIONS]:
            if current_world_link[TARGET] not in current_reachable_maps:
                current_reachable_maps.add(current_world_link[TARGET]);current_pending_maps.append(current_world_link[TARGET])
    if current_reachable_maps!=set(current_world_lookup): raise ValueError('월드맵에 고립된 맵이 있습니다.')
    return dict(version=3,maps=current_world_nodes,provenance=current_provenance_records)


def _resolve_links(node: dict, nodes: dict[str, dict]) -> None:
    """검수용 사본에서 상대 관문 ID를 채운다. 오류가 나면 호출부는 전체 사본을 폐기한다."""
    seen_targets = set()
    seen_waypoints = set()
    for link in node[CONNECTIONS]:
        target = link[TARGET]
        direction = link[DIRECTION]
        if (target not in nodes or direction not in COMPASS
                or target in seen_targets or link[IDENTIFIER] in seen_waypoints):
            raise ValueError('월드맵 연결 대상·방향·중복 오류')
        seen_targets.add(target)
        seen_waypoints.add(link[IDENTIFIER])

        destination = nodes[target]
        reverse = [gate for gate in destination[CONNECTIONS]
                   if gate[TARGET] == node[IDENTIFIER] and gate[DIRECTION] == OPPOSITE_DIRECTION[direction]]
        if len(reverse) != 1:
            raise ValueError('월드맵 상대 웨이포인트 누락·중복')
        reverse_id = reverse[0][IDENTIFIER]
        if TARGET_WAYPOINT in link and link[TARGET_WAYPOINT] != reverse_id:
            raise ValueError('월드맵 상대 웨이포인트 불일치')
        link[TARGET_WAYPOINT] = reverse_id
        if not matches_direction(node, destination, direction):
            raise ValueError('월드맵 표시 좌표와 이동 방향이 다릅니다.')
