"""에셋 원본을 직접 읽는 맵 검수 UI와 연결 정보를 게시한다."""
import re
from workflow.common.asset_contract import RETIRED_LIFECYCLE_STATUS
from workflow.common.actor_ledger import read_asset_bytes
from pathlib import Path
import hashlib
import json
import shutil
import yaml
from PIL import Image
from workflow.common.review_asset_publication import publish_review_image_asset
from workflow.common.generation_records import write_record_atomically
from workflow.common.map_tile_assets import UniqueAssetYamlLoader, resolve_registered_asset, load_registered_tiles, resolve_registered_tile, resolve_registered_sprite, validate_registered_tile_inventory

WORKFLOW_ROOT_DIRECTORY=Path(__file__).resolve().parents[1]
GAME_TILE_SOURCE_SIZE=256
GROUND_TILE_SOURCE_SIZE=128
DECAL_CATEGORY = 'decal'
MAP_FILE_PREFIX = '/management/map-assets/files/'
BACKGROUND_DIRECTORY = 'assets/backgrounds'
MAP_BACKDROP = BACKGROUND_DIRECTORY + '/meadow-backdrop-v1.webp'
BACKDROP_PUBLIC_NAME = 'map-backdrop'
GROUND_TILE_PREFIX = 'assets/tiles/terrain/'
ROAD_TILE_PREFIX = GROUND_TILE_PREFIX + 'road/'
WAYPOINT_GUIDE_ID = 'image.effects.waypoint-guide.loop'
TERRAIN_EFFECT_PREFIX = 'assets/sprites/effects/terrain/'
TERRAIN_EFFECT_SHEETS = {
    'firefly-swarm': 'firefly-swarm-sheet-v1.png',
    'moth-swarm': 'moth-swarm-sheet-v1.png',
    'lake-fog': 'lake-fog-loop-sheet-v1.png',
}


def expected_texture_size(asset, category, original_size):
    """데칼은 원본 비율과 크기를 유지한다. 나머지 타일은 용도별 정사각형 규격을 적용한다."""
    if category == DECAL_CATEGORY:
        return original_size
    side = GROUND_TILE_SOURCE_SIZE if asset.startswith(GROUND_TILE_PREFIX) else GAME_TILE_SOURCE_SIZE
    return [side, side]


def load_town_block_height():
    from workflow.common.game_render_metrics import load_game_render_metrics
    return load_game_render_metrics()['wallHeight']


