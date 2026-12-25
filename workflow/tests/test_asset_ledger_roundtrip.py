"""명시한 DB export를 에셋 사본에 출력하고 실제 카탈로그 생성기를 검증한다."""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import yaml
from workflow.common.asset_version_audit import check_replaced_billboard, matches_billboard_replacement
from workflow.domains.map_assets.database_ledger import publish_content_asset_ledger
from workflow.maintenance.sync_billboard_catalog import load_unique_yaml_document, load_billboard_catalog


@unittest.skipUnless(os.environ.get('ASSET_LEDGER_EXPORT_FILE'), '격리 DB export 자료가 필요합니다.')
class AssetLedgerRoundtripTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('ASSET_LEDGER_DB_EXPORT_ROOT'), 'DB 발행 맵 원장이 필요합니다.')
    def test_database_published_map_ledger_updates_public_consumer(current_test_case):
        current_published_root = Path(os.environ['ASSET_LEDGER_DB_EXPORT_ROOT'])
        current_source_root = Path(os.environ['ASSET_LEDGER_SOURCE_ROOT'])
        current_export_payload = json.loads(Path(os.environ['ASSET_LEDGER_EXPORT_FILE']).read_text())
        current_map_name = os.environ['ASSET_LEDGER_CHANGED_MAP']
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_asset_root = Path(current_directory_name) / 'slime-assets'
            current_asset_root.mkdir()
            from workflow.common.asset_registrations import registration_bytes
            (current_asset_root/'registration-fixture.yaml').write_bytes(registration_bytes(current_source_root))
            for current_source_name in ('assets/maps', 'assets/billboards', 'assets/buildings', 'assets/sprites/effects'):
                shutil.copytree(current_source_root / current_source_name, current_asset_root / current_source_name)
            shutil.copytree(current_published_root / 'ledger', current_asset_root / 'ledger')
            current_lock_path = Path(current_directory_name) / 'public-consumer.lock.yaml'
            from workflow.maintenance.create_map_consumer_lock import create_registered_map_lock
            create_registered_map_lock(current_asset_root, current_lock_path)
            with patch.dict(os.environ, {'SLIME_MAP_CONSUMER_LOCK': str(current_lock_path)}):
                current_publish_result = publish_content_asset_ledger(current_asset_root, current_export_payload)
                current_map_path = current_asset_root / 'assets/maps' / current_map_name
                current_test_case.assertEqual(load_unique_yaml_document(current_map_path), current_export_payload['mapDocuments'][current_map_name])
                current_lock_record = yaml.safe_load(current_lock_path.read_text())
                current_lock_entry = next(current_entry for current_entry in current_lock_record['files']
                                          if current_entry['path'] == 'assets/maps/' + current_map_name)
                current_test_case.assertEqual(current_lock_entry['sha256'], hashlib.sha256(current_map_path.read_bytes()).hexdigest())
                current_test_case.assertTrue(current_publish_result['consumerLocksUpdated'])
                current_test_case.assertEqual(publish_content_asset_ledger(current_asset_root, current_export_payload)['updatedFiles'], 0)

    def test_real_catalog_publication_and_repeat(current_test_case):
        current_source_root=Path(os.environ['ASSET_LEDGER_SOURCE_ROOT']).resolve()
        current_export_payload=json.loads(Path(os.environ['ASSET_LEDGER_EXPORT_FILE']).read_text())
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_asset_root=Path(current_directory_name)/'slime-assets'
            current_asset_root.mkdir()
            from workflow.common.asset_registrations import registration_bytes
            (current_asset_root/'registration-fixture.yaml').write_bytes(registration_bytes(current_source_root))
            consumer_fixture_root = current_asset_root.parent/'slime-frontend'
            for consumer_relative_path in ('sprite-assets.lock.yaml','src/game/terrain/scenery.asset-list.yaml'):
                consumer_fixture_path = consumer_fixture_root/consumer_relative_path
                consumer_fixture_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(current_source_root.parent/'slime-frontend'/consumer_relative_path, consumer_fixture_path)
            for current_relative_path in ('assets/maps','assets/billboards','assets/buildings','assets/sprites/effects'):
                shutil.copytree(current_source_root/current_relative_path,current_asset_root/current_relative_path)
            current_lock_path=current_asset_root.parent/'public-consumer/map-data.lock.yaml'
            current_lock_path.parent.mkdir()
            current_lock_patch=patch.dict(os.environ, {'SLIME_MAP_CONSUMER_LOCK': str(current_lock_path)})
            current_lock_patch.start()
            current_test_case.addCleanup(current_lock_patch.stop)
            current_map_files=sorted((current_asset_root/'assets/maps').rglob('*.yaml'))
            current_lock_path.write_text(yaml.safe_dump({'schema_version':1,'repository':'slime-assets','files':[{'path':current_file.relative_to(current_asset_root).as_posix(),'sha256':hashlib.sha256(current_file.read_bytes()).hexdigest()} for current_file in current_map_files]}))
            current_first_result=publish_content_asset_ledger(current_asset_root,current_export_payload)
            current_changed_map = os.environ.get('ASSET_LEDGER_CHANGED_MAP')
            if current_changed_map:
                current_map_output = current_asset_root / 'assets/maps' / current_changed_map
                current_test_case.assertEqual(load_unique_yaml_document(current_map_output),
                                              current_export_payload['mapDocuments'][current_changed_map])
                current_lock_record = yaml.safe_load(current_lock_path.read_text())
                current_map_lock = next(current_entry for current_entry in current_lock_record['files']
                                        if current_entry['path'] == 'assets/maps/' + current_changed_map)
                current_test_case.assertEqual(current_map_lock['sha256'], hashlib.sha256(current_map_output.read_bytes()).hexdigest())
            current_property_document=load_unique_yaml_document(current_asset_root/'assets/maps/sprite-display-properties.yaml')
            for current_building_identifier,current_building_properties in current_export_payload['buildingProperties'].items():
                current_test_case.assertEqual(current_property_document['data'][current_building_identifier],current_building_properties)
            current_effect_catalog=load_unique_yaml_document(current_asset_root/'assets/sprites/effects/catalog.yaml')
            # 애니메이션 본문은 카탈로그가 아니라 이펙트 원장에 보관한다.
            current_expected_effects = [{current_key: current_value for current_key, current_value in current_effect.items()
                                         if current_key != 'animationData'} for current_effect in current_export_payload['effects']]
            current_test_case.assertEqual(current_effect_catalog['effects'], current_expected_effects)
            current_effect_rows = yaml.safe_load((current_source_root / 'ledger/effect_assets.yaml').read_text())['rows']
            current_animation_records = {current_effect['animation']: current_effect['animationData']
                                         for _, current_effect in current_effect_rows if 'animationData' in current_effect}
            for current_effect_record in current_export_payload['effects']:
                if 'animationData' in current_effect_record:
                    current_test_case.assertEqual(current_effect_record['animationData'],
                                                  current_animation_records[current_effect_record['animation']])
            current_test_case.assertIsInstance(current_first_result['consumerLocksUpdated'],bool)
            current_test_case.assertEqual(publish_content_asset_ledger(current_asset_root,current_export_payload)['updatedFiles'],0)
            current_changed_payload=copy.deepcopy(current_export_payload)
            current_selected_asset=current_changed_payload['assets'][0]
            current_selected_asset['properties']['anchorY']+=0.125
            current_changed_payload['generation']+=1
            current_changed_result=publish_content_asset_ledger(current_asset_root,current_changed_payload)
            current_test_case.assertTrue(current_changed_result['consumerLocksUpdated'])
            current_test_case.assertGreater(current_changed_result['updatedFiles'],0)
            current_property_document=load_unique_yaml_document(current_asset_root/'assets/maps/sprite-display-properties.yaml')
            current_test_case.assertEqual(current_property_document['data'][current_selected_asset['assetId']]['anchorY'],current_selected_asset['properties']['anchorY'])
            for current_file_record in current_changed_result['changedFiles']:
                current_file_path=current_asset_root/current_file_record['path']
                current_test_case.assertEqual(hashlib.sha256(current_file_path.read_bytes()).hexdigest(),current_file_record['afterSha256'])
            current_catalog_record=load_billboard_catalog(current_asset_root)
            current_test_case.assertEqual(len(current_catalog_record['billboards']),len(current_export_payload['assets']))
            current_test_case.assertEqual(publish_content_asset_ledger(current_asset_root,current_changed_payload)['updatedFiles'],0)

            current_previous_image=copy.deepcopy(current_selected_asset['image'])
            current_previous_bytes=(current_asset_root/current_previous_image['path']).read_bytes()
            current_replacement_image=current_changed_payload['assets'][1]['image']
            current_replacement_bytes=(current_asset_root/current_replacement_image['path']).read_bytes()
            current_version_path='assets/billboards/versions/'+current_replacement_image['sha256']+'.png'
            (current_asset_root/current_version_path).parent.mkdir(parents=True,exist_ok=True)
            (current_asset_root/current_version_path).write_bytes(current_replacement_bytes)
            current_selected_asset['image']={**current_previous_image,
                'path':current_version_path,'version':'source-sha256-'+current_replacement_image['sha256'],
                'sha256':current_replacement_image['sha256'],'width':current_replacement_image['width'],
                'height':current_replacement_image['height'],'publishedPath':'/assets/'+current_version_path}
            current_changed_payload['generation']+=1
            scenery_path = consumer_fixture_root/'src/game/terrain/scenery.asset-list.yaml'
            lock_path = consumer_fixture_root/'sprite-assets.lock.yaml'
            protected = {path:path.read_bytes() for path in (current_asset_root/'registration-fixture.yaml', lock_path)}
            baseline = next(row for row in load_unique_yaml_document(lock_path)['files']
                            if row['source_path'] == current_previous_image['path'])
            saved_scenery = scenery_path.with_suffix('.backup')
            scenery_path.rename(saved_scenery)
            try:
                with current_test_case.assertRaisesRegex(ValueError, 'scenery.asset-list'):
                    publish_content_asset_ledger(current_asset_root,current_changed_payload)
                for path, original in protected.items():
                    current_test_case.assertEqual(path.read_bytes(), original)
            finally:
                saved_scenery.rename(scenery_path)
            publish_content_asset_ledger(current_asset_root,current_changed_payload)
            current_test_case.assertEqual((current_asset_root/current_previous_image['path']).read_bytes(),current_previous_bytes)
            current_image_versions=[current_registry_record for current_registry_record in load_unique_yaml_document(current_asset_root/'registration-fixture.yaml')['assets']
                if current_registry_record['managementId']==current_previous_image['imageId']]
            current_active_registration = next(row for row in current_image_versions if row['version']=='v1')
            current_test_case.assertEqual(current_active_registration['source']['billboardImageVersion'], current_selected_asset['image']['version'])
            current_test_case.assertEqual(current_active_registration['source']['previousRegistrations'][-1]['path'], current_previous_image['path'])
            current_texture_key = current_selected_asset['assetId']
            def verify_consumer_references():
                current_consumer_lock = load_unique_yaml_document(consumer_fixture_root/'sprite-assets.lock.yaml')['files']
                current_scenery_list = load_unique_yaml_document(consumer_fixture_root/'src/game/terrain/scenery.asset-list.yaml')
                current_logical_path = 'assets/structures/'+current_texture_key+'.png'
                current_test_case.assertEqual([row for row in current_consumer_lock if row['path']==current_logical_path],
                    [dict(path=current_logical_path, source_path=current_selected_asset['image']['path'], sha256=current_selected_asset['image']['sha256'])])
                current_test_case.assertEqual(current_scenery_list[current_texture_key.replace('-','_')], current_selected_asset['image']['path'])
                current_catalog_entry = next(row for row in load_billboard_catalog(current_asset_root)['billboards'] if row['texture_key']==current_texture_key)
                current_test_case.assertEqual(current_catalog_entry['asset_ref']['version'],'v1')
                current_test_case.assertEqual(current_catalog_entry['source_file']['path'],current_selected_asset['image']['path'])
            verify_consumer_references()
            current_test_case.assertEqual(publish_content_asset_ledger(current_asset_root,current_changed_payload)['updatedFiles'],0)
            from workflow.domains.map_assets.database_seed import build_billboard_database_seed
            restored_seed_data = build_billboard_database_seed(current_asset_root,'/assets')
            current_test_case.assertEqual(next(row['image']['version'] for row in restored_seed_data['assets']
                if row['assetId']==current_texture_key),current_selected_asset['image']['version'])
            current_second_source = current_changed_payload['assets'][2]['image']
            current_second_path = 'assets/billboards/versions/'+current_second_source['sha256']+'.png'
            shutil.copyfile(current_asset_root/current_second_source['path'],current_asset_root/current_second_path)
            current_selected_asset['image'].update({field:current_second_source[field] for field in ('sha256','width','height')})
            current_selected_asset['image'].update(path=current_second_path, publishedPath='/assets/'+current_second_path,
                version='source-sha256-'+current_second_source['sha256'])
            current_changed_payload['generation']+=1
            publish_content_asset_ledger(current_asset_root,current_changed_payload)
            verify_consumer_references()
            current_test_case.assertEqual((current_asset_root/current_version_path).read_bytes(),current_replacement_bytes)
            current_stored_registration = next(row for row in load_unique_yaml_document(current_asset_root/'registration-fixture.yaml')['assets']
                if row['path']==current_second_path)
            current_test_case.assertEqual([row['path'] for row in current_stored_registration['source']['previousRegistrations']][-2:],
                [current_previous_image['path'],current_version_path])
            current_test_case.assertEqual([row['sha256'] for row in current_stored_registration['source']['previousRegistrations']][-2:],
                [current_previous_image['sha256'], current_replacement_image['sha256']])
            check_replaced_billboard(current_asset_root, current_stored_registration)
            current_test_case.assertTrue(matches_billboard_replacement(
                baseline['path'], baseline, current_stored_registration))
            current_test_case.assertFalse(matches_billboard_replacement(
                baseline['path'], dict(baseline,sha256='0'*64), current_stored_registration))
            current_retired_payload=copy.deepcopy(current_changed_payload)
            current_retired_asset=current_retired_payload['assets'][0]
            current_retired_asset['retired']=True
            current_retired_payload['generation']+=1
            for current_map_document in current_retired_payload['mapDocuments'].values():
                if 'objects' in current_map_document['data']:
                    current_map_document['data']['objects']=[current_object_record for current_object_record in current_map_document['data']['objects']
                        if current_object_record.get('textureKey')!=current_retired_asset['assetId']]
            current_original_image=current_asset_root/current_retired_asset['image']['path']
            current_original_hash=hashlib.sha256(current_original_image.read_bytes()).hexdigest()
            publish_content_asset_ledger(current_asset_root,current_retired_payload)
            current_test_case.assertNotIn(current_retired_asset['assetId'],
                {current_catalog_asset['texture_key'] for current_catalog_asset in load_billboard_catalog(current_asset_root)['billboards']})
            current_test_case.assertNotIn(current_texture_key.replace('-','_'),
                load_unique_yaml_document(consumer_fixture_root/'src/game/terrain/scenery.asset-list.yaml'))
            current_test_case.assertNotIn('assets/structures/'+current_texture_key+'.png',
                {row['path'] for row in load_unique_yaml_document(consumer_fixture_root/'sprite-assets.lock.yaml')['files']})
            current_test_case.assertNotIn(current_retired_asset['assetId'],load_unique_yaml_document(current_asset_root/'assets/maps/sprite-display-properties.yaml')['data'])
            current_test_case.assertEqual(hashlib.sha256(current_original_image.read_bytes()).hexdigest(),current_original_hash)
            current_registry_records=load_unique_yaml_document(current_asset_root/'registration-fixture.yaml')['assets']
            current_test_case.assertEqual(next(current_registry_record for current_registry_record in current_registry_records
                if current_registry_record['path']==current_retired_asset['image']['path'])['source']['lifecycle_status'],'retired')
            current_test_case.assertEqual(publish_content_asset_ledger(current_asset_root,current_retired_payload)['updatedFiles'],0)

from workflow.tests.registration_fixture import setUpModule


# The service fixture allows 240 s for both publication and repeat verification.
AssetLedgerRoundtripTests.test_database_published_map_ledger_updates_public_consumer.regression_timeout_seconds = 100
AssetLedgerRoundtripTests.test_real_catalog_publication_and_repeat.regression_timeout_seconds = 120
