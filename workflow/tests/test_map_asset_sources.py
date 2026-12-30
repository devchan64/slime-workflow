"""맵·타일 원본 직접 제공과 잘못된 경로 거절을 검증한다."""
import os
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import yaml
from workflow.common.map_asset_sources import load_review_map_identifiers, normalize_field_surface_data, load_registered_map_review
from workflow.build_block_map_review import build_block_map_review
from workflow.build_block_map_review import load_current_texture_records
from workflow.common.map_tile_assets import registry_read_scope, load_registered_tiles
from workflow.common.map_asset_http import read_map_asset_response

WORKFLOW_REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
MAP_ROOT = WORKFLOW_REPOSITORY_ROOT.parent / 'slime-assets/assets/maps'
WORLD_MAP = MAP_ROOT / 'world-map.yaml'
CITY_LAYOUTS = MAP_ROOT / 'city_layouts'
FIELD_WAYPOINTS = MAP_ROOT / 'field_waypoints'
INDEX_FILE = 'index.yaml'


def allow_extended_map_regression(current_test_function):
    """여러 실제 맵을 순회하는 검사는 개별 제한을 5분으로 둔다."""
    current_test_function.regression_timeout_seconds=300
    return current_test_function


class MapAssetSourceTests(unittest.TestCase):
    @patch('workflow.domains.map_assets.source_consistency.inspect_hermes_map_sources')
    def test_review_reports_bounded_mismatch_without_rechecking(self, inspect_sources):
        from workflow.common.map_asset_sources import require_matching_map_sources

        inspect_sources.return_value = dict(status='mismatch', mismatched_files=23,
                                           mismatched_paths=['first.yaml', 'second.yaml', 'third.yaml', 'fourth.yaml'])
        with self.assertRaisesRegex(ValueError, '불일치 23건.*first.yaml.*third.yaml') as error:
            require_matching_map_sources(MAP_ROOT, WORLD_MAP, '조회 차단')
        self.assertNotIn('fourth.yaml', str(error.exception))
        inspect_sources.assert_called_once_with(MAP_ROOT, WORLD_MAP)

    @patch('workflow.domains.map_assets.source_consistency.inspect_hermes_map_sources')
    def test_review_rejects_unavailable_sources_without_claiming_mismatch(self, inspect_sources):
        from workflow.common.map_asset_sources import require_matching_map_sources

        inspect_sources.return_value = dict(status='unavailable')
        with self.assertRaisesRegex(ValueError, '^조회 차단$'):
            require_matching_map_sources(MAP_ROOT, WORLD_MAP, '조회 차단')
        inspect_sources.return_value = dict(status='matched')
        require_matching_map_sources(MAP_ROOT, WORLD_MAP, '조회 차단')


    def test_battlefield_proxy_does_not_send_asset_credentials_to_game_service(self):
        from workflow.common.map_asset_http import read_map_asset_response
        with patch.dict(os.environ, {'SLIME_CONTENT_SERVICE_ORIGIN':'http://127.0.0.1:8791',
                                    'SLIME_CONTENT_SERVICE_SECRET_FILE':'/test/asset-secret',
                                    'SLIME_CONTENT_CONFIG_FILE':'/test/missing-config'}, clear=True), \
             patch('workflow.domains.map_assets.database_client.execute_content_api_request') as current_request:
            with self.assertRaisesRegex(ValueError, '게임 콘텐츠 API'):
                read_map_asset_response('/management/map-assets/battlefields/broken-quarry')
            current_request.assert_not_called()

    def test_battlefield_proxy_reads_game_connection_without_gui_restart(self):
        from workflow.common.map_asset_http import read_map_asset_response
        with TemporaryDirectory() as current_directory_name:
            current_root = Path(current_directory_name)
            current_secret = current_root/'game-secret'
            current_secret.write_text('test-secret')
            current_configuration = current_root/'connection.yaml'
            current_configuration.write_text(yaml.safe_dump({'serviceOrigin':'http://127.0.0.1:8791',
                'assetRoot':current_directory_name, 'gatewayOrigin':'http://127.0.0.1:8771',
                'gameServiceOrigin':'http://127.0.0.1:18083', 'gameSecretFile':str(current_secret)}))
            current_result = {'mapId':'broken-quarry','source':'runtime-catalog','fields':[{'id':'field'}]}
            with patch.dict(os.environ, {'SLIME_CONTENT_CONFIG_FILE':str(current_configuration)}, clear=True), \
                 patch('workflow.domains.map_assets.database_client.execute_content_api_request', return_value=current_result) as current_request:
                current_bytes,_ = read_map_asset_response('/management/map-assets/battlefields/broken-quarry')
                self.assertEqual(json.loads(current_bytes), current_result)
                self.assertEqual(current_request.call_args.kwargs['current_service_origin_override'], 'http://127.0.0.1:18083')
                self.assertEqual(current_request.call_args.kwargs['current_service_secret_override'], str(current_secret))

    def test_battlefield_proxy_reports_game_service_disconnect(self):
        from workflow.common.map_asset_http import read_map_asset_response
        with patch.dict(os.environ, {'SLIME_GAME_CONTENT_ORIGIN':'http://127.0.0.1:18083',
                                    'SLIME_GAME_CONTENT_SECRET_FILE':'/test/game-content-secret'}), \
             patch('workflow.domains.map_assets.database_client.execute_content_api_request', side_effect=RuntimeError('connection refused')):
            with self.assertRaisesRegex(ValueError, '게임 콘텐츠 API에 연결할 수 없습니다'):
                read_map_asset_response('/management/map-assets/battlefields/broken-quarry')

    def test_unassigned_battlefield_proxy_uses_separate_catalog(self):
        current_reply = {'mapId':'unassigned', 'source':'runtime-catalog', 'fields':[{'id':'desert-basic-1'}]}
        with patch.dict(os.environ, {'SLIME_GAME_CONTENT_ORIGIN':'http://127.0.0.1:18083',
                                    'SLIME_GAME_CONTENT_SECRET_FILE':'/test/game-content-secret'}), \
             patch('workflow.domains.map_assets.database_client.execute_content_api_request', return_value=current_reply) as current_request:
            current_bytes,_ = read_map_asset_response('/management/map-assets/battlefields/unassigned')
            self.assertEqual(json.loads(current_bytes), current_reply)
            current_request.assert_called_once_with('GET', '/internal/v1/content/unassigned-battlefields',
                current_service_origin_override='http://127.0.0.1:18083', current_service_secret_override='/test/game-content-secret')

    def test_battlefield_proxy_preserves_runtime_source_and_rejects_wrong_map(self):
        from workflow.common.map_asset_http import read_map_asset_response
        current_reply = {'mapId':'broken-quarry', 'source':'runtime-catalog',
                         'fields':[{'id':'broken-quarry-field-3'}]}
        with patch.dict(os.environ, {'SLIME_GAME_CONTENT_ORIGIN':'http://127.0.0.1:18083',
                                    'SLIME_GAME_CONTENT_SECRET_FILE':'/test/game-content-secret'}), \
             patch('workflow.domains.map_assets.database_client.execute_content_api_request', return_value=current_reply) as current_request:
            current_bytes,current_media_type = read_map_asset_response('/management/map-assets/battlefields/broken-quarry')
            self.assertEqual(json.loads(current_bytes), current_reply)
            self.assertEqual(current_media_type, 'application/json; charset=utf-8')
            current_request.assert_called_once_with('GET', '/internal/v1/content/battlefields?map=broken-quarry',
                current_service_origin_override='http://127.0.0.1:18083', current_service_secret_override='/test/game-content-secret')
            with self.assertRaises(ValueError):
                read_map_asset_response('/management/map-assets/battlefields/../meadow')
            with self.assertRaises(ValueError):
                read_map_asset_response('/management/map-assets/battlefields/meadow')


    def test_database_review_uses_asset_data_without_database(self):
        with patch.dict(os.environ,{'SLIME_CONTENT_STORAGE':'database'}), patch(
                'workflow.domains.map_assets.database_client.execute_content_api_request',side_effect=AssertionError('DB 조회 금지')), patch(
                'workflow.common.map_asset_sources.build_registered_map_review',return_value={'id':'test-map','safeTown':True}):
            current_review_record=load_registered_map_review('test-map')
        self.assertEqual(current_review_record,{'id':'test-map','safeTown':True})

    def test_ground_decal_bounds_and_identifiers(self):
        from workflow.domains.map_assets.decals import validate_ground_decal_records
        current_valid_record = dict(id='hoof-test', textureKey='boar-hoof-pair-v1', position=dict(column=1, row=1), offsetX=0.5, offsetY=0.5, scale=0.7, rotation=45, opacity=0.8, order=0)
        validate_ground_decal_records([current_valid_record], 4, 4)
        for current_invalid_changes in ({'scale':1}, {'offsetX':0}, {'opacity':float('nan')}, {'position':dict(column=4,row=1)}, {'textureKey':'unknown'}):
            with self.subTest(changes=current_invalid_changes), self.assertRaises(ValueError):
                validate_ground_decal_records([{**current_valid_record, **current_invalid_changes}],4,4)
        with self.assertRaises(ValueError):
            validate_ground_decal_records([current_valid_record,current_valid_record],4,4)


    def test_decal_may_touch_but_not_cross_the_tile_boundary(self):
        from math import nextafter
        from workflow.domains.map_assets.decals import validate_ground_decal_records

        decal = dict(id='print', textureKey='boar-hoof-pair-v1', position=dict(column=0, row=0),
                     offsetX=0.25, offsetY=0.75, scale=0.5, rotation=0, opacity=1, order=0)
        validate_ground_decal_records([decal], 1, 1)
        for change in (dict(offsetX=nextafter(0.25, 0)), dict(offsetY=nextafter(0.75, 1)), dict(rotation=45)):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, '한 타일 안에'):
                validate_ground_decal_records([decal | change], 1, 1)

    def test_field_height_movement_contract(self):
        current_map_bytes,_ = read_map_asset_response('/management/map-assets/maps/meadow')
        current_map_record = json.loads(current_map_bytes)
        self.assertFalse(current_map_record['safeTown'])
        self.assertEqual(set(current_height for current_row in current_map_record['elevations'] for current_height in current_row),{0,1,2})
        self.assertEqual(current_map_record['terrainMovementVersion'],2)
        self.assertEqual(current_map_record['elevationTiles'],[])
        self.assertEqual(current_map_record['ramps'],[])

    def test_edge_billboard_obstacles_stay_inside_map(self):
        for current_map_identifier in ('dawn-overlook', 'dry-creek', 'old-orchard'):
            with self.subTest(map=current_map_identifier):
                current_map_record = load_registered_map_review(current_map_identifier)
                self.assertTrue(all(0 <= current_cell_record['column'] < current_map_record['columns'] and
                                    0 <= current_cell_record['row'] < current_map_record['rows']
                                    for current_cell_record in current_map_record['blocked']))

    def test_orchard_billboards_preserve_ground_codes_and_layer_contract(self):
        current_response_bytes, _ = read_map_asset_response('/management/map-assets/maps/old-orchard')
        current_map_record = json.loads(current_response_bytes)
        current_source_path = WORKFLOW_REPOSITORY_ROOT.parent/'slime-assets/assets/maps/field_tiles/old-orchard.yaml'
        current_source_record = yaml.safe_load(current_source_path.read_text())['data']
        self.assertEqual(current_map_record['terrainRows'], current_source_record['rows'])
        self.assertEqual(current_map_record['groundOverrides'], current_source_record['groundOverrides'])
        current_objects_by_identifier = {current_object_record['id']: current_object_record for current_object_record in current_map_record['objects']}
        self.assertEqual(set(current_objects_by_identifier), {current_object_record['id'] for current_object_record in current_source_record['objects']})
        for current_source_object in current_source_record['objects']:
            current_response_object = current_objects_by_identifier[current_source_object['id']]
            for current_property_name, current_property_value in current_source_object.items():
                self.assertEqual(current_response_object[current_property_name], current_property_value)
        self.assertEqual(current_map_record['terrainMovementVersion'], 2)

    @allow_extended_map_regression
    @registry_read_scope()
    def test_guard_center_images_match_registered_regions(self):
        current_city_identifiers,current_map_identifiers = load_review_map_identifiers()
        for current_map_identifier in current_map_identifiers:
            if current_map_identifier in current_city_identifiers: continue
            current_response_bytes,_ = read_map_asset_response('/management/map-assets/maps/'+current_map_identifier)
            current_map_record = json.loads(current_response_bytes)
            source = FIELD_WAYPOINTS / f'{current_map_identifier}.yaml'
            gates = yaml.safe_load(source.read_bytes())['data']['connections']
            self.assertCountEqual(
                [guard['cityId'] for guard in current_map_record['guardCenters']],
                [gate['target'] for gate in gates if gate['target'] in current_city_identifiers],
                current_map_identifier,
            )
            for current_guard_record in current_map_record['guardCenters']:
                current_image_bytes,current_content_type = read_map_asset_response(current_guard_record['image'])
                self.assertEqual(current_content_type,'image/png')
                self.assertEqual(hashlib.sha256(current_image_bytes).hexdigest(),current_guard_record['provenance']['sha256'])
                self.assertIn(current_guard_record['cityId'],current_city_identifiers)
                self.assertTrue(0<current_guard_record['renderPosition']['column']<current_map_record['columns']-1)
                self.assertTrue(0<current_guard_record['renderPosition']['row']<current_map_record['rows']-1)
                self.assertTrue(0<=current_guard_record['position']['column']<current_map_record['columns'])
                self.assertTrue(0<=current_guard_record['position']['row']<current_map_record['rows'])

    def test_invalid_height_grid_and_stair_are_rejected(self):
        for current_map_record in (
            dict(terrainMovementVersion=1,columns=2,rows=1,elevations=['00']),
            dict(terrainMovementVersion=2,columns=2,rows=1,elevations=['00'],ramps=[{}]),
            dict(columns=2,rows=1,elevations=['0x']),
            dict(columns=2,rows=1,elevations=['0']),
            dict(terrainMovementVersion=2,columns=2,rows=1,elevations=['00'],elevationTiles=[dict(kind='stairs',asset='stone-step-tile',cell=[1,0],lower=[0,0])]),
        ):
            with self.assertRaises(ValueError):
                normalize_field_surface_data(current_map_record)

    @allow_extended_map_regression
    def test_review_has_no_map_or_tile_copies(self):
        (WORKFLOW_REPOSITORY_ROOT / '.tmp').mkdir(exist_ok=True)
        with TemporaryDirectory(dir=WORKFLOW_REPOSITORY_ROOT/'.tmp') as temporary_output_path:
            current_output_path = build_block_map_review(Path(temporary_output_path))
            self.assertFalse((current_output_path/'block-map-dry-creek.json').exists())
            self.assertFalse((current_output_path/'textures/cactus.png').exists())
            current_texture_record = json.loads((current_output_path/'block-textures.json').read_text())['cactus']
            current_image_bytes,current_content_type = read_map_asset_response(current_texture_record['path'].split('?')[0])
            self.assertEqual(current_content_type,'image/png')
            self.assertEqual(hashlib.sha256(current_image_bytes).hexdigest(),current_texture_record['sha256'])
        current_map_bytes,_ = read_map_asset_response('/management/map-assets/maps/dry-creek')
        current_map_record = json.loads(current_map_bytes)
        current_source_path = WORKFLOW_REPOSITORY_ROOT.parent/'slime-assets/assets/maps/field_tiles/dry-creek.yaml'
        current_source_rows = yaml.safe_load(current_source_path.read_text())['data']['rows']
        self.assertEqual(current_map_record['terrainRows'], current_source_rows)
        self.assertTrue(all(record['source'].startswith('assets/maps/') for record in current_map_record['provenance']))

    def test_mist_lake_review_uses_registered_fog_alignment(self):
        record = load_registered_map_review('mist-lake')
        root, _ = load_registered_tiles()
        catalog = yaml.safe_load((root / 'assets/sprites/effects/catalog.yaml').read_bytes())
        fog = next(effect['alignment'] for effect in catalog['effects'] if effect['renderer'] == 'fog' and effect['alignment']['texture'] == 'fog')
        self.assertTrue(any(effect['kind'] == 'fog' for effect in record['terrainEffects']))
        self.assertEqual(record['effectProfiles']['fog'], fog)

    def test_versioned_billboard_url_serves_registered_image(self):
        textures = load_current_texture_records()
        versioned = [record for record in textures.values() if record['source'].startswith('assets/billboards/versions/')]
        self.assertTrue(versioned)
        for record in versioned:
            self.assertEqual(record['path'].split('?')[0], '/management/map-assets/' + record['source'].removeprefix('assets/'))
        record = versioned[0]
        image, media_type = read_map_asset_response(record['path'].split('?')[0])
        self.assertEqual(media_type, 'image/png')
        self.assertEqual(hashlib.sha256(image).hexdigest(), record['sha256'])

    def test_texture_metadata_is_loaded_on_every_request(self):
        with patch('workflow.build_block_map_review.load_current_texture_records', side_effect=[{'tile': {'sha256': 'before'}}, {'tile': {'sha256': 'after'}}]):
            first_response_bytes, _ = read_map_asset_response('/management/map-assets/textures')
            second_response_bytes, _ = read_map_asset_response('/management/map-assets/textures')
        self.assertEqual(json.loads(first_response_bytes)['tile']['sha256'], 'before')
        self.assertEqual(json.loads(second_response_bytes)['tile']['sha256'], 'after')

    def test_separate_map_requests_reuse_parsing_and_isolate_changes(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            path=root/'registry.yaml'
            asset=dict(managementId='unique-cache-test',version='v1',path='tile',sha256='a'*64,source={'n':1})
            text=yaml.safe_dump(dict(schema_version=1,assets=[asset]))
            path.write_text(text)
            with patch('workflow.common.map_tile_assets.RegistrationEdit.open',return_value=path), patch(
                'workflow.common.map_tile_assets.yaml.load',wraps=yaml.load
            ) as parse:
                with registry_read_scope():
                    load_registered_tiles(root)[1]['tile']['source']['n']=7
                with registry_read_scope():
                    self.assertEqual(load_registered_tiles(root)[1]['tile']['source']['n'],1)
                self.assertEqual(parse.call_count,1)
                path.write_text(text.replace('v1','v2'))
                with registry_read_scope():
                    self.assertEqual(load_registered_tiles(root)[1]['tile']['version'],'v2')
                self.assertEqual(parse.call_count,2)

    def test_image_request_copies_only_its_own_registry_entry(self):
        assets=[dict(managementId=key,version='v1',path=key,sha256='b'*64,source={'x':1})
                for key in ('ground','wall')]
        with TemporaryDirectory() as directory, registry_read_scope():
            root=Path(directory)
            path=root/'registry.yaml'
            path.write_text(yaml.safe_dump(dict(schema_version=1,assets=assets)))
            with patch('workflow.common.map_tile_assets.RegistrationEdit.open',return_value=path):
                _,records=load_registered_tiles(root,only_path='ground')
                self.assertEqual(list(records),['ground'])
                records['ground']['source']['x']=42
                self.assertEqual(load_registered_tiles(root,only_path='unknown')[1],{})
                self.assertEqual(load_registered_tiles(root)[1],{asset['path']:asset for asset in assets})

    def test_registry_scope_rechecks_content_and_isolates_mutations(self):
        with TemporaryDirectory() as directory, registry_read_scope():
            root = Path(directory)
            path = root / 'registration-fixture.yaml'
            asset = dict(managementId='a', version='v1', path='tile', sha256='a' * 64, source={'n': 1})
            text = yaml.safe_dump(dict(schema_version=1, assets=[asset]))
            path.write_text(text)
            with patch('workflow.common.map_tile_assets.RegistrationEdit.open', return_value=path), patch(
                'workflow.common.map_tile_assets.yaml.load', wraps=yaml.load
            ) as parse:
                load_registered_tiles(root)[1]['tile']['source']['n'] = 2
                self.assertEqual(load_registered_tiles(root)[1]['tile']['source']['n'], 1)
                self.assertEqual(parse.call_count, 1)
                path.write_text(text.replace('v1', 'v2'))
                self.assertEqual(load_registered_tiles(root)[1]['tile']['version'], 'v2')
                path.write_text(text + 'schema_version: 1\n')
                with self.assertRaisesRegex(ValueError, '중복'):
                    load_registered_tiles(root)

    def test_registered_road_tiles_are_all_listed_by_management_catalog(self):
        current_texture_records = load_current_texture_records()
        current_catalog_road_paths = {
            current_texture_record['source']
            for current_texture_record in current_texture_records.values()
            if current_texture_record['source'].startswith('assets/tiles/terrain/road/')
        }
        _, current_registered_records = load_registered_tiles()
        current_registered_road_paths = {
            current_asset_path
            for current_asset_path in current_registered_records
            if current_asset_path.startswith('assets/tiles/terrain/road/')
            and Path(current_asset_path).suffix.lower() in {'.png','.webp','.jpg','.jpeg'}
            and current_registered_records[current_asset_path].get('source', {}).get('lifecycle_status') != 'retired'
        }
        self.assertSetEqual(current_catalog_road_paths, current_registered_road_paths)

    def test_retired_scenery_is_excluded_before_path_resolution(self):
        current_asset_root,current_registered_records=load_registered_tiles()
        current_registered_records=dict(current_registered_records)
        current_registered_records['assets/retired/billboards/test-retired-v1.png']={
            'managementId':'image.scenery.test-retired-v1',
            'source':{'lifecycle_status':'retired'},
        }
        with patch('workflow.build_block_map_review.load_registered_tiles',return_value=(current_asset_root,current_registered_records)):
            current_texture_records=load_current_texture_records(validate_complete_inventory=False)
        self.assertNotIn('test-retired-v1',current_texture_records)
        self.assertFalse(any(r['source'].startswith('assets/retired/') for r in current_texture_records.values()))

    def test_invalid_source_paths_are_rejected(self):
        for current_request_path in ('/management/map-assets/maps/unknown','/management/map-assets/maps/../../config','/management/map-assets/files/assets/tiles/../../AGENTS.md','/management/map-assets/files/assets/maps/field_tiles/dry-creek.yaml'):
            with self.assertRaises(ValueError):
                read_map_asset_response(current_request_path)


    @allow_extended_map_regression
    @registry_read_scope()
    def test_all_runtime_maps_and_new_city_materials_share_original_hashes(self):
        current_city_identifiers,current_map_identifiers = load_review_map_identifiers()
        cities = [path.stem for path in CITY_LAYOUTS.glob('*.yaml') if path.name != INDEX_FILE]
        world = yaml.safe_load(WORLD_MAP.read_bytes())['data']['maps']
        self.assertCountEqual(current_city_identifiers, cities)
        self.assertCountEqual(current_map_identifiers, world.keys())
        current_asset_root = WORKFLOW_REPOSITORY_ROOT.parent/'slime-assets'
        current_map_lock = yaml.safe_load((WORKFLOW_REPOSITORY_ROOT.parent/'slime-server/map-data.lock.yaml').read_text())
        current_locked_hashes = {current_file_record['path']:current_file_record['sha256'] for current_file_record in current_map_lock['files']}
        for current_map_identifier in ('grainstead','saltford','windrow-road','granary-flats','mill-ridge','brine-bank','salt-flat'):
            current_map_bytes,_ = read_map_asset_response('/management/map-assets/maps/'+current_map_identifier)
            current_map_record = json.loads(current_map_bytes)
            self.assertEqual(current_map_record['id'],current_map_identifier)
            for current_source_record in current_map_record['provenance']:
                current_source_path = current_source_record['source']
                self.assertEqual(current_source_record['sha256'],current_locked_hashes[current_source_path])
                self.assertEqual(current_source_record['sha256'],hashlib.sha256((current_asset_root/current_source_path).read_bytes()).hexdigest())
            if current_map_identifier in current_city_identifiers:
                current_city_source = yaml.safe_load((current_asset_root/'assets/maps/city_layouts'/f'{current_map_identifier}.yaml').read_text())['data']
                current_source_buildings = {current_building_record['id']: current_building_record for current_building_record in current_city_source['buildings']}
                self.assertEqual({current_building_record['id'] for current_building_record in current_map_record['buildings']}, set(current_source_buildings))
                for current_building_record in current_map_record['buildings']:
                    current_source_building = current_source_buildings[current_building_record['id']]
                    for current_property_name in ('origin', 'entrance', 'width', 'height', 'floors'):
                        self.assertEqual(current_building_record[current_property_name], current_source_building[current_property_name])
                    self.assertEqual(current_building_record['sprite']['textureKey'], current_source_building['sprite']['textureKey'])


class WorldMapAssetContractTests(unittest.TestCase):
    @allow_extended_map_regression
    @registry_read_scope()
    def test_world_catalog_and_thumbnail_http_use_registered_originals(self):
        current_response_bytes,current_content_type = read_map_asset_response('/management/map-assets/world')
        current_world_catalog = json.loads(current_response_bytes)
        import subprocess
        current_script = """import {validWorldMap} from './gui/worldMapValidation.mjs';
          let data='';for await(const chunk of process.stdin)data+=chunk;
          if(!validWorldMap(JSON.parse(data)))throw Error('월드맵 UI 응답 검증 실패');"""
        subprocess.run(['node','--input-type=module','-e',current_script],input=current_response_bytes,
                       cwd=WORKFLOW_REPOSITORY_ROOT,check=True,capture_output=True)
        self.assertIn('application/json',current_content_type)
        self.assertEqual(current_world_catalog['version'],3)
        current_world_nodes = {current_world_node['id']:current_world_node for current_world_node in current_world_catalog['maps']}
        self.assertEqual(set(current_world_nodes),set(load_review_map_identifiers()[1]))
        for current_world_node in current_world_nodes.values():
            current_thumbnail_record = current_world_node['thumbnail']
            current_image_bytes,current_image_type = read_map_asset_response(current_thumbnail_record['url'].split('?')[0])
            self.assertEqual(current_image_type,'image/png')
            self.assertEqual(hashlib.sha256(current_image_bytes).hexdigest(),current_thumbnail_record['sha256'])
            for current_world_link in current_world_node['connections']:
                self.assertTrue(any(current_reverse_link['id']==current_world_link['targetWaypointId'] and current_reverse_link['targetWaypointId']==current_world_link['id'] and current_reverse_link['target']==current_world_node['id'] for current_reverse_link in current_world_nodes[current_world_link['target']]['connections']))

    def test_thumbnail_http_rejects_path_escape(self):
        with self.assertRaises(ValueError):
            read_map_asset_response('/management/map-assets/thumbnails/../../../registration-fixture.yaml')

from workflow.tests.registration_fixture import setUpModule
