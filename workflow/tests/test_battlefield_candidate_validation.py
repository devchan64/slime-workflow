"""전투필드 후보의 DB·게임 서버 기준 불일치를 저장 전에 감지한다."""
import json
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from workflow.domains.map_assets.battlefield_validation import validate_battlefield_candidate_sources
from workflow.domains.map_assets.map_ledger_save import save_published_map_changes


class BattlefieldCandidateValidationTests(unittest.TestCase):
    def test_rejected_candidate_never_reaches_map_save(self):
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_asset_root = Path(current_directory_name)
            current_relative_name = 'terrain/battlefields/example.yaml'
            current_source_path = current_asset_root / 'assets/maps' / current_relative_name
            current_source_path.parent.mkdir(parents=True)
            current_source_path.write_text('original')
            current_lock_path = current_asset_root / 'consumer.lock'
            current_lock_path.write_text('lock')
            current_registration_path = current_asset_root / 'registration.yaml'
            current_registration_path.write_text('registry')
            current_manifest_bytes = b'manifest'
            current_request_record = {'expectedGeneration': 8, 'requestId': 'test', 'documents': [
                {'path': current_relative_name, 'revision': 1, 'document': {'managementId': 'field', 'data': {}}}]}
            current_module_path = 'workflow.domains.map_assets.map_ledger_save.'
            with patch(current_module_path + 'configured_map_repository', return_value=current_asset_root), \
                 patch(current_module_path + 'read_map_ledger', return_value=({}, {current_relative_name: 1}, current_manifest_bytes)), \
                 patch(current_module_path + 'read_map_publication', return_value=sha256(current_manifest_bytes).hexdigest()), \
                 patch(current_module_path + 'resolve_map_consumer_lock', return_value=current_lock_path), \
                 patch(current_module_path + 'inspect_hermes_map_sources', return_value={'status': 'matched'}), \
                 patch(current_module_path + 'RegistrationEdit.open', return_value=current_registration_path), \
                 patch('workflow.domains.map_assets.battlefield_validation.resolve_battlefield_validation_connection', return_value=('http://localhost', '/secret')), \
                 patch('workflow.domains.map_assets.battlefield_validation.validate_battlefield_candidate_sources', side_effect=ValueError('invalid candidate')), \
                 patch(current_module_path + 'execute_content_api_request') as current_save_request:
                with self.assertRaisesRegex(ValueError, 'invalid candidate'):
                    save_published_map_changes(current_asset_root, 'example', current_request_record)
                current_save_request.assert_not_called()

    def test_db_properties_server_hash_and_generation_must_match(self):
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_asset_root = Path(current_directory_name)
            current_property_path = current_asset_root / 'assets/maps/sprite-display-properties.yaml'
            current_property_path.parent.mkdir(parents=True)
            current_property_values = {'anchorX': 0.5, 'billboardBlocksMovement': False}
            current_property_catalog = {'fern-v1': current_property_values}
            current_property_path.write_text(json.dumps({'managementId': 'properties', 'data': current_property_catalog}))
            current_property_hash = sha256(json.dumps(current_property_catalog, ensure_ascii=False, sort_keys=True,
                separators=(',', ':'), allow_nan=False).encode()).hexdigest()
            current_document_record = {'managementId': 'field', 'data': {'objects': [{'textureKey': 'fern-v1'}]}}
            current_asset_response = {'assetId': 'fern-v1', 'retired': False, 'properties': current_property_values}
            current_server_response = {'valid': True, 'propertiesSha256': current_property_hash}
            current_status_response = {'generation': 8}
            with patch('workflow.domains.map_assets.battlefield_validation.execute_content_api_request',
                       side_effect=[current_asset_response, current_server_response, current_status_response]):
                validate_battlefield_candidate_sources(current_asset_root, current_document_record, 8, 'http://localhost', '/secret')
            for current_responses in (
                    [current_asset_response | {'properties': {'anchorX': 0.9}}],
                    [current_asset_response, current_server_response | {'propertiesSha256': '0' * 64}],
                    [current_asset_response, current_server_response, {'generation': 9}]):
                with self.subTest(responses=current_responses), patch(
                        'workflow.domains.map_assets.battlefield_validation.execute_content_api_request', side_effect=current_responses):
                    with self.assertRaises(ValueError):
                        validate_battlefield_candidate_sources(current_asset_root, current_document_record, 8, 'http://localhost', '/secret')
            def change_property_during_validation(current_method, current_path, current_payload=None, **current_options):
                if current_method == 'GET':
                    return current_asset_response
                current_property_path.write_text(json.dumps({'managementId': 'properties', 'data': {}}))
                return current_server_response
            with patch('workflow.domains.map_assets.battlefield_validation.execute_content_api_request',
                       side_effect=change_property_during_validation):
                with self.assertRaisesRegex(ValueError, '검증 중 공용 빌보드 속성이 변경'):
                    validate_battlefield_candidate_sources(current_asset_root, current_document_record, 8, 'http://localhost', '/secret')
