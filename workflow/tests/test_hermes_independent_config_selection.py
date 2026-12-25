import json
import fcntl
import os
from pathlib import Path
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import yaml

from workflow.domains.hermes_agent.independent_config_selection import (
    REQUIRED_FILE, SELECTION_FILE, clear_config_selection, create_config_backup, preview_config_backup,
    preview_config_candidate, read_config_for_launch, select_config_backup, select_config_candidate,
)
from workflow.domains.hermes_agent.runtime_home import apply_runtime_defaults


class IndependentConfigSelectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.home, self.defaults = self.root / 'home', self.root / 'defaults'
        self.defaults.mkdir()
        self.template = self.defaults / 'config.yaml'
        self.template.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: old, temperature: 1}\n')
        apply_runtime_defaults(self.home, self.defaults)
        self.config = self.home / 'config.yaml'
        self.config.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: old, temperature: 2}\nsecret: private-value\n')
        self.template.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: new, temperature: 1}\n')
        preview = preview_config_candidate(self.home, self.defaults)
        self.expected = {key: preview[key] for key in ('base_sha256', 'current_sha256', 'desired_sha256', 'candidate_sha256')}
        self.revision = preview['selection_revision']

    def select(self):
        return select_config_candidate(self.home, self.expected, self.revision, self.defaults)

    def test_selection_launch_and_rollback_keep_operator_original(self):
        original = self.config.read_bytes()
        selected = self.select()
        self.assertEqual(selected['state'], 'selected')
        self.assertFalse(selected['duplicate'])
        with self.assertRaises(ValueError):
            self.select()
        record = (self.home / SELECTION_FILE).read_text()
        self.assertNotIn('private-value', record)
        candidate, info = read_config_for_launch(self.home, self.defaults)
        self.assertEqual(info['state'], 'selected')
        self.assertEqual(yaml.safe_load(candidate)['model'], {'name': 'new', 'temperature': 2})
        self.assertEqual(yaml.safe_load(candidate)['secret'], 'private-value')
        self.assertEqual(self.config.read_bytes(), original)
        with self.assertRaises(ValueError):
            clear_config_selection(self.home, '0' * 64)
        self.assertEqual(clear_config_selection(self.home, selected['selection_sha256']), {'state': 'cleared'})
        self.assertTrue(clear_config_selection(self.home, selected['selection_sha256'])['duplicate'])
        restored, info = read_config_for_launch(self.home, self.defaults)
        self.assertEqual(info, {'state': 'original'})
        self.assertEqual(restored, original)

    def test_changed_source_template_or_candidate_refuses_selection_and_launch(self):
        selected = self.select()
        for target, data in ((self.config, 'desktop: {auto_continue: {enabled: false}}\nmodel: {name: changed}\n'),
                             (self.template, 'desktop: {auto_continue: {enabled: false}}\nmodel: {name: changed}\n'),
                             (self.home / '.slime-config-proposals' / (self.expected['candidate_sha256'] + '.yaml'), 'tampered')):
            before = target.read_bytes()
            with self.subTest(target=target):
                target.write_text(data)
                with self.assertRaises(ValueError):
                    read_config_for_launch(self.home, self.defaults)
                target.write_bytes(before)
        self.assertEqual(clear_config_selection(self.home, selected['selection_sha256'])['state'], 'cleared')
        self.config.write_text('desktop: {auto_continue: {enabled: false}}\nmodel: {name: changed}\n')
        with self.assertRaises(ValueError):
            self.select()
        self.assertEqual(json.loads((self.home / SELECTION_FILE).read_text())['state'], 'original')

    def test_selection_is_serialized_and_does_not_expose_contents(self):
        def attempt():
            try:
                return self.select()
            except ValueError:
                return {'state': 'stale'}
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [future.result() for future in (pool.submit(attempt), pool.submit(attempt))]
        self.assertEqual(sorted(result['state'] for result in results), ['selected', 'stale'])
        self.assertNotIn('private-value', json.dumps(results))
        self.assertEqual((self.home / SELECTION_FILE).stat().st_mode & 0o777, 0o600)

    def test_corrupt_or_symlinked_selection_never_falls_back(self):
        self.select()
        selection = self.home / SELECTION_FILE
        selection.write_text('{}')
        with self.assertRaises(ValueError):
            read_config_for_launch(self.home, self.defaults)
        selection.unlink()
        target = self.root / 'target'
        target.write_text('preserve')
        selection.symlink_to(target)
        with self.assertRaises(OSError):
            read_config_for_launch(self.home, self.defaults)
        self.assertEqual(target.read_text(), 'preserve')

    def test_preview_refuses_lost_or_corrupt_selection_record(self):
        self.select()
        record = self.home / SELECTION_FILE
        record.write_text('{}')
        with self.assertRaises(ValueError):
            preview_config_candidate(self.home, self.defaults)
        record.unlink()
        with self.assertRaises(ValueError):
            preview_config_candidate(self.home, self.defaults)

    def test_preview_reads_candidate_and_selection_under_same_lock(self):
        from workflow.domains.hermes_agent import independent_config_selection as selection
        revision = selection._selection_revision_locked
        def check_lock(home):
            fd = os.open(home / '.slime-defaults.lock', os.O_RDWR)
            try:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return revision(home)
            finally:
                os.close(fd)
        with patch.object(selection, '_selection_revision_locked', side_effect=check_lock):
            result = preview_config_candidate(self.home, self.defaults)
        self.assertIsNone(result['selection_revision'])

    def test_backup_selection_and_rollback_invalidates_old_template_preview(self):
        backup = create_config_backup(self.home)
        backup_preview = preview_config_backup(self.home, backup['backup_sha256'])
        selected = select_config_backup(self.home, backup['backup_sha256'],
                                        backup_preview['current_sha256'], backup_preview['selection_revision'])
        clear_config_selection(self.home, selected['selection_sha256'])
        with self.assertRaisesRegex(ValueError, '선택이 비교 후 변경'):
            self.select()
        self.assertEqual(read_config_for_launch(self.home, self.defaults)[1]['state'], 'original')
        self.revision = preview_config_candidate(self.home, self.defaults)['selection_revision']
        self.assertEqual(self.select()['state'], 'selected')

    def test_edit_after_preview_blocks_selection_without_overwriting_edit(self):
        from workflow.domains.hermes_agent import independent_config_selection as selection
        original_preview = selection.preview_config_update
        changed = 'desktop: {auto_continue: {enabled: false}}\nmodel: {name: operator-later}\n'
        def concurrent_edit(home, defaults):
            result = original_preview(home, defaults)
            self.config.write_text(changed)
            return result
        with patch.object(selection, 'preview_config_update', side_effect=concurrent_edit):
            with self.assertRaises(ValueError):
                self.select()
        self.assertEqual(self.config.read_text(), changed)
        self.assertFalse((self.home / SELECTION_FILE).exists())

    def test_lost_selection_never_silently_reverts_to_original(self):
        self.select()
        (self.home / SELECTION_FILE).unlink()
        with self.assertRaises(ValueError):
            read_config_for_launch(self.home, self.defaults)
        with self.assertRaises(ValueError):
            self.select()
        self.assertTrue((self.home / REQUIRED_FILE).is_file())

    def test_lost_clear_record_also_blocks_launch(self):
        selected = self.select()
        clear_config_selection(self.home, selected['selection_sha256'])
        (self.home / SELECTION_FILE).unlink()
        with self.assertRaises(ValueError):
            read_config_for_launch(self.home, self.defaults)

    def test_failure_after_guard_creation_leaves_launch_blocked(self):
        from workflow.domains.hermes_agent import independent_config_selection as selection
        write_new = selection._write_new
        def fail_selection(path, data):
            if path.name == SELECTION_FILE:
                raise OSError('fixture failure before selection')
            return write_new(path, data)
        with patch.object(selection, '_write_new', side_effect=fail_selection):
            with self.assertRaises(OSError):
                self.select()
        self.assertTrue((self.home / REQUIRED_FILE).exists())
        self.assertFalse((self.home / SELECTION_FILE).exists())
        with self.assertRaises(ValueError):
            read_config_for_launch(self.home, self.defaults)

    def test_retry_clear_after_sync_failure_resyncs_tombstone(self):
        from workflow.domains.hermes_agent import independent_config_selection as selection
        selected = self.select()
        sync_home = selection._sync_home
        calls = [0]
        def fail_after_replace(home):
            calls[0] += 1
            if calls[0] == 2:
                raise OSError('fixture directory sync failure')
            return sync_home(home)
        with patch.object(selection, '_sync_home', side_effect=fail_after_replace):
            with self.assertRaises(OSError):
                clear_config_selection(self.home, selected['selection_sha256'])
        self.assertEqual(json.loads((self.home / SELECTION_FILE).read_text())['state'], 'original')
        with patch.object(selection, '_sync_home', wraps=sync_home) as sync:
            self.assertTrue(clear_config_selection(self.home, selected['selection_sha256'])['duplicate'])
        self.assertGreaterEqual(sync.call_count, 1)
        self.assertEqual(read_config_for_launch(self.home, self.defaults)[1], {'state': 'original'})

    def test_stale_clear_cannot_cancel_a_new_selection_of_the_same_candidate(self):
        first = self.select()
        clear_config_selection(self.home, first['selection_sha256'])
        with self.assertRaises(ValueError):
            self.select()
        self.assertEqual(read_config_for_launch(self.home, self.defaults)[1]['state'], 'original')
        self.revision = preview_config_candidate(self.home, self.defaults)['selection_revision']
        second = self.select()
        self.assertFalse(second['duplicate'])
        self.assertNotEqual(first['selection_sha256'], second['selection_sha256'])
        with self.assertRaises(ValueError):
            clear_config_selection(self.home, first['selection_sha256'])
        self.assertEqual(read_config_for_launch(self.home, self.defaults)[1]['state'], 'selected')

    def test_existing_v1_selection_acquires_guard_on_read(self):
        from workflow.domains.hermes_agent.runtime_home import _write_new
        legacy = {'version': 1, **self.expected}
        raw = (json.dumps(legacy, sort_keys=True, separators=(',', ':')) + '\n').encode()
        _write_new(self.home / SELECTION_FILE, raw)
        self.assertFalse((self.home / REQUIRED_FILE).exists())
        self.assertEqual(read_config_for_launch(self.home, self.defaults)[1]['state'], 'selected')
        self.assertTrue((self.home / REQUIRED_FILE).exists())

    def test_candidate_retry_preserves_selection_record(self):
        initial_selection_result = self.select()
        original_selection_bytes = (self.home / SELECTION_FILE).read_bytes()
        self.revision = initial_selection_result['selection_sha256']
        self.assertEqual(self.select(), {**initial_selection_result, 'duplicate': True})
        self.assertEqual((self.home / SELECTION_FILE).read_bytes(), original_selection_bytes)

    def test_backup_retry_and_sealed_launch_preserve_selected_bytes(self):
        from workflow.domains.hermes_agent.independent_config_snapshot import open_launch_config

        original_config_bytes = self.config.read_bytes()
        saved_backup_hash = create_config_backup(self.home)['backup_sha256']
        self.config.write_bytes(original_config_bytes + b'# operator change\n')
        current_backup_preview = preview_config_backup(self.home, saved_backup_hash)
        initial_selection_result = select_config_backup(
            self.home, saved_backup_hash, current_backup_preview['current_sha256'],
            current_backup_preview['selection_revision'],
        )
        repeated_selection_result = select_config_backup(
            self.home, saved_backup_hash, current_backup_preview['current_sha256'],
            initial_selection_result['selection_sha256'],
        )
        self.assertEqual(repeated_selection_result, {**initial_selection_result, 'duplicate': True})
        sealed_config_descriptor, launch_selection_details = open_launch_config(self.home)
        try:
            self.config.write_bytes(original_config_bytes + b'# later change\n')
            self.assertEqual(os.read(sealed_config_descriptor, 4096), original_config_bytes)
            self.assertEqual(launch_selection_details, {
                'state': 'selected', 'source': 'backup', 'backup_sha256': saved_backup_hash,
                'selection_sha256': initial_selection_result['selection_sha256'],
            })
        finally:
            os.close(sealed_config_descriptor)

    def test_failed_staging_closes_descriptor_and_preserves_selection(self):
        from workflow.domains.hermes_agent.independent_config_selection import _replace_selection
        from workflow.domains.hermes_agent.runtime_home import _write_new

        selection_file_path = self.home / SELECTION_FILE
        selection_file_path.write_bytes(b'previous')
        original_directory_entries = set(self.home.iterdir())
        for write_config_file, target_config_path in (
            (_write_new, self.home / REQUIRED_FILE), (_replace_selection, self.home)
        ):
            for failing_system_call in (os.fchmod, os.fdopen):
                with self.subTest(writer=write_config_file.__name__, failure=failing_system_call.__name__):
                    with patch.object(os, failing_system_call.__name__, side_effect=OSError()) as failed_file_operation:
                        with self.assertRaises(OSError):
                            write_config_file(target_config_path, b'new')
                    temporary_file_descriptor = failed_file_operation.call_args.args[0]
                    with self.assertRaises(OSError):
                        os.fstat(temporary_file_descriptor)
                    self.assertEqual(set(self.home.iterdir()), original_directory_entries)
                    self.assertEqual(selection_file_path.read_bytes(), b'previous')
