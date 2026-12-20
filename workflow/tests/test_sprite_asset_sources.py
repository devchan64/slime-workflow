"""전달 사본 없이 고정된 원본을 조회하고 해시 오류를 거절한다."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import yaml
from workflow.common.sprite_asset_sources import load_locked_sprite_sources, load_review_sprite_sources


class SpriteAssetSourceTests(unittest.TestCase):
    def test_effect_paths_preserve_validation(self):
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            temporary_root_path = Path(temporary_directory_name)
            source_relative_path = 'assets/sprites/effects/rest/recovery.png'
            source_file_path = temporary_root_path/source_relative_path
            source_file_path.parent.mkdir(parents=True)
            source_file_path.write_bytes(b'effect')
            source_hash_value = hashlib.sha256(b'effect').hexdigest()
            registry_asset_record = {'managementId':'effect.rest','version':'v1','sha256':source_hash_value}
            target_relative_path = 'assets/effects/rest/recovery.png'
            lock_asset_record = {'path':target_relative_path,'source_path':source_relative_path,'sha256':source_hash_value}
            with patch('workflow.common.sprite_asset_sources.load_registered_tiles', return_value=(temporary_root_path,{source_relative_path:registry_asset_record})), patch('workflow.common.map_tile_assets.load_registered_tiles', return_value=(temporary_root_path,{source_relative_path:registry_asset_record})):
                for target_path_value, expected_error_text in ((target_relative_path,None),('assets/effects/../outside.png','전달 경로'),('assets/unknown/test.png','전달 경로')):
                    (temporary_root_path/'sprite-assets.lock.yaml').write_text(yaml.safe_dump({'schema_version':1,'repository':'slime-assets','files':[{**lock_asset_record,'path':target_path_value}]}))
                    if expected_error_text:
                        with self.assertRaisesRegex(ValueError,expected_error_text):
                            load_locked_sprite_sources(temporary_root_path)
                    else:
                        _, locked_source_records = load_locked_sprite_sources(temporary_root_path)
                        self.assertEqual(locked_source_records[target_relative_path][0],source_file_path)

    def test_legacy_height_file_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = 'assets/characters/field-heights-v2.yaml'
            source = root/path
            source.parent.mkdir(parents=True)
            source.write_bytes(b'{}')
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            registry = {path: {'managementId': 'heights', 'version': 'v2', 'sha256': digest}}
            lock = root/'sprite-assets.lock.yaml'
            record = {'path': path, 'source_path': path, 'sha256': digest}
            with patch('workflow.common.sprite_asset_sources.load_registered_tiles', return_value=(root, registry)):
                lock.write_text(yaml.safe_dump({'schema_version': 1, 'repository': 'slime-assets', 'files': [record]}))
                with self.assertRaisesRegex(ValueError, '전달 경로'):
                    load_locked_sprite_sources(root)

    def test_locked_source_resolution(self):
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            temporary_root_path = Path(temporary_directory_name)
            source_relative_path = 'assets/characters/test/animations/v1/test.animation.json'
            source_file_path = temporary_root_path/source_relative_path
            source_file_path.parent.mkdir(parents=True)
            source_file_path.write_text('{}')
            source_hash_value = hashlib.sha256(source_file_path.read_bytes()).hexdigest()
            registry_asset_record = {'managementId': 'sprite.test', 'version': 'v1', 'path': source_relative_path, 'sha256': source_hash_value, 'source': {'repository': 'test'}}
            frontend_repository_path = temporary_root_path/'frontend'
            frontend_repository_path.mkdir()
            target_relative_path = 'assets/characters/test/test.animation.json'
            lock_asset_record = {'path': target_relative_path, 'source_path': source_relative_path, 'sha256': source_hash_value}
            lock_file_path = frontend_repository_path/'sprite-assets.lock.yaml'
            def write_lock_document(current_lock_records):
                lock_file_path.write_text(yaml.safe_dump({'schema_version': 1, 'repository': 'slime-assets', 'files': current_lock_records}))
            with patch('workflow.common.sprite_asset_sources.load_registered_tiles', return_value=(temporary_root_path, {source_relative_path: registry_asset_record})), patch('workflow.common.map_tile_assets.load_registered_tiles', return_value=(temporary_root_path, {source_relative_path: registry_asset_record})):
                write_lock_document([lock_asset_record])
                _, locked_source_records = load_locked_sprite_sources(frontend_repository_path)
                self.assertEqual(locked_source_records[target_relative_path][0], source_file_path)
                self.assertFalse((frontend_repository_path/target_relative_path).exists())
                write_lock_document([lock_asset_record, lock_asset_record])
                with self.assertRaisesRegex(ValueError, '중복'):
                    load_locked_sprite_sources(frontend_repository_path)
                write_lock_document([{**lock_asset_record, 'sha256': '0'*64}])
                with self.assertRaisesRegex(ValueError, '잠금 해시'):
                    load_locked_sprite_sources(frontend_repository_path)
                write_lock_document([lock_asset_record])
                source_file_path.write_text('{"changed":true}')
                with self.assertRaisesRegex(ValueError, '원본 해시'):
                    load_locked_sprite_sources(frontend_repository_path)


class RegisteredCharacterSourceTests(unittest.TestCase):
    def test_locked_animation_version_wins_over_registered_history(self):
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            temporary_root_path = Path(temporary_directory_name)
            current_new_path = temporary_root_path/'new.animation.json'
            current_new_path.write_text('{"animationId":"character.default.idle"}')
            current_old_name = 'assets/characters/default/animations/idle/v1.animation.json'
            current_old_path = temporary_root_path/current_old_name
            current_old_path.parent.mkdir(parents=True)
            current_old_path.write_text('{"animationId":"character.default.idle"}')
            current_locked_records = {'assets/characters/default/idle.animation.json': (current_new_path, {})}
            with patch('workflow.common.sprite_asset_sources.load_locked_sprite_sources', return_value=(temporary_root_path/'assets', current_locked_records)), patch('workflow.common.sprite_asset_sources.load_registered_tiles', return_value=(temporary_root_path, {current_old_name: {}})):
                _, current_review_records = load_review_sprite_sources(temporary_root_path)
            self.assertEqual(current_review_records, current_locked_records)

    def test_unlocked_character_included_and_cutins_excluded(self):
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            temporary_root_path = Path(temporary_directory_name)
            registered_source_records = {}
            for current_relative_path in ('assets/characters/female-a/animations/idle/v1.animation.json', 'assets/characters/female-a/emotion-cutins/happy.png'):
                current_source_path = temporary_root_path/current_relative_path
                current_source_path.parent.mkdir(parents=True, exist_ok=True)
                current_source_path.write_text('{}')
                registered_source_records[current_relative_path] = {'managementId': current_relative_path, 'version': 'v1', 'sha256': hashlib.sha256(b'{}').hexdigest()}
            registered_source_records['assets/characters/old/animations/idle/old.animation.json'] = {'source': {'lifecycle_status': 'retired'}}
            with patch('workflow.common.sprite_asset_sources.load_locked_sprite_sources', return_value=(temporary_root_path/'assets', {})), patch('workflow.common.sprite_asset_sources.load_registered_tiles', return_value=(temporary_root_path, registered_source_records)), patch('workflow.common.map_tile_assets.load_registered_tiles', return_value=(temporary_root_path, registered_source_records)):
                _, review_source_records = load_review_sprite_sources(temporary_root_path)
                self.assertEqual(list(review_source_records), ['assets/characters/female-a/animations/idle/v1.animation.json'])
                (temporary_root_path/next(iter(review_source_records))).write_text('changed')
                with self.assertRaisesRegex(ValueError, '해시 불일치'):
                    load_review_sprite_sources(temporary_root_path)
