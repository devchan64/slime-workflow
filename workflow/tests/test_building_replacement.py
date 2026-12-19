"""동일 ID의 건물 교체와 동시 수정·복원 계약."""
import base64
from hashlib import sha256
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
import yaml

from workflow.common.asset_registrations import RegistrationEdit
from workflow.common.management_gateway import resolve_management_command
from workflow.domains.map_assets import building_replacement as replacement_service


def make_image_bytes(pixel_red_value):
    candidate_image_file = Image.new('RGBA', (8, 8))
    candidate_image_file.putpixel((3, 3), (pixel_red_value, 20, 30, 255))
    candidate_image_stream = io.BytesIO()
    candidate_image_file.save(candidate_image_stream, format='PNG')
    return candidate_image_stream.getvalue()


class BuildingReplacementTests(unittest.TestCase):
    def setUp(self):
        asset_test_root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.current_asset_root = asset_test_root/'slime-assets'
        self.original_image_path = self.current_asset_root/'assets/buildings/town-test-v1.png'
        self.original_image_path.parent.mkdir(parents=True)
        self.original_image_bytes = make_image_bytes(10)
        self.original_image_path.write_bytes(self.original_image_bytes)
        self.original_image_hash = sha256(self.original_image_bytes).hexdigest()
        self.current_lock_path = asset_test_root/'slime-frontend/sprite-assets.lock.yaml'
        self.current_lock_path.parent.mkdir()
        self.enterContext(patch.dict('os.environ', SLIME_FRONTEND_ROOT=str(self.current_lock_path.parent)))
        self.original_lock_bytes = ('schema_version: 1\nrepository: slime-assets\nfiles:\n'
            '- source_path: assets/buildings/town-test-v1.png\n  sha256: '+self.original_image_hash+
            '\n- source_path: assets/buildings/town-other-v1.png\n  sha256: '+self.original_image_hash+'\n').encode()
        self.current_lock_path.write_bytes(self.original_lock_bytes)
        self.current_registry_row = dict(path='assets/buildings/town-test-v1.png', sha256=self.original_image_hash,
                                         width=8, height=8, source={}, version='v1', managementId='image.scenery.town-test-v1')
        self.current_catalog_data = dict(generation=1, assets=[dict(texture='town-test-v1', imageSha256=self.original_image_hash,
            maps=[dict(map='town', width=3, height=3, contentWidth=.9)], properties=dict(anchorX=.5, anchorY=.9))])
        self.enterContext(patch.object(replacement_service, 'load_registered_tiles', return_value=(self.current_asset_root, {})))
        self.enterContext(patch.object(replacement_service, 'load_building_editor_catalog', return_value=self.current_catalog_data))
        self.enterContext(patch.object(RegistrationEdit, 'read_image_catalog', side_effect=lambda: (dict(assets=[self.current_registry_row.copy()]), set())))
        self.write_registry_text = self.enterContext(patch.object(RegistrationEdit, 'write_text'))
        self.current_request_data = dict(texture='town-test-v1', imageBase64=base64.b64encode(make_image_bytes(90)).decode())

    def review_current_candidate(self):
        return replacement_service.replace_building_image(self.current_request_data, preview_only_mode=True)

    def save_current_candidate(self, current_review_record):
        return replacement_service.replace_building_image(dict(self.current_request_data, reviewSha256=current_review_record['reviewSha256']), preview_only_mode=False)

    def assert_original_files(self):
        self.assertEqual(self.original_image_path.read_bytes(), self.original_image_bytes)
        self.assertEqual(self.current_lock_path.read_bytes(), self.original_lock_bytes)

    def test_preview_save_and_backup(self):
        current_review_record = self.review_current_candidate()
        self.assert_original_files()
        self.write_registry_text.assert_not_called()
        self.assertEqual(len(current_review_record['maps']), 1)
        current_save_result = self.save_current_candidate(current_review_record)
        self.assertEqual(self.original_image_path.read_bytes(), make_image_bytes(90))
        replacement_backup_path = self.current_asset_root/'.local/content-ledger/building-replacements'/current_save_result['backupId']
        self.assertEqual((replacement_backup_path/'original.png').read_bytes(), self.original_image_bytes)
        self.assertEqual(json.loads((replacement_backup_path/'registration.json').read_bytes()), self.current_registry_row)
        updated_registry_row = json.loads(self.write_registry_text.call_args.args[0])['assets'][0]
        updated_image_hash = sha256(make_image_bytes(90)).hexdigest()
        self.assertEqual(updated_registry_row, dict(self.current_registry_row, sha256=updated_image_hash))
        self.assertEqual(self.current_lock_path.read_bytes(), self.original_lock_bytes.replace(self.original_image_hash.encode(), updated_image_hash.encode(), 1))

    def test_stale_review_and_changed_candidate(self):
        current_review_record = self.review_current_candidate()
        self.current_catalog_data['generation'] += 1
        with self.assertRaises(ValueError):
            self.save_current_candidate(current_review_record)
        self.current_catalog_data['generation'] -= 1
        self.current_request_data['imageBase64'] = base64.b64encode(make_image_bytes(42)).decode()
        with self.assertRaises(ValueError):
            self.save_current_candidate(current_review_record)
        self.assert_original_files()
        self.write_registry_text.assert_not_called()

    def test_registration_rejection_restores_both_files(self):
        self.write_registry_text.side_effect = ValueError('거절')
        with self.assertRaisesRegex(ValueError, '거절'):
            self.save_current_candidate(self.review_current_candidate())
        self.assert_original_files()

    def test_reject_invalid_target_and_payload(self):
        for invalid_request_data in [dict(texture='ward-tower-v1'), dict(texture='town-missing-v1'),
                                     dict(imageBase64='!'), dict(imageBase64=base64.b64encode(self.original_image_bytes).decode()),
                                     dict(extra=True)]:
            with self.subTest(fields=list(invalid_request_data)), self.assertRaises(ValueError):
                replacement_service.replace_building_image({**self.current_request_data, **invalid_request_data}, preview_only_mode=True)
        self.assert_original_files()

    def test_replacement_cli_forwards_file_and_review(self):
        from workflow.common.management_gateway import execute_gateway_arguments
        candidate_file_path = self.current_asset_root/'candidate.png'
        candidate_file_path.write_bytes(make_image_bytes(90))
        common_cli_arguments = ['--texture', 'town-test-v1', '--image-file', str(candidate_file_path)]
        with patch('workflow.common.management_gateway.execute_management_command', return_value={}) as current_gateway_command, patch('sys.stdout', new=io.StringIO()):
            execute_gateway_arguments('map-assets', ['--server-url', 'http://127.0.0.1:8771', 'building-replace-preview', *common_cli_arguments])
            current_gateway_command.assert_called_once_with('map-assets', 'building-replace-preview', self.current_request_data, 'http://127.0.0.1:8771')
            execute_gateway_arguments('map-assets', ['--server-url', 'http://127.0.0.1:8771', 'building-replace', *common_cli_arguments, '--review-sha256', 'e'*64])
            current_gateway_command.assert_called_with('map-assets', 'building-replace', dict(self.current_request_data, reviewSha256='e'*64), 'http://127.0.0.1:8771')

    def test_disk_change_after_review_blocks_save(self):
        current_review_record = self.review_current_candidate()
        self.original_image_path.write_bytes(make_image_bytes(80))
        with self.assertRaises(ValueError):
            self.save_current_candidate(current_review_record)
        self.assertEqual(self.original_image_path.read_bytes(), make_image_bytes(80))
        self.write_registry_text.assert_not_called()

    def test_gateway_command_routes(self):
        for current_command_name in ('building-replace-preview','building-replace'):
            self.assertEqual(resolve_management_command('map-assets', current_command_name, {}),
                             ('POST','/map-assets/editor-'+current_command_name))