def load_current_texture_records(validate_complete_inventory=True):
    """검수 타일 목록과 해시를 요청 시 원본에서 읽는다."""
    source_asset_directory=WORKFLOW_ROOT_DIRECTORY/'gui/ui/map/config'
    tile_catalog_record=yaml.safe_load((source_asset_directory/'tile-catalog.yaml').read_text())
    if tile_catalog_record.get('source_tile_size')!=GAME_TILE_SOURCE_SIZE:
        raise ValueError(f'게임 타일 원본 크기는 {GAME_TILE_SOURCE_SIZE}px여야 합니다.')
    if tile_catalog_record.get('ground_source_tile_size')!=GROUND_TILE_SOURCE_SIZE:
        raise ValueError(f'바닥 타일 원본 크기는 {GROUND_TILE_SOURCE_SIZE}px여야 합니다.')
    asset_repository_path, registered_tile_records = load_registered_tiles()
    if validate_complete_inventory:
        validate_registered_tile_inventory(asset_repository_path, registered_tile_records)
    if not isinstance(tile_catalog_record.get('tiles'),list):
        raise ValueError('맵 타일 카탈로그 항목 형식 오류')
    exported_texture_records={}
    for current_tile_record in tile_catalog_record['tiles']:
        if not isinstance(current_tile_record,dict) or set(current_tile_record)!={'id','category','asset'} or not all(isinstance(current_tile_record[current_field_name],str) and current_tile_record[current_field_name] for current_field_name in ('id','category','asset')):
            raise ValueError('맵 타일 카탈로그 항목 오류')
        if current_tile_record['id'] in exported_texture_records:
            raise ValueError('맵 타일 카탈로그 ID 중복: '+current_tile_record['id'])
        texture_source_path, tile_provenance_record = resolve_registered_tile(current_tile_record['asset'], asset_repository_path, registered_tile_records)
        with Image.open(texture_source_path) as source_texture_image:
            source_image_size=list(source_texture_image.size)
        asset = current_tile_record['asset']
        expected_size = expected_texture_size(asset, current_tile_record['category'], source_image_size)
        warning = None
        if source_image_size != expected_size:
            warning = (f'정규화 필요: 현재 {source_image_size[0]}×{source_image_size[1]}px, '
                       f'기준 {expected_size[0]}×{expected_size[1]}px')
        exported_texture_records[current_tile_record['id']] = {
            **tile_provenance_record,
            'tileCategory': current_tile_record['category'],
            'path': MAP_FILE_PREFIX + asset + '?v=' + tile_provenance_record['sha256'],
            'source': asset,
            'sha256': hashlib.sha256(texture_source_path.read_bytes()).hexdigest(),
            'source_size': source_image_size,
            'expected_source_size': expected_size,
            'normalization_warning': warning,
        }
    from workflow.maintenance.sync_billboard_catalog import load_billboard_catalog
    current_billboard_catalog=load_billboard_catalog(asset_repository_path)
    current_billboard_categories={}
    billboard_keys = {}
    for current_billboard_record in current_billboard_catalog['billboards']:
        current_billboard_identifier=current_billboard_record['asset_ref']['management_id']
        current_family_record=current_billboard_catalog['families'][current_billboard_record['family']]
        current_review_category=current_family_record['review_category']
        if current_review_category not in {'vegetation','herbaceous','large-trees','rocks-minerals','props'}:
            raise ValueError('알 수 없는 빌보드 검수 분류: '+str(current_review_category))
        current_billboard_categories[current_billboard_identifier]=current_review_category
        billboard_keys[current_billboard_identifier, current_billboard_record['asset_ref']['version']] = current_billboard_record['texture_key']
    # 지형지물은 타일 정규화 없이 승인된 투명 원본을 사용한다.
    for current_asset_path, current_asset_record in registered_tile_records.items():
        if current_asset_record.get('source', {}).get('lifecycle_status') == RETIRED_LIFECYCLE_STATUS:
            continue
        if (not current_asset_record.get('managementId', '').startswith('image.scenery.')
                and current_asset_record.get('managementId') != WAYPOINT_GUIDE_ID
                and current_asset_record.get('managementId') not in current_billboard_categories):
            continue
        current_billboard_id = current_asset_record['managementId']
        if (current_billboard_id in current_billboard_categories
                and (current_billboard_id, current_asset_record['version']) not in billboard_keys):
            continue
        current_sprite_path, current_sprite_provenance = resolve_registered_sprite(current_asset_path, (asset_repository_path, registered_tile_records))
        # Immutable versions use the file digest as their basename.
        current_texture_identifier = billboard_keys.get(
            (current_asset_record['managementId'], current_asset_record['version']), Path(current_asset_path).stem)
        if current_texture_identifier in exported_texture_records:
            raise ValueError('지형지물 텍스처 ID 중복: '+current_texture_identifier)
        with Image.open(current_sprite_path) as current_sprite_image:
            current_sprite_size = list(current_sprite_image.size)
        if current_asset_path.startswith('assets/sprites/effects/'):
            image_url = MAP_FILE_PREFIX + current_asset_path
        elif current_asset_path.startswith('assets/billboards/'):
            image_url = '/management/map-assets/billboards/' + current_asset_path.removeprefix('assets/billboards/')
        else:
            image_url = '/management/map-assets/structures/' + current_sprite_path.name
        exported_texture_records[current_texture_identifier] = {**current_sprite_provenance,
            'path':image_url+'?v='+current_sprite_provenance['sha256'],
            'source':current_asset_path, 'source_size':current_sprite_size,
            'billboard_category':current_billboard_categories.get(current_asset_record['managementId']),
            'expected_source_size':current_sprite_size, 'normalization_warning':None}
    registered_road_tile_paths={
        current_asset_path
        for current_asset_path in registered_tile_records
        if current_asset_path.startswith(ROAD_TILE_PREFIX) and Path(current_asset_path).suffix.lower() in {'.png','.webp','.jpg','.jpeg'}
        and registered_tile_records[current_asset_path].get('source', {}).get('lifecycle_status') != RETIRED_LIFECYCLE_STATUS
    }
    catalog_road_tile_paths={
        current_texture_record['source']
        for current_texture_record in exported_texture_records.values()
        if current_texture_record['source'].startswith(ROAD_TILE_PREFIX)
    }
    missing_catalog_road_tile_paths=sorted(registered_road_tile_paths-catalog_road_tile_paths)
    if missing_catalog_road_tile_paths:
        raise ValueError('워크플로 타일 목록에 누락된 등록 도로 타일: '+', '.join(missing_catalog_road_tile_paths))
    return exported_texture_records


