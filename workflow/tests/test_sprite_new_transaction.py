"""신규 파일이 포함된 스프라이트 저장의 실패 복원을 검증한다."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import os

from workflow.domains.character_animation.sprite_sheet_editor import write_new_sprite_transaction


class SpriteNewTransactionTests(TestCase):
    def test_new_file_and_registry_are_restored_after_failure(self):
        with TemporaryDirectory() as current_directory:
            current_root = Path(current_directory)
            current_new_file = current_root / 'sheet.png'
            current_registry_file = current_root / 'registry.yaml'
            current_registry_file.write_bytes(b'old registry')
            current_marker_file = current_root / 'pending.json'
            current_replace_function = os.replace
            current_call_counter = [0]

            def fail_registry_replacement(current_source_path, current_target_path):
                current_call_counter[0] += 1
                if current_call_counter[0] == 3:
                    raise OSError('injected registry write failure')
                return current_replace_function(current_source_path, current_target_path)

            with patch('os.replace', side_effect=fail_registry_replacement):
                with self.assertRaises(OSError):
                    write_new_sprite_transaction(
                        {current_new_file: b'new sheet', current_registry_file: b'new registry'},
                        current_marker_file, current_root / 'backup',
                    )
            self.assertFalse(current_new_file.exists())
            self.assertEqual(current_registry_file.read_bytes(), b'old registry')
            self.assertFalse(current_marker_file.exists())

    def test_success_writes_new_and_existing_files(self):
        with TemporaryDirectory() as current_directory:
            current_root = Path(current_directory)
            current_new_file = current_root / 'sheet.png'
            current_registry_file = current_root / 'registry.yaml'
            current_registry_file.write_bytes(b'old registry')
            current_marker_file = current_root / 'pending.json'
            write_new_sprite_transaction(
                {current_new_file: b'new sheet', current_registry_file: b'new registry'},
                current_marker_file, current_root / 'backup',
            )
            self.assertEqual(current_new_file.read_bytes(), b'new sheet')
            self.assertEqual(current_registry_file.read_bytes(), b'new registry')
            self.assertFalse(current_marker_file.exists())

    def test_registration_and_duplicate_via_gateway(self):
        import base64
        from io import BytesIO
        import yaml
        from PIL import Image
        from workflow.common.management_gateway import execute_management_command, resolve_management_command
        from workflow.domains.character_animation import sprite_sheet_editor
        with TemporaryDirectory() as current_directory:
            current_root = Path(current_directory)
            current_assets = current_root / 'slime-assets'
            current_frontend = current_root / 'slime-frontend'
            current_assets.mkdir(); current_frontend.mkdir()
            (current_assets / 'asset-registry.yaml').write_text('schema_version: 1\nassets: []\n')
            (current_frontend / 'sprite-assets.lock.yaml').write_text('schema_version: 1\nrepository: slime-assets\nfiles: []\n')
            current_buffer = BytesIO(); Image.new('RGBA', (8, 1), 'red').save(current_buffer, format='PNG')
            current_payload = {'image': base64.b64encode(current_buffer.getvalue()).decode(), 'columns': 4,
                'frames': [{'x': index, 'y': 0, 'width': 1, 'height': 1, 'anchorX': 0, 'anchorY': 0} for index in range(8)]}
            current_request = {'monster': 'slime', 'action': 'idle', 'version': 'v9', 'source': 'community', 'rightsConfirmed': True, 'payload': current_payload}
            with patch.dict(os.environ, {'SLIME_ASSETS_ROOT': str(current_assets)}), patch.object(sprite_sheet_editor, 'SPRITE_SHEET_JOB_ROOT', current_root / 'jobs'):
                self.assertEqual(resolve_management_command('character-animation', 'sheet-register', current_request), ('POST', '/character-animation/sheet/register'))
                current_result = execute_management_command('character-animation', 'sheet-register', current_request)
                self.assertTrue((current_assets / current_result['path']).is_file())
                current_registry = yaml.safe_load((current_assets / 'asset-registry.yaml').read_text())
                current_locks = yaml.safe_load((current_frontend / 'sprite-assets.lock.yaml').read_text())
                self.assertEqual(len(current_registry['assets']), 3)
                self.assertEqual(len(current_locks['files']), 3)
                import hashlib, json
                for current_entry in current_locks['files']:
                    self.assertEqual(hashlib.sha256((current_assets / current_entry['source_path']).read_bytes()).hexdigest(), current_entry['sha256'])
                current_animation = json.loads((current_assets / current_result['metadata']).read_text())
                self.assertEqual(len(current_animation['frames']), 8)
                self.assertEqual(current_animation['frames'][0]['anchor'], {'x': 0, 'y': 0})
                self.assertEqual(sum(frame['durationMs'] for frame in current_animation['clips'][0]['frames']), 1333)
                with self.assertRaisesRegex(ValueError, '등록'):
                    execute_management_command('character-animation', 'sheet-register', current_request)
                self.assertEqual(len(yaml.safe_load((current_assets / 'asset-registry.yaml').read_text())['assets']), 3)
                current_hurt_request = {**current_request, 'action': 'hurt'}
                current_hurt_result = execute_management_command('character-animation', 'sheet-register', current_hurt_request)
                current_hurt_animation = json.loads((current_assets / current_hurt_result['metadata']).read_text())
                self.assertEqual(current_hurt_animation['clips'][0]['action'], 'hurt')
                self.assertFalse(current_hurt_animation['clips'][0]['loop'])
                self.assertEqual(len(yaml.safe_load((current_frontend / 'sprite-assets.lock.yaml').read_text())['files']), 6)
                current_ready_request = {**current_request, 'action': 'ready'}
                current_ready_result = execute_management_command('character-animation', 'sheet-register', current_ready_request)
                current_ready_animation = json.loads((current_assets / current_ready_result['metadata']).read_text())
                self.assertEqual(current_ready_animation['clips'][0]['action'], 'ready')
                self.assertTrue(current_ready_animation['clips'][0]['loop'])
                self.assertEqual(len(yaml.safe_load((current_frontend / 'sprite-assets.lock.yaml').read_text())['files']), 9)

    def test_registration_rolls_back_all_files_when_registry_write_fails(self):
        import base64
        from io import BytesIO
        from PIL import Image
        from workflow.common.management_gateway import execute_management_command
        from workflow.domains.character_animation import sprite_sheet_editor
        with TemporaryDirectory() as current_directory:
            current_root = Path(current_directory)
            current_assets = current_root / 'slime-assets'; current_assets.mkdir()
            current_frontend = current_root / 'slime-frontend'; current_frontend.mkdir()
            current_registry = current_assets / 'asset-registry.yaml'
            current_lock = current_frontend / 'sprite-assets.lock.yaml'
            current_registry.write_text('schema_version: 1\nassets: []\n')
            current_lock.write_text('schema_version: 1\nrepository: slime-assets\nfiles: []\n')
            current_registry_before = current_registry.read_bytes(); current_lock_before = current_lock.read_bytes()
            current_buffer = BytesIO(); Image.new('RGBA', (8, 1), 'red').save(current_buffer, format='PNG')
            current_request = {'monster': 'slime', 'action': 'attack', 'version': 'v8', 'source': 'community', 'rightsConfirmed': True,
                'payload': {'image': base64.b64encode(current_buffer.getvalue()).decode(), 'columns': 4,
                    'frames': [{'x': index, 'y': 0, 'width': 1, 'height': 1, 'anchorX': 0, 'anchorY': 0} for index in range(8)]}}
            current_replace = os.replace
            def fail_registry_replacement(current_source_path, current_target_path):
                if Path(current_target_path) == current_registry:
                    raise OSError('injected registry failure')
                return current_replace(current_source_path, current_target_path)
            with patch.dict(os.environ, {'SLIME_ASSETS_ROOT': str(current_assets)}), patch.object(sprite_sheet_editor, 'SPRITE_SHEET_JOB_ROOT', current_root / 'jobs'), patch('os.replace', side_effect=fail_registry_replacement):
                with self.assertRaises(OSError):
                    execute_management_command('character-animation', 'sheet-register', current_request)
            self.assertEqual(current_registry.read_bytes(), current_registry_before)
            self.assertEqual(current_lock.read_bytes(), current_lock_before)
            self.assertFalse((current_assets / 'assets/sprites/monsters/registered/slime/attack-v8/sheet.png').exists())
            self.assertFalse((current_assets / '.local/content-ledger/sprite-update-pending.json').exists())

    def test_registration_rolls_back_all_files_when_lock_write_fails(self):
        import base64
        from io import BytesIO
        from PIL import Image
        from workflow.common.management_gateway import execute_management_command
        from workflow.domains.character_animation import sprite_sheet_editor
        with TemporaryDirectory() as current_directory:
            current_root = Path(current_directory)
            current_assets = current_root / 'slime-assets'; current_assets.mkdir()
            current_frontend = current_root / 'slime-frontend'; current_frontend.mkdir()
            current_registry = current_assets / 'asset-registry.yaml'
            current_lock = current_frontend / 'sprite-assets.lock.yaml'
            current_registry.write_text('schema_version: 1\nassets: []\n')
            current_lock.write_text('schema_version: 1\nrepository: slime-assets\nfiles: []\n')
            current_registry_before = current_registry.read_bytes(); current_lock_before = current_lock.read_bytes()
            current_buffer = BytesIO(); Image.new('RGBA', (8, 1), 'red').save(current_buffer, format='PNG')
            current_request = {'monster': 'slime', 'action': 'attack', 'version': 'v8', 'source': 'community', 'rightsConfirmed': True,
                'payload': {'image': base64.b64encode(current_buffer.getvalue()).decode(), 'columns': 4,
                    'frames': [{'x': index, 'y': 0, 'width': 1, 'height': 1, 'anchorX': 0, 'anchorY': 0} for index in range(8)]}}
            current_replace = os.replace
            def fail_registry_replacement(current_source_path, current_target_path):
                if Path(current_target_path) == current_lock:
                    raise OSError('injected lock failure')
                return current_replace(current_source_path, current_target_path)
            with patch.dict(os.environ, {'SLIME_ASSETS_ROOT': str(current_assets)}), patch.object(sprite_sheet_editor, 'SPRITE_SHEET_JOB_ROOT', current_root / 'jobs'), patch('os.replace', side_effect=fail_registry_replacement):
                with self.assertRaises(OSError):
                    execute_management_command('character-animation', 'sheet-register', current_request)
            self.assertEqual(current_registry.read_bytes(), current_registry_before)
            self.assertEqual(current_lock.read_bytes(), current_lock_before)
            self.assertFalse((current_assets / 'assets/sprites/monsters/registered/slime/attack-v8/sheet.png').exists())
            self.assertFalse((current_assets / '.local/content-ledger/sprite-update-pending.json').exists())
