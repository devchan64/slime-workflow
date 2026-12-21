"""크롭 확인·불변 버전 게시·DB 응답 유실 재시도 검증."""
import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from PIL import Image,ImageDraw
from workflow.domains.map_assets import database_images


class DatabaseImageTests(unittest.TestCase):
    def test_published_image_checks_registered_hash_and_path(self):
        from workflow.common.map_asset_http import read_map_asset_response
        with TemporaryDirectory() as current_directory_name:
            current_asset_root=Path(current_directory_name)
            current_image_path=current_asset_root/'image.png'
            Image.new('RGBA',(2,2),'green').save(current_image_path)
            current_image_bytes=current_image_path.read_bytes()
            current_image_digest=hashlib.sha256(current_image_bytes).hexdigest()
            with patch.dict(os.environ,{'SLIME_ASSETS_ROOT':str(current_asset_root)}),patch.object(
                    database_images,'execute_content_api_request',return_value={'path':'image.png'}) as current_api_mock:
                self.assertEqual(read_map_asset_response('/management/map-assets/database-images/'+current_image_digest),(current_image_bytes,'image/png'))
                current_image_path.write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError,'해시'):
                    database_images.read_database_published_image(current_image_digest)
                current_api_mock.return_value={'path':'../outside.png'}
                with self.assertRaisesRegex(ValueError,'경로'):
                    database_images.read_database_published_image(current_image_digest)
                with self.assertRaisesRegex(ValueError,'형식'):
                    database_images.read_database_published_image('../image.png')

    def test_crop_preserves_source_and_retries_same_database_request(self):
        with TemporaryDirectory() as current_directory_name:
            current_asset_root=Path(current_directory_name)
            current_source_path=current_asset_root/'assets/billboards/test.png'
            current_source_path.parent.mkdir(parents=True)
            current_source_image=Image.new('RGBA',(100,100))
            ImageDraw.Draw(current_source_image).rectangle((20,10,59,59),fill='green')
            current_source_image.save(current_source_path)
            current_original_bytes=current_source_path.read_bytes()
            current_asset_record={'assetId':'test','revision':2,'retired':False,'metadata':{},
                'properties':{'anchorX':0,'anchorY':0,'displayHeight':100,'billboardAnchorMode':'tile-intersection','groundFootprintColumns':1,'groundFootprintRows':1,'billboardBlocksMovement':False,'shadowOffsetColumn':0,'shadowOffsetRow':0,'shadowScaleX':1,'shadowScaleY':1,'shadowCoordinateVersion':2,'shadowSizeVersion':2},
                'image':{'imageId':'test','version':'v1','path':'assets/billboards/test.png','publishedPath':'/registered-assets/assets/billboards/test.png',
                    'sha256':hashlib.sha256(current_original_bytes).hexdigest(),'width':100,'height':100}}
            current_request_record={'alphaThreshold':'auto','texture':'test','revision':json.dumps({'test':2})}
            with patch.dict(os.environ,{'SLIME_ASSETS_ROOT':str(current_asset_root)}),patch.object(database_images,'EDITOR_STORAGE_DIRECTORY',current_asset_root/'pending'),patch.object(database_images,'execute_content_api_request') as current_api_mock:
                current_api_mock.return_value=current_asset_record
                current_preview_record=database_images.preview_database_image_crop(current_request_record)
                self.assertEqual(current_preview_record['after'],[40,50])
                self.assertEqual(current_preview_record['properties']['displayHeight'],50)
                self.assertEqual(current_preview_record['properties']['anchorY'],-0.5)
                current_confirm_record={**current_request_record,'token':current_preview_record['token']}
                current_api_mock.side_effect=OSError('응답 유실')
                with self.assertRaises(OSError):database_images.save_database_image_change(current_confirm_record)
                current_first_request=current_api_mock.call_args
                self.assertEqual(current_source_path.read_bytes(),current_original_bytes)
                self.assertTrue((current_asset_root/'assets/billboards/versions').exists())
                current_api_mock.side_effect=None
                current_prepared_record=json.loads((current_asset_root/'pending'/(current_preview_record['token']+'-image.json')).read_text())
                current_api_mock.side_effect=[{'saved':True},{'image':current_prepared_record['request']['image']}]
                current_saved_record=database_images.save_database_image_change(current_confirm_record)
                self.assertEqual(current_saved_record['token'],current_preview_record['token'])
                self.assertEqual(current_saved_record['alpha_threshold'],current_preview_record['alpha_threshold'])
                self.assertEqual(current_api_mock.call_args_list[-2],current_first_request)
                self.assertEqual(current_source_path.read_bytes(),current_original_bytes)
                with Image.open(current_asset_root/current_prepared_record['request']['image']['path']) as current_saved_image:
                    self.assertEqual(current_saved_image.size,(40,50))
                self.assertTrue((current_asset_root/'assets/billboards/versions').exists())
                with self.assertRaisesRegex(ValueError,'대상이 변경'):
                    database_images.save_database_image_change({**current_confirm_record,'texture':'other'})

                # 오래된 토큰을 재사용해 최근 이미지를 덮지 않는다.
                current_api_mock.side_effect=[{'saved':True},{'image':{'sha256':'newer'}}]
                current_saved_bytes=current_source_path.read_bytes()
                with self.assertRaisesRegex(ValueError,'최근 이미지'):
                    database_images.save_database_image_change(current_confirm_record)
                self.assertEqual(current_source_path.read_bytes(),current_saved_bytes)

                current_version_path=current_asset_root/current_prepared_record['request']['image']['path']
                current_version_path.write_bytes(b'conflicting-version')
                current_api_mock.reset_mock()
                with self.assertRaisesRegex(ValueError,'불변 이미지'):
                    database_images.save_database_image_change(current_confirm_record)
                current_api_mock.assert_not_called()
                self.assertEqual(current_version_path.read_bytes(),b'conflicting-version')
                self.assertEqual(current_source_path.read_bytes(),current_original_bytes)

    def test_changed_billboard_requires_consumer_files(self):
        from workflow.domains.map_assets.billboard_versions import prepare_billboard_consumers
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve() / 'slime-assets'
            frontend = root.parent / 'slime-frontend'
            previous = dict(path='assets/billboards/tree-v1.png', sha256='a'*64)
            replacement = dict(path='assets/billboards/versions/' + 'b'*64 + '.png', sha256='b'*64)
            pending = {}
            self.assertEqual(prepare_billboard_consumers(root, {}, {}, pending), set())
            for next_image in (replacement, None):
                with self.assertRaisesRegex(ValueError, '소비자 저장소 누락'):
                    prepare_billboard_consumers(root, {'tree-v1':(previous,next_image)}, {}, pending)
            frontend.mkdir()
            with self.assertRaisesRegex(ValueError, '소비자 파일 누락'):
                prepare_billboard_consumers(root, {'tree-v1':(previous,replacement)}, {}, pending)
            (frontend / 'sprite-assets.lock.yaml').write_text('files: []')
            with self.assertRaisesRegex(ValueError, 'scenery.asset-list'):
                prepare_billboard_consumers(root, {'tree-v1':(previous,None)}, {}, pending)
            self.assertEqual(pending, {})

    def test_billboard_replacement_rejects_stale_consumer(self):
        from workflow.domains.map_assets.billboard_versions import prepare_billboard_consumers
        with TemporaryDirectory() as temporary_root_name:
            asset_repository_root = Path(temporary_root_name).resolve()/'slime-assets'
            frontend_repository_root = asset_repository_root.parent/'slime-frontend'
            scenery_list_path = frontend_repository_root/'src/game/terrain/scenery.asset-list.yaml'
            scenery_list_path.parent.mkdir(parents=True)
            scenery_list_path.write_text('tree_v1: assets/billboards/tree-v1.png\n')
            sprite_lock_path = frontend_repository_root/'sprite-assets.lock.yaml'
            sprite_lock_path.write_text('schema_version: 1\nrepository: slime-assets\nfiles:\n'
                '- path: assets/structures/tree-v1.png\n  source_path: assets/billboards/tree-v1.png\n  sha256: stale\n')
            previous_image_record = dict(path='assets/billboards/tree-v1.png', sha256='a'*64)
            pending_file_bytes = {}
            with self.assertRaisesRegex(ValueError, '소비자 잠금'):
                prepare_billboard_consumers(asset_repository_root, {'tree-v1':(previous_image_record,None)},
                                            {},pending_file_bytes)
            self.assertEqual(pending_file_bytes,{})
