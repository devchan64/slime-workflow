"""기존 백업을 변경하지 않고 새 Demucs 이름으로 읽고 복원한다."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workflow.common.model_backup_restore import restore_verified_backup
from workflow.common.model_backup_service import (
    compare_backup_model, latest_model_snapshot, list_backup_models, verify_snapshot_manifest,
)
from workflow.common.model_backup_sync import sync_snapshot
from workflow.common.model_snapshot_offline_restore import list_snapshot_versions, restore_snapshot_offline

CURRENT = 'catalog-demucs'
OLD = 'catalog-heartmula-demucs'
FIRST = 'a' * 32
SECOND = 'b' * 32
DATA = b'original weights'


class DemucsBackupTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        source = root / 'source'
        self.weights = source / 'demucs/weights'
        self.weights.parent.mkdir(parents=True)
        self.weights.write_bytes(DATA)
        self.backup = root / 'backup'
        self.backup.mkdir()
        self.roots = source, self.backup, None
        self.config = root / 'config.json'
        self.config.write_text(json.dumps({'source_path': str(source), 'local_mount_path': str(self.backup)}))

    def old_snapshot(self):
        snapshot = Path(sync_snapshot(CURRENT, FIRST, roots=self.roots)['path'])
        parent = snapshot.parent.rename(snapshot.parent.with_name(OLD))
        manifest = parent / FIRST / '.snapshot.json'
        record = json.loads(manifest.read_text())
        record['model'] = OLD
        manifest.write_text(json.dumps(record))
        return manifest

    def test_old_snapshot_reused_and_restorable_after_new_backup(self):
        manifest = self.old_snapshot()
        original = manifest.read_bytes()
        names = [row['name'] for row in list_backup_models(self.config)['models']]
        self.assertIn(CURRENT, names)
        self.assertNotIn(OLD, names)
        self.assertEqual(latest_model_snapshot(self.backup, CURRENT), manifest.parent)
        comparison = compare_backup_model(CURRENT, self.config, hash_content=True, target='latest_snapshot')
        self.assertEqual(comparison['files'][0]['status'], 'verified')
        checked = verify_snapshot_manifest(CURRENT, self.config, compare_source=True)
        self.assertTrue(checked['local_comparison']['complete'])
        self.assertTrue(sync_snapshot(CURRENT, SECOND, roots=self.roots)['reused'])
        self.weights.write_bytes(b'changed')
        new = Path(sync_snapshot(OLD, SECOND, roots=self.roots)['path'])
        self.assertEqual(new.parent.name, CURRENT)
        self.assertEqual(latest_model_snapshot(self.backup, OLD), new)
        versions = list_snapshot_versions(CURRENT, roots=self.roots)
        self.assertEqual([row['snapshot_id'] for row in versions], [FIRST, SECOND])
        self.weights.unlink()
        self.weights.parent.rmdir()
        restore_snapshot_offline(CURRENT, snapshot_id=FIRST, roots=self.roots)
        self.assertEqual(self.weights.read_bytes(), DATA)
        self.assertEqual(manifest.read_bytes(), original)

    def test_wrong_manifest_model_is_rejected(self):
        manifest = self.old_snapshot()
        manifest.write_text(manifest.read_text().replace(OLD, CURRENT))
        self.assertEqual(list_snapshot_versions(CURRENT, roots=self.roots)[0]['state'], 'unavailable')
        self.weights.unlink()
        self.weights.parent.rmdir()
        with self.assertRaises(ValueError):
            restore_snapshot_offline(CURRENT, snapshot_id=FIRST, roots=self.roots)
        self.assertFalse(self.weights.exists())

    def test_individual_file_from_each_previous_layout(self):
        self.weights.unlink()
        for folder in ('audio/heartmula/demucs', 'models/audio/heartmula/demucs', 'music/music-heartmula/demucs'):
            with self.subTest(folder=folder), patch('workflow.common.model_backup_restore.CONFIG_PATH', self.config):
                old = self.backup / folder / 'weights'
                old.parent.mkdir(parents=True)
                old.write_bytes(DATA)
                self.assertTrue(restore_verified_backup(self.weights, hashlib.sha256(DATA).hexdigest()))
                self.assertEqual(self.weights.read_bytes(), DATA)
                old.unlink()
                self.weights.unlink()
