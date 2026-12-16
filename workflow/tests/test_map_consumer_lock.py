"""공식 기본 잠금과 별도 소비자 잠금의 선택 계약을 확인한다."""
import os
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import yaml

from workflow.common.map_consumer_lock import resolve_map_consumer_lock
from workflow.domains.map_assets.source_consistency import inspect_hermes_map_sources
from workflow.maintenance.create_map_consumer_lock import create_registered_map_lock


class MapConsumerLockTests(TestCase):
    def test_default_official_consumer_lock(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(resolve_map_consumer_lock(Path('/workspace/slime-assets')),
                             Path('/workspace/slime-server-private/map-data.lock.yaml'))

    def test_explicit_public_consumer_lock(self):
        with patch.dict(os.environ, {'SLIME_MAP_CONSUMER_LOCK': '/public/map-data.lock.yaml'}):
            self.assertEqual(resolve_map_consumer_lock(Path('/workspace/slime-assets')),
                             Path('/public/map-data.lock.yaml'))

    def test_invalid_consumer_lock_does_not_fall_back(self):
        for current_invalid_path in ('', 'relative/map-data.lock.yaml'):
            with patch.dict(os.environ, {'SLIME_MAP_CONSUMER_LOCK': current_invalid_path}):
                with self.assertRaisesRegex(ValueError, '절대 경로'):
                    resolve_map_consumer_lock(Path('/workspace/slime-assets'))

    def test_create_lock_rejects_changed_source_and_existing_output(self):
        with TemporaryDirectory() as current_directory_name:
            current_root = Path(current_directory_name)
            current_asset_root = current_root / 'slime-assets'
            current_map_path = current_asset_root / 'assets/maps/example.yaml'
            current_map_path.parent.mkdir(parents=True)
            current_map_path.write_text('data: {}\n')
            current_relative_path = 'assets/maps/example.yaml'
            current_map_digest = hashlib.sha256(current_map_path.read_bytes()).hexdigest()
            current_asset_registry = {'schema_version': 1, 'assets': [{'managementId': 'map-example', 'version': '1',
                'path': current_relative_path, 'sha256': current_map_digest, 'source': {}}]}
            (current_asset_root / 'registration-fixture.yaml').write_text(yaml.safe_dump(current_asset_registry))
            current_lock_path = current_root / 'map-data.lock.yaml'
            create_registered_map_lock(current_asset_root, current_lock_path)
            self.assertEqual(inspect_hermes_map_sources(current_asset_root, current_lock_path)['status'], 'matched')
            with self.assertRaises(FileExistsError):
                create_registered_map_lock(current_asset_root, current_lock_path)
            current_map_path.write_text('data: {changed: true}\n')
            with self.assertRaisesRegex(ValueError, '해시 불일치'):
                create_registered_map_lock(current_asset_root, current_root / 'second.lock.yaml')

from workflow.tests.registration_fixture import setUpModule
