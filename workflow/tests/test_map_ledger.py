"""DB와 원장·실행 파일의 발행 경계를 검증한다."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import yaml

from workflow.common.map_ledger import canonical_map_bytes, project_registered_maps, read_map_ledger


class MapProjectionTests(unittest.TestCase):
    def setUp(self):
        current_temporary_root = TemporaryDirectory()
        self.addCleanup(current_temporary_root.cleanup)
        self.current_asset_root = Path(current_temporary_root.name)
        self.current_registry_record = {'assets': [{'path': 'assets/maps/terrain/index.yaml'},
                                                  {'path': 'assets/maps/battlefield_encounters.yaml'}]}
        self.current_map_files = {
            'maps/shared/terrain-index.yaml': {'terrain/index.yaml': {
                'managementId': 'index', 'revision': 1, 'data': {'includes': {'battlefields': {}}}}},
            'maps/battlefields/spare.yaml': {'terrain/battlefields/spare.yaml': {
                'managementId': 'spare', 'revision': 1, 'data': {'rows': 12}}},
            'maps/shared/encounters.yaml': {'battlefield_encounters.yaml': {
                'managementId': 'encounters', 'revision': 2, 'data': {'maps': {}, 'mapBattlefields': {}}}},
            'maps/encounters/lake.yaml': {'maps': 'shore', 'mapBattlefields': []}}
        self.write_map_files()

    def write_map_files(self):
        current_file_hashes = {}
        for current_file_name, current_file_data in self.current_map_files.items():
            current_file_path = self.current_asset_root / 'ledger' / current_file_name
            current_file_path.parent.mkdir(exist_ok=True, parents=True)
            current_file_bytes = yaml.safe_dump(current_file_data).encode()
            current_file_path.write_bytes(current_file_bytes)
            current_file_hashes[current_file_name] = sha256(current_file_bytes).hexdigest()
        current_manifest_record = {'schemaVersion': 3, 'actors': {}, 'tables': {
            'map_documents': {'count': 3, 'files': current_file_hashes}}}
        current_manifest_record['generation'] = sha256(canonical_map_bytes(current_manifest_record)).hexdigest()
        (self.current_asset_root / 'ledger/manifest.yaml').write_text(yaml.safe_dump(current_manifest_record))
        current_document_records, current_revision_records, _ = read_map_ledger(self.current_asset_root)
        self.current_export_record = {'mapDocuments': current_document_records, 'mapRevisions': current_revision_records}

    def test_only_registered_documents(self):
        current_projected_documents, _ = project_registered_maps(
            self.current_asset_root, self.current_export_record, self.current_registry_record)
        self.assertEqual(set(current_projected_documents), {'terrain/index.yaml', 'battlefield_encounters.yaml'})
        self.assertEqual(current_projected_documents['battlefield_encounters.yaml']['data'],
                         {'maps': {'lake': 'shore'}, 'mapBattlefields': {'lake': []}})
        self.current_map_files['maps/shared/terrain-index.yaml']['terrain/index.yaml']['data']['includes']['battlefields']['spare'] = 'battlefields/spare.yaml'
        self.write_map_files()
        with self.assertRaisesRegex(ValueError, '등록 누락'):
            project_registered_maps(self.current_asset_root, self.current_export_record, self.current_registry_record)

    def test_reject_changed_snapshot_and_tampering(self):
        current_changed_payload = deepcopy(self.current_export_record)
        current_changed_payload['mapRevisions']['terrain/index.yaml'] += 1
        with self.assertRaisesRegex(ValueError, 'revision'):
            project_registered_maps(self.current_asset_root, current_changed_payload, self.current_registry_record)
        current_document_path = self.current_asset_root / 'ledger/maps/battlefields/spare.yaml'
        current_document_path.write_bytes(current_document_path.read_bytes() + b'\n')
        with self.assertRaisesRegex(ValueError, '해시'):
            read_map_ledger(self.current_asset_root)


class DisplayPropertyConsumerTests(unittest.TestCase):
    def test_update_frontend_hash_only_and_reject_divergence(self):
        from workflow.domains.map_assets.display_lock import DISPLAY_PROPERTY_PATH, prepare_display_lock
        with TemporaryDirectory() as current_directory_name:
            current_asset_root = Path(current_directory_name) / 'slime-assets'
            current_property_path = current_asset_root / DISPLAY_PROPERTY_PATH
            current_frontend_lock = current_asset_root.parent / 'slime-frontend/sprite-assets.lock.yaml'
            current_frontend_lock.parent.mkdir()
            current_original_files = {current_property_path: b'old'}
            current_pending_files = {current_property_path: b'new'}
            current_old_hash = sha256(b'old').hexdigest()
            current_new_hash = sha256(b'new').hexdigest()
            current_record_data = dict(path=DISPLAY_PROPERTY_PATH, source_path=DISPLAY_PROPERTY_PATH, sha256=current_old_hash)
            current_original_bytes = b'# preserve\n' + yaml.safe_dump(
                dict(schema_version=1, repository='slime-assets', files=[current_record_data])).encode()
            current_frontend_lock.write_bytes(current_original_bytes)
            prepare_display_lock(current_asset_root, current_original_files, current_pending_files)
            self.assertEqual(current_original_files[current_frontend_lock], current_original_bytes)
            self.assertEqual(current_pending_files[current_frontend_lock],
                             current_original_bytes.replace(current_old_hash.encode(), current_new_hash.encode()))
            current_frontend_lock.write_bytes(current_pending_files[current_frontend_lock])
            with self.assertRaisesRegex(ValueError, '잠금 변경'):
                prepare_display_lock(current_asset_root, current_original_files, current_pending_files)
            del current_original_files[current_frontend_lock]
            del current_pending_files[current_frontend_lock]
            with self.assertRaisesRegex(ValueError, '잠금 불일치'):
                prepare_display_lock(current_asset_root, current_original_files, current_pending_files)