WARD_TOWER_CATALOG = 'assets/ui/ward-towers.yaml'
WARD_TOWER_DIRECTORY = 'assets/buildings'
WARD_TOWER_VISUAL_FIELDS = ('anchorX', 'anchorY', 'displayWidthAdjustment', 'displayHeightAdjustment')


def build_managed_tower_visuals(texture_output_directory):
    """관리 도시가 지정된 필드끼리 한 장의 등록 이미지를 공유한다."""
    current_asset_catalog = load_registered_tiles()
    current_catalog_path, _ = resolve_registered_asset(WARD_TOWER_CATALOG, *current_asset_catalog, 'assets/ui')
    current_tower_catalog = yaml.load(current_catalog_path.read_text(), Loader=UniqueAssetYamlLoader)
    current_tower_styles = current_tower_catalog['styles']
    current_management_cities = current_tower_catalog['maps']
    if current_tower_catalog['schema_version'] != 1 or not set(current_management_cities.values()) <= current_tower_styles.keys():
        raise ValueError('관리 도시 결계탑 설정 오류')
    managed_tower_visuals = {}
    for current_city_id, current_tower_style in current_tower_styles.items():
        current_tower_key = f'tower-{current_city_id}'
        if not re.fullmatch(r'[a-z][a-z0-9-]*', current_city_id) or current_tower_style['path'] != f'{WARD_TOWER_DIRECTORY}/ward-{current_tower_key}-main.png':
            raise ValueError('결계탑 관리 도시와 이미지 경로 불일치')
        current_source_path, current_source_provenance = resolve_registered_sprite(current_tower_style['path'], current_asset_catalog)
        current_output_path = texture_output_directory / current_source_path.name
        shutil.copy2(current_source_path, current_output_path)
        with Image.open(current_source_path) as current_source_image:
            current_source_size = list(current_source_image.size)
        managed_tower_visuals[current_tower_key] = {
            'image': 'textures/' + current_output_path.name + '?v=' + current_source_provenance['sha256'],
            'name': current_city_id + ' 결계탑', 'sourceSize': current_source_size, 'provenance': current_source_provenance,
            'fields': [field_map_id for field_map_id, managing_city_id in current_management_cities.items() if managing_city_id == current_city_id],
            'properties': {visual_field_name: current_tower_style[visual_field_name] for visual_field_name in WARD_TOWER_VISUAL_FIELDS},
        }
    return managed_tower_visuals


def build_field_safe_visual_records(texture_output_directory):
    """필드맵 검수에서 게임과 같은 결계탑·외곽 오러를 그릴 수 있게 등록 원본을 게시한다."""
    safe_tower_source_path, safe_tower_provenance = resolve_registered_sprite('assets/buildings/ward-tower-v1.png')
    safe_aura_source_path, safe_aura_provenance = resolve_registered_sprite('assets/sprites/effects/safe-barrier/safe-barrier-aura-loop-v1-source.png')
    safe_tower_output_path = texture_output_directory/'review-safe-tower.png'
    safe_aura_output_path = texture_output_directory/'review-safe-barrier-aura.png'
    shutil.copy2(safe_tower_source_path,safe_tower_output_path)
    shutil.copy2(safe_aura_source_path,safe_aura_output_path)
    with Image.open(safe_tower_source_path) as safe_tower_image, Image.open(safe_aura_source_path) as safe_aura_image:
        safe_tower_size=list(safe_tower_image.size)
        safe_aura_size=list(safe_aura_image.size)
    current_visual_records = {
        **build_managed_tower_visuals(texture_output_directory),
        'tower':{'image':'textures/'+safe_tower_output_path.name+'?v='+safe_tower_provenance['sha256'],'sourceSize':safe_tower_size,'provenance':safe_tower_provenance},
        'aura':{'image':'textures/'+safe_aura_output_path.name+'?v='+safe_aura_provenance['sha256'],'sourceSize':safe_aura_size,'provenance':safe_aura_provenance},
    }
    for current_glow_name,current_glow_kind in [('core','core-cyan'),('mushroom-single','mushroom-single'),('mushroom-cluster','mushroom-cluster'),('mushroom-group','mushroom-group'),('halo','halo-lime'),('spore','spore-amber')]:
        current_source_path,current_source_provenance=resolve_registered_sprite('assets/sprites/effects/terrain/glow-'+current_glow_kind+'-sheet-v1.png')
        current_output_path=texture_output_directory/current_source_path.name
        shutil.copy2(current_source_path,current_output_path)
        with Image.open(current_source_path) as current_source_image:
            current_source_size=list(current_source_image.size)
        current_visual_records['terrain-glow-'+current_glow_name]={'name':'발광 시트 '+current_glow_name,'image':'textures/'+current_output_path.name+'?v='+current_source_provenance['sha256'],'sourceSize':current_source_size,'provenance':current_source_provenance}
    for current_swarm_name, filename in TERRAIN_EFFECT_SHEETS.items():
        current_source_path, current_source_provenance = resolve_registered_sprite(TERRAIN_EFFECT_PREFIX + filename)
        current_output_path=texture_output_directory/current_source_path.name
        shutil.copy2(current_source_path,current_output_path)
        current_visual_records['terrain-'+current_swarm_name]={'name':current_swarm_name,'image':'textures/'+current_output_path.name+'?v='+current_source_provenance['sha256'],'sourceSize':[1774,887],'provenance':current_source_provenance}
    return current_visual_records



