"""게임과 같은 경비센터 표시 설정·등록 이미지를 검수 화면에 연결한다."""
import math
import re
import yaml
from workflow.common.map_tile_assets import resolve_registered_asset, UniqueAssetYamlLoader


GUARD_ID = re.compile(r'[a-z][a-z0-9-]*')
GUARD_DIRECTORY = 'assets/buildings'
SHARED_GUARD_PATHS = {
    'wood': 'assets/buildings/guard-center-wood-v1.png',
    'red-tile': 'assets/buildings/guard-center-red-tile-v1.png',
    'teal': 'assets/buildings/guard-center-teal-v1.png',
}


def guard_center_path(style, cities):
    """전환 중인 공용 외형은 기존 경로를 유지하고 도시 전용 외형은 소유 도시 ID로 찾는다."""
    if not isinstance(style, str) or not GUARD_ID.fullmatch(style):
        raise ValueError('경비센터 외형 ID 오류')
    if style in SHARED_GUARD_PATHS:
        return SHARED_GUARD_PATHS[style]
    if cities.get(style) != style:
        raise ValueError('경비센터 소유 도시 오류')
    return f'{GUARD_DIRECTORY}/guard-center-{style}-main.png'


def load_guard_center_visuals(current_source_catalog):
    current_asset_root, current_asset_records = current_source_catalog
    current_catalog_path, current_catalog_provenance = resolve_registered_asset('assets/ui/guard-centers.yaml',current_asset_root,current_asset_records,'assets/ui')
    current_catalog_record = yaml.load(current_catalog_path.read_text(),Loader=UniqueAssetYamlLoader)
    if not isinstance(current_catalog_record,dict) or set(current_catalog_record)!={'schema_version','cities','styles'} or type(current_catalog_record['schema_version']) is not int or current_catalog_record['schema_version']!=1:
        raise ValueError('경비센터 카탈로그 형식 오류')
    if not isinstance(current_catalog_record['cities'],dict) or not current_catalog_record['cities'] or not isinstance(current_catalog_record['styles'],dict) or not current_catalog_record['styles']:
        raise ValueError('경비센터 외형 목록 오류')
    for current_style_name,current_style_record in current_catalog_record['styles'].items():
        expected_path = guard_center_path(current_style_name, current_catalog_record['cities'])
        if not isinstance(current_style_record,dict) or set(current_style_record)!={'path','anchorX','anchorY','displayWidth','offsetX','offsetY'} or current_style_record['path']!=expected_path:
            raise ValueError('경비센터 외형 필드 오류')
        for current_numeric_field in ('anchorX','anchorY','displayWidth','offsetX','offsetY'):
            if type(current_style_record[current_numeric_field]) not in (int,float) or not math.isfinite(current_style_record[current_numeric_field]):
                raise ValueError('경비센터 표시 수치 오류')
        if current_style_record['displayWidth']<=0 or not 0<=current_style_record['anchorX']<=1 or not 0<=current_style_record['anchorY']<=1:
            raise ValueError('경비센터 표시 범위 오류')
        _,current_image_provenance=resolve_registered_asset(current_style_record['path'],current_asset_root,current_asset_records,GUARD_DIRECTORY)
        current_style_record['provenance']=current_image_provenance
        current_style_record['image']='/management/map-assets/structures/'+current_style_record['path'].rsplit('/',1)[-1]
    for current_city_name,current_style_name in current_catalog_record['cities'].items():
        if not isinstance(current_city_name,str) or not GUARD_ID.fullmatch(current_city_name) or not isinstance(current_style_name,str) or current_style_name not in current_catalog_record['styles']:
            raise ValueError('경비센터 도시 외형 오류')
        if current_style_name not in SHARED_GUARD_PATHS and current_style_name != current_city_name:
            raise ValueError('경비센터 소유 도시 오류')
    return current_catalog_record,current_catalog_provenance
