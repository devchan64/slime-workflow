"""맵 타일의 에셋 원본 검증과 잘못된 원본 거절."""
import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import yaml

from workflow.common.map_tile_assets import load_registered_tiles, registry_read_scope, resolve_registered_tile, resolve_registered_sprite, validate_registered_tile_inventory


class MapTileAssetTests(unittest.TestCase):
    def test_sheet_folder_snapshot_is_isolated_and_rechecks_source(self):
        with TemporaryDirectory() as directory, registry_read_scope():
            root = Path(directory)
            fixture = root / 'registration-fixture.yaml'
            prefix = 'assets/characters/trace/animations/ready/'
            image = prefix + 'sheet.png'
            other = 'assets/characters/trace/animations/ready-alt/sheet.png'
            assets = [dict(path=path, managementId=path, version='main', sha256='a'*64,
                           source=dict(repository='original')) for path in (image, other)]
            fixture.write_text(yaml.safe_dump(dict(schema_version=1, assets=assets)))
            _, first = load_registered_tiles(root, folder_prefix=prefix)
            self.assertEqual(list(first), [image])
            first[image]['source']['repository'] = 'mutated'
            _, second = load_registered_tiles(root, folder_prefix=prefix)
            self.assertEqual(second[image]['source']['repository'], 'original')
            assets[0]['sha256'] = 'b'*64
            fixture.write_text(yaml.safe_dump(dict(schema_version=1, assets=assets)))
            _, updated = load_registered_tiles(root, folder_prefix=prefix)
            self.assertEqual(updated[image]['sha256'], 'b'*64)

    def test_versioned_billboard_source_validation(self):
        """리사이즈 버전도 등록·해시 검증을 거치고 임의 하위 경로는 거절한다."""
        with TemporaryDirectory() as current_temporary_directory:
            current_repository_path = Path(current_temporary_directory)
            current_source_bytes = b'resized billboard'
            current_source_digest = hashlib.sha256(current_source_bytes).hexdigest()
            current_relative_path = f'assets/billboards/versions/{current_source_digest}.png'
            current_source_path = current_repository_path / current_relative_path
            current_source_path.parent.mkdir(parents=True)
            current_source_path.write_bytes(current_source_bytes)
            current_registry_record = {'managementId': 'image.test.billboard', 'version': '2',
                'path': current_relative_path, 'sha256': current_source_digest,
                'source': {'repository': 'slime-workflow'}}
            (current_repository_path / 'registration-fixture.yaml').write_text(
                yaml.safe_dump({'schema_version': 1, 'assets': [current_registry_record]}))
            current_source_catalog = (current_repository_path, {current_relative_path: current_registry_record})
            self.assertEqual(resolve_registered_sprite(current_relative_path, current_source_catalog)[0], current_source_path)
            for current_invalid_path in ('assets/billboards/versions/name.png',
                                         'assets/billboards/versions/../outside.png'):
                with self.assertRaisesRegex(ValueError, '경로 오류'):
                    resolve_registered_sprite(current_invalid_path, current_source_catalog)
            current_source_path.write_bytes(b'unregistered change')
            with self.assertRaisesRegex(ValueError, '해시 불일치'):
                resolve_registered_sprite(current_relative_path, current_source_catalog)

    def test_source_hash_and_escape_rejection(self):
        with TemporaryDirectory() as temporary_asset_directory:
            asset_repository_path = Path(temporary_asset_directory)
            source_relative_path = 'assets/tiles/buildings/roof/test.png'
            source_texture_path = asset_repository_path / source_relative_path
            source_texture_path.parent.mkdir(parents=True)
            source_texture_path.write_bytes(b'approved image')
            current_asset_record = {'managementId': 'tile.test.roof', 'version': '1', 'path': source_relative_path, 'sha256': hashlib.sha256(b'approved image').hexdigest(), 'source': {'repository': 'slime-workflow'}}
            (asset_repository_path / 'registration-fixture.yaml').write_text(yaml.safe_dump({'schema_version': 1, 'assets': [current_asset_record]}))
            with patch.dict(os.environ, {'SLIME_ASSETS_ROOT': str(asset_repository_path)}):
                loaded_repository_path, registered_tile_records = load_registered_tiles()
            resolved_texture_path, texture_provenance_record = resolve_registered_tile(source_relative_path, loaded_repository_path, registered_tile_records)
            self.assertEqual(resolved_texture_path, source_texture_path)
            self.assertEqual(texture_provenance_record['version'], '1')
            with self.assertRaisesRegex(ValueError, '경로 오류'):
                resolve_registered_tile('assets/tiles/../../secret.png', loaded_repository_path, registered_tile_records)
            with self.assertRaisesRegex(ValueError, '미등록'):
                resolve_registered_tile('assets/tiles/missing.png', loaded_repository_path, registered_tile_records)
            source_texture_path.write_bytes(b'changed image')
            with self.assertRaisesRegex(ValueError, '해시 불일치'):
                resolve_registered_tile(source_relative_path, loaded_repository_path, registered_tile_records)

    def test_updated_registry_refreshes_stale_snapshot(self):
        with TemporaryDirectory() as current_temporary_root:
            current_asset_root = Path(current_temporary_root)
            current_relative_path = 'assets/tiles/terrain/sample.png'
            current_image_path = current_asset_root / current_relative_path
            current_image_path.parent.mkdir(parents=True)
            current_image_path.write_bytes(b'before crop')
            current_asset_record = {'managementId': 'tile.sample', 'version': '1', 'path': current_relative_path, 'sha256': hashlib.sha256(b'before crop').hexdigest(), 'source': {'repository': 'slime-workflow'}}
            current_registry_path = current_asset_root / 'registration-fixture.yaml'
            current_registry_path.write_text(yaml.safe_dump({'schema_version': 1, 'assets': [current_asset_record]}))
            _, current_stale_records = load_registered_tiles(current_asset_root)
            current_image_path.write_bytes(b'after crop')
            current_asset_record['sha256'] = hashlib.sha256(b'after crop').hexdigest()
            current_registry_path.write_text(yaml.safe_dump({'schema_version': 1, 'assets': [current_asset_record]}))
            _, current_source_record = resolve_registered_tile(current_relative_path, current_asset_root, current_stale_records)
            self.assertEqual(current_source_record['sha256'], current_asset_record['sha256'])
            self.assertEqual(current_stale_records[current_relative_path]['sha256'], current_asset_record['sha256'])
            current_image_path.write_bytes(b'unregistered change')
            with self.assertRaisesRegex(ValueError, '해시 불일치'):
                resolve_registered_tile(current_relative_path, current_asset_root, current_stale_records)

    def test_retired_tile_is_preserved_but_cannot_be_used(self):
        with TemporaryDirectory() as current_temporary_root:
            current_asset_root = Path(current_temporary_root)
            current_relative_path = 'assets/tiles/terrain/retired.png'
            current_image_path = current_asset_root / current_relative_path
            current_image_path.parent.mkdir(parents=True)
            current_image_path.write_bytes(b'retired tile')
            current_asset_record = {'managementId': 'tile.retired', 'version': '1', 'path': current_relative_path, 'sha256': hashlib.sha256(b'retired tile').hexdigest(), 'source': {'lifecycle_status': 'retired'}}
            (current_asset_root / 'registration-fixture.yaml').write_text(yaml.safe_dump({'schema_version': 1, 'assets': [current_asset_record]}))
            _, current_registry_records = load_registered_tiles(current_asset_root)
            validate_registered_tile_inventory(current_asset_root, current_registry_records)
            with self.assertRaisesRegex(ValueError, '폐기된 맵 타일'):
                resolve_registered_tile(current_relative_path, current_asset_root, current_registry_records)

    def test_duplicate_yaml_key_rejected(self):
        with TemporaryDirectory() as temporary_asset_directory:
            Path(temporary_asset_directory, 'registration-fixture.yaml').write_text('schema_version: 1\nschema_version: 1\nassets: []\n')
            with patch.dict(os.environ, {'SLIME_ASSETS_ROOT': temporary_asset_directory}):
                with self.assertRaisesRegex(ValueError, '중복 키'):
                    load_registered_tiles()

    def test_tile_inventory_rejects_unregistered_or_missing_sources(self):
        with TemporaryDirectory() as temporary_asset_directory:
            asset_repository_path = Path(temporary_asset_directory)
            registered_relative_path = 'assets/tiles/terrain/road/registered.png'
            unregistered_relative_path = 'assets/tiles/terrain/road/unregistered.png'
            registered_source_path = asset_repository_path / registered_relative_path
            unregistered_source_path = asset_repository_path / unregistered_relative_path
            registered_source_path.parent.mkdir(parents=True)
            registered_source_path.write_bytes(b'registered')
            unregistered_source_path.write_bytes(b'unregistered')
            registered_record = {'managementId': 'tile.test.registered', 'version': '1', 'path': registered_relative_path, 'sha256': hashlib.sha256(b'registered').hexdigest(), 'source': {'repository': 'slime-workflow'}}
            (asset_repository_path / 'registration-fixture.yaml').write_text(yaml.safe_dump({'schema_version': 1, 'assets': [registered_record]}))
            with patch.dict(os.environ, {'SLIME_ASSETS_ROOT': str(asset_repository_path)}):
                loaded_repository_path, registered_tile_records = load_registered_tiles()
                with self.assertRaisesRegex(ValueError, '미등록 맵 타일 원본'):
                    validate_registered_tile_inventory(loaded_repository_path, registered_tile_records)
            unregistered_source_path.unlink()
            registered_source_path.unlink()
            with patch.dict(os.environ, {'SLIME_ASSETS_ROOT': str(asset_repository_path)}):
                loaded_repository_path, registered_tile_records = load_registered_tiles()
                with self.assertRaisesRegex(ValueError, '등록된 맵 타일 원본 누락'):
                    validate_registered_tile_inventory(loaded_repository_path, registered_tile_records)

    def test_sprite_metadata_hash_and_tile_scope_rejection(self):
        with TemporaryDirectory() as temporary_asset_directory:
            asset_repository_path=Path(temporary_asset_directory)
            sprite_relative_path='assets/characters/garam/animations/idle.animation.json'
            sprite_source_path=asset_repository_path/sprite_relative_path
            sprite_source_path.parent.mkdir(parents=True)
            sprite_source_path.write_bytes(b'{}')
            sprite_registry_record={'managementId':'sprite.test.animation','version':'1','path':sprite_relative_path,'sha256':hashlib.sha256(b'{}').hexdigest(),'source':{'repository':'slime-frontend'}}
            (asset_repository_path/'registration-fixture.yaml').write_text(yaml.safe_dump({'schema_version':1,'assets':[sprite_registry_record]}))
            with patch.dict(os.environ,{'SLIME_ASSETS_ROOT':str(asset_repository_path)}):
                resolved_sprite_path,sprite_provenance_record=resolve_registered_sprite(sprite_relative_path)
                self.assertEqual(resolved_sprite_path,sprite_source_path)
                self.assertEqual(sprite_provenance_record['sha256'],sprite_registry_record['sha256'])
                with self.assertRaisesRegex(ValueError,'경로 오류'):
                    resolve_registered_sprite('assets/tiles/test.png')
                with self.assertRaisesRegex(ValueError,'경로 오류'):
                    resolve_registered_sprite('assets/characters/garam/unclassified/test.png')
                with self.assertRaisesRegex(ValueError,'경로 오류'):
                    resolve_registered_sprite('assets/sprites/characters/default/idle.animation.json')
                with self.assertRaisesRegex(ValueError,'경로 오류'):
                    resolve_registered_sprite('assets/sprites/../../outside.json')
                sprite_source_path.write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError,'해시 불일치'):
                    resolve_registered_sprite(sprite_relative_path)

    def test_shared_sprite_catalog_preserves_file_validation(self):
        with TemporaryDirectory() as current_temporary_directory:
            current_repository_path = Path(current_temporary_directory)
            current_relative_path = 'assets/buildings/test.png'
            current_sprite_path = current_repository_path / current_relative_path
            current_sprite_path.parent.mkdir(parents=True)
            current_sprite_path.write_bytes(b'original')
            current_registry_record = {'managementId': 'sprite.test.structure', 'version': '1',
                'path': current_relative_path, 'sha256': hashlib.sha256(b'original').hexdigest()}
            current_source_catalog = (current_repository_path, {current_relative_path: current_registry_record})
            with patch('workflow.common.map_tile_assets.load_registered_tiles', return_value=current_source_catalog) as current_registry_loader:
                self.assertEqual(resolve_registered_sprite(current_relative_path, current_source_catalog)[0], current_sprite_path)
                current_registry_loader.assert_not_called()
                current_sprite_path.write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError, '해시 불일치'):
                    resolve_registered_sprite(current_relative_path, current_source_catalog)
                with self.assertRaisesRegex(ValueError, '경로 오류'):
                    resolve_registered_sprite('assets/sprites/../../outside.png', current_source_catalog)

from workflow.tests.registration_fixture import setUpModule