def build_block_map_review(output_directory_path):
    output_directory_path=Path(output_directory_path).resolve()
    if not output_directory_path.is_relative_to(WORKFLOW_ROOT_DIRECTORY/'.tmp'):
        raise ValueError('검수 출력은 .tmp 하위여야 합니다.')
    source_asset_directory=WORKFLOW_ROOT_DIRECTORY/'gui/ui/map/config'
    validate_registered_tile_inventory()
    town_block_height=load_town_block_height()
    current_material_record=yaml.safe_load((WORKFLOW_ROOT_DIRECTORY/'gui/ui/map/config/materials.yaml').read_text())
    output_directory_path.mkdir(parents=True,exist_ok=True)
    texture_output_directory=output_directory_path/'textures'
    texture_output_directory.mkdir(exist_ok=True)
    (output_directory_path/'field-safe-visuals.json').write_text(json.dumps(build_field_safe_visual_records(texture_output_directory),ensure_ascii=False))
    from workflow.common.map_asset_sources import load_review_map_menu
    exported_map_records=load_review_map_menu(include_story_fields=True)
    if not exported_map_records:
        raise ValueError('검수할 도시맵이 없습니다.')
    (output_directory_path/'block-map-index.json').write_text(json.dumps(exported_map_records,ensure_ascii=False))
    backdrop, _ = resolve_registered_asset(MAP_BACKDROP, *load_registered_tiles(), BACKGROUND_DIRECTORY)
    published = publish_review_image_asset(backdrop, texture_output_directory, BACKDROP_PUBLIC_NAME)
    profile = {'blockHeight': town_block_height, 'backdrop': published.relative_to(output_directory_path).as_posix()}
    (output_directory_path/'block-render-profile.json').write_text(json.dumps(profile))
    (output_directory_path/'block-materials.json').write_text(json.dumps(current_material_record['materials']))
    # 등록 원본을 직접 제공하며 이미지 사본을 만들지 않는다.
    exported_texture_records=load_current_texture_records(validate_complete_inventory=True)
    (output_directory_path/'block-textures.json').write_text(json.dumps(exported_texture_records))
    from workflow.common.game_render_metrics import load_game_render_metrics
    game_render_metrics=load_game_render_metrics()
    (output_directory_path/'game-render-metrics.json').write_text(json.dumps(game_render_metrics))
    character_metadata_path,character_metadata_provenance=resolve_registered_sprite('assets/characters/garam/animations/light-leather/idle/idle-26frames-v1.animation.json')
    from workflow.common.actor_ledger import read_actor_source
    character_metadata_record=json.loads(read_asset_bytes(character_metadata_path))
    character_source_record,current_source_hash,_=read_actor_source(character_metadata_path)
    character_source_provenance={'path':'ledger/actors/player-garam.yaml','sourceSha256':current_source_hash}
    # 시트 편집으로 방향과 프레임 ID가 바뀌어도 신장을 측정한 자세를 표시한다.
    reference_frame_identifier=character_source_record.get('bodyReference',{}).get('frameId')
    if not isinstance(reference_frame_identifier,str) or not reference_frame_identifier:
        raise ValueError(f'맵 검수 캐릭터의 bodyReference.frameId 누락: {character_metadata_path}')
    matching_reference_frames=[current_frame_record for current_frame_record in character_metadata_record['frames']
                               if current_frame_record['frameId']==reference_frame_identifier]
    if len(matching_reference_frames)!=1:
        raise ValueError(f'맵 검수 캐릭터 기준 프레임 {reference_frame_identifier} 일치 {len(matching_reference_frames)}개: {character_metadata_path}')
    character_frame_record=matching_reference_frames[0]
    character_image_path,character_image_provenance=resolve_registered_sprite('assets/characters/garam/animations/light-leather/idle/idle-26frames-v1.png')
    current_character_image_path=publish_review_image_asset(character_image_path,texture_output_directory,'review-character')
    walk_prefix='assets/characters/garam/animations/light-leather/walk/walk-v1'
    walk_sheet,walk_sheet_origin=resolve_registered_sprite(walk_prefix+'.png')
    walk_meta,walk_meta_origin=resolve_registered_sprite(walk_prefix+'.animation.json')
    walk_frames=json.loads(read_asset_bytes(walk_meta))
    walk_image=publish_review_image_asset(walk_sheet,texture_output_directory,'review-walk')
    write_record_atomically(output_directory_path/'review-walk.json',{
        'image':'textures/'+walk_image.name,'frames':walk_frames['frames'],'fps':walk_frames['fps'],
        'provenance':{'image':walk_sheet_origin,'animation':walk_meta_origin}})
    write_record_atomically(output_directory_path/'review-character.json',{'image':'textures/'+current_character_image_path.name,'frame':character_frame_record,'bodyHeight':character_source_record['referenceBodyHeight'],'displayHeight':game_render_metrics['characterHeight'],'source':'assets/characters/garam/animations/light-leather/idle','provenance':{'image':character_image_provenance,'animation':character_metadata_provenance,'metadata':character_source_provenance}})
    source_ui_directory=WORKFLOW_ROOT_DIRECTORY/'gui/ui/map'
    shutil.copy2(source_ui_directory/'block-map-review.html',output_directory_path/'map-review.html')
    # 배포 manifest가 소비 버전의 유일한 원본이며 게시 URL에는 버전을 유지한다.
    field_renderer_directory=source_ui_directory/'vendor/field-renderer'
    if not (field_renderer_directory/'field-renderer.mjs').is_file():
        raise FileNotFoundError('렌더러 번들이 없습니다. 프론트엔드에서 build:field-renderer 후 workflow/install_field_renderer.py --source <배포 경로>로 설치하세요.')
    field_renderer_manifest=yaml.safe_load((field_renderer_directory/'manifest.yaml').read_text())
    field_renderer_vendor_version=field_renderer_manifest['version']
    if not isinstance(field_renderer_vendor_version,str) or not re.fullmatch(r'\d+\.\d+\.\d+',field_renderer_vendor_version):
        raise ValueError('필드 렌더러 배포 버전 오류')
    from workflow.renderer_release import validate_manifest
    validate_manifest('field', field_renderer_manifest)
    for renderer_file_name,renderer_file_hash in field_renderer_manifest['files'].items():
        if hashlib.sha256((field_renderer_directory/renderer_file_name).read_bytes()).hexdigest()!=renderer_file_hash:
            raise ValueError('필드 렌더러 배포본 해시 불일치: '+renderer_file_name)
    for current_script_name in ('block-map-review.js','map-brush-controls.js','source-size-preview.js','field-map-renderer.js','field-map-view.js','field-layer-capture.mjs','field-occlusion.mjs'):
        current_script_source=(source_ui_directory/current_script_name).read_text()
        (output_directory_path/current_script_name).write_text(current_script_source.replace('__FIELD_RENDERER_VERSION__',field_renderer_vendor_version))
    shutil.copytree(field_renderer_directory,output_directory_path/'vendor/field-renderer'/field_renderer_vendor_version,dirs_exist_ok=True)
    return output_directory_path


