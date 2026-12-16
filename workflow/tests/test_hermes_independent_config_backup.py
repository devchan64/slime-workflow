import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workflow.domains.hermes_agent.independent_config_selection import (
    SELECTION_FILE, clear_config_selection, create_config_backup, preview_config_backup,
    read_config_for_launch, select_config_backup,
)


class IndependentConfigBackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / 'home'
        self.home.mkdir(mode=0o700)
        self.config = self.home / 'config.yaml'
        self.original = ('# operator formatting\ndesktop: {auto_continue: {enabled: false}}\n'
                         'model: {name: old}\nsecret: very-private-value\n')
        self.config.write_text(self.original)

    def test_backup_preview_select_and_rollback_preserve_both_versions(self):
        first = create_config_backup(self.home)
        second = create_config_backup(self.home)
        self.assertFalse(first['duplicate'])
        self.assertTrue(second['duplicate'])
        backup = self.home / '.slime-config-backups' / (first['backup_sha256'] + '.yaml')
        self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
        self.config.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: current}\nsecret: current-private\n')
        current = self.config.read_bytes()
        preview = preview_config_backup(self.home, first['backup_sha256'])
        self.assertEqual(preview['state'], 'prepared')
        self.assertEqual(preview['changed_paths'], [['model', 'name'], ['secret']])
        self.assertNotIn('private-value', json.dumps(preview))
        selected = select_config_backup(self.home, first['backup_sha256'], preview['current_sha256'], preview['selection_revision'])
        self.assertFalse(selected['duplicate'])
        with self.assertRaises(ValueError):
            select_config_backup(self.home, first['backup_sha256'], preview['current_sha256'], preview['selection_revision'])
        effective, info = read_config_for_launch(self.home)
        self.assertEqual(info['source'], 'backup')
        self.assertEqual(effective, self.original.encode())
        self.assertEqual(self.config.read_bytes(), current)
        clear_config_selection(self.home, selected['selection_sha256'])
        restored, info = read_config_for_launch(self.home)
        self.assertEqual(info['state'], 'original')
        self.assertEqual(restored, current)

    def test_changed_source_or_backup_blocks_without_fallback(self):
        saved = create_config_backup(self.home)
        self.config.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: current}\n')
        preview = preview_config_backup(self.home, saved['backup_sha256'])
        select_config_backup(self.home, saved['backup_sha256'], preview['current_sha256'], preview['selection_revision'])
        original_current = self.config.read_bytes()
        self.config.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: changed}\n')
        with self.assertRaises(ValueError):
            read_config_for_launch(self.home)
        self.config.write_bytes(original_current)
        backup = self.home / '.slime-config-backups' / (saved['backup_sha256'] + '.yaml')
        backup.write_text('tampered')
        with self.assertRaises(ValueError):
            read_config_for_launch(self.home)
        self.assertTrue((self.home / SELECTION_FILE).exists())
        self.assertEqual(self.config.read_bytes(), original_current)

    def test_invalid_backup_is_preserved_but_cannot_be_selected(self):
        self.config.write_text('desktop: {auto_continue: {enabled: true}}\n')
        backup = create_config_backup(self.home)
        self.config.write_text(self.original)
        preview = preview_config_backup(self.home, backup['backup_sha256'])
        self.assertEqual(preview['reason'], 'backup_policy_invalid')
        with self.assertRaises(ValueError):
            select_config_backup(self.home, backup['backup_sha256'], preview['current_sha256'], preview['selection_revision'])
        self.assertFalse((self.home / SELECTION_FILE).exists())

    def test_old_rollback_receipt_cannot_clear_new_backup_selection(self):
        saved = create_config_backup(self.home)
        self.config.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: current}\n')
        preview = preview_config_backup(self.home, saved['backup_sha256'])
        first = select_config_backup(self.home, saved['backup_sha256'], preview['current_sha256'], preview['selection_revision'])
        clear_config_selection(self.home, first['selection_sha256'])
        with self.assertRaises(ValueError):
            select_config_backup(self.home, saved['backup_sha256'], preview['current_sha256'], preview['selection_revision'])
        self.assertEqual(read_config_for_launch(self.home)[1]['state'], 'original')
        preview = preview_config_backup(self.home, saved['backup_sha256'])
        second = select_config_backup(self.home, saved['backup_sha256'], preview['current_sha256'], preview['selection_revision'])
        self.assertNotEqual(first['selection_sha256'], second['selection_sha256'])
        with self.assertRaises(ValueError):
            clear_config_selection(self.home, first['selection_sha256'])
        self.assertEqual(read_config_for_launch(self.home)[1]['source'], 'backup')

    def test_concurrent_change_during_backup_is_refused(self):
        lstat = Path.lstat
        changed = self.original + 'operator_change: true\n'
        def concurrent_change(path, *args, **kwargs):
            if path == self.config:
                self.config.write_text(changed)
            return lstat(path, *args, **kwargs)
        with patch.object(Path, 'lstat', autospec=True, side_effect=concurrent_change):
            with self.assertRaises(ValueError):
                create_config_backup(self.home)
        self.assertEqual(self.config.read_text(), changed)
        self.assertFalse((self.home / '.slime-config-backups').exists())