def build_registered_map_review(map_identifier_value, current_validate_placement=True):
    from workflow.common.map_asset_sources import load_registered_map_review
    current_map_record = load_registered_map_review(map_identifier_value, include_story_fields=True)
    current_safe_town=current_map_record.get('safeTown')
    if type(current_safe_town) is not bool:raise ValueError('검수 맵의 도시 구분이 올바르지 않습니다.')
    if current_validate_placement and not current_safe_town:
        from workflow.domains.map_assets.placement import validate_scenery_object_collisions, validate_registered_scenery_images
        validate_scenery_object_collisions(current_map_record.get('objects', []), current_map_record['spriteProperties'], current_map_record['elevations'])
        from workflow.common.game_render_metrics import load_adopted_render_options
        current_render_options = load_adopted_render_options()
        current_billboard_scale = current_render_options['billboardScale']
        current_tile_width = current_render_options['tileWidth']
        current_tile_height = current_render_options['tileHeight']
        validate_registered_scenery_images(current_map_record.get('objects', []), current_map_record['spriteProperties'], current_tile_width, current_tile_height, current_map_record['elevations'], current_billboard_scale, current_map_record.get('imageManifest'))
    current_map_record['reviewLabel'] = '도시맵 검수' if current_safe_town else '필드맵 검수'
    return current_map_record
