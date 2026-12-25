from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from workflow.domains.hermes_agent import workspace_snapshot as snapshot_module_value


class WorkspaceSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temporary_root_path = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.temporary_root_path)
        self.source_repository_path = self.temporary_root_path / 'source'
        self.source_repository_path.mkdir()
        self.snapshot_repository_path = self.temporary_root_path / 'sandbox'
        subprocess.run(['git', 'init', '-q', str(self.source_repository_path)], check=True)
        subprocess.run(['git', '-C', str(self.source_repository_path), 'config', 'user.email', 'test@localhost'], check=True)
        subprocess.run(['git', '-C', str(self.source_repository_path), 'config', 'user.name', 'Test'], check=True)
        (self.source_repository_path / 'tracked.txt').write_text('base\n')
        (self.source_repository_path / 'deleted.txt').write_text('remove\n')
        subprocess.run(['git', '-C', str(self.source_repository_path), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(self.source_repository_path), 'commit', '-qm', 'initial'], check=True)

    def test_source_list_preserves_special_names_and_excludes_ignored_files(self):
        (self.source_repository_path / 'deleted.txt').unlink()
        (self.source_repository_path / '.gitignore').write_text('ignored.txt\n')
        (self.source_repository_path / 'ignored.txt').touch()
        (self.source_repository_path / 'line\nbreak').touch()
        (self.source_repository_path / 'tab\tname').touch()
        self.assertEqual(snapshot_module_value.list_snapshot_source_files(self.source_repository_path), [
            '.gitignore', 'deleted.txt', 'line\nbreak', 'tab\tname', 'tracked.txt',
        ])

    def test_source_list_ignores_inherited_repository_and_index(self):
        inherited_git_environment = {
            'GIT_DIR': str(self.temporary_root_path / 'missing'),
            'GIT_INDEX_FILE': str(self.temporary_root_path / 'other-index'),
            'GIT_WORK_TREE': str(self.temporary_root_path),
        }
        with patch.dict('os.environ', inherited_git_environment):
            snapshot_source_names = snapshot_module_value.list_snapshot_source_files(self.source_repository_path)
        self.assertEqual(snapshot_source_names, ['deleted.txt', 'tracked.txt'])

    def test_snapshot_preserves_working_changes_and_independent_diff(self):
        (self.source_repository_path / 'tracked.txt').write_text('user change\n')
        (self.source_repository_path / 'deleted.txt').unlink()
        (self.source_repository_path / 'new.txt').write_text('new user file\n')
        snapshot_baseline_record = snapshot_module_value.copy_snapshot_source_files(self.source_repository_path, self.snapshot_repository_path)
        self.assertEqual(snapshot_baseline_record['file_count'], 2)
        self.assertEqual(snapshot_baseline_record['deleted_file_count'], 1)
        self.assertEqual((self.snapshot_repository_path / 'tracked.txt').read_text(), 'user change\n')
        self.assertEqual((self.snapshot_repository_path / 'new.txt').read_text(), 'new user file\n')
        self.assertFalse((self.snapshot_repository_path / 'deleted.txt').exists())
        (self.snapshot_repository_path / 'tracked.txt').write_text('agent change\n')
        (self.snapshot_repository_path / 'agent.txt').write_text('agent new\n')
        snapshot_change_bytes = snapshot_module_value.collect_snapshot_change_diff(self.snapshot_repository_path, snapshot_baseline_record['baseline_commit'])
        self.assertIn(b'-user change', snapshot_change_bytes)
        self.assertIn(b'+agent change', snapshot_change_bytes)
        self.assertIn(b'agent.txt', snapshot_change_bytes)
        self.assertEqual((self.source_repository_path / 'tracked.txt').read_text(), 'user change\n')

    def test_baseline_keeps_tracked_files_but_diff_skips_new_ignored_files(self):
        (self.source_repository_path / '.gitignore').write_text('*.txt\n')
        snapshot_baseline_record = snapshot_module_value.copy_snapshot_source_files(
            self.source_repository_path, self.snapshot_repository_path,
        )
        (self.snapshot_repository_path / 'tracked.txt').write_text('updated\n')
        (self.snapshot_repository_path / 'ignored.txt').write_text('private\n')
        snapshot_diff_bytes = snapshot_module_value.collect_snapshot_change_diff(
            self.snapshot_repository_path, snapshot_baseline_record['baseline_commit'],
        )
        self.assertIn(b'-base', snapshot_diff_bytes)
        self.assertIn(b'+updated', snapshot_diff_bytes)
        self.assertNotIn(b'ignored.txt', snapshot_diff_bytes)

    def test_invalid_commit_is_rejected_before_staging(self):
        with patch.object(snapshot_module_value, 'run_snapshot_git_command') as run_git_command:
            for invalid_commit_id in ('a' * 39, 'g' * 40, 'a' * 41):
                with self.subTest(commit=invalid_commit_id), self.assertRaises(ValueError):
                    snapshot_module_value.collect_snapshot_change_diff(self.snapshot_repository_path, invalid_commit_id)
            run_git_command.assert_not_called()

    def test_failed_baseline_staging_stops_before_commit(self):
        staging_command_failure = subprocess.CalledProcessError(1, ['git', 'add'])
        with patch.object(snapshot_module_value, 'run_snapshot_git_command',
                          side_effect=[b'', b'', b'', staging_command_failure]) as run_git_command:
            with self.assertRaises(subprocess.CalledProcessError):
                snapshot_module_value._create_snapshot_baseline(self.snapshot_repository_path)
        self.assertEqual(run_git_command.call_args.args[1][0], 'add')

    def test_snapshot_rejects_symbolic_link(self):
        (self.source_repository_path / 'link.txt').symlink_to('/etc/passwd')
        with self.assertRaisesRegex(ValueError, '심볼릭 링크'):
            snapshot_module_value.copy_snapshot_source_files(self.source_repository_path, self.snapshot_repository_path)

    def _prepare_linked_workspace(self):
        workspace_root_path = self.temporary_root_path / 'workspace'
        workspace_root_path.mkdir()
        (workspace_root_path / 'AGENTS.md').write_text('rules')
        workflow_repository_path = workspace_root_path / 'slime-workflow'
        self.source_repository_path.rename(workflow_repository_path)
        server_repository_path = workspace_root_path / 'slime-server'
        shutil.copytree(workflow_repository_path, server_repository_path)
        (workflow_repository_path / 'shared').symlink_to('../slime-server/tracked.txt')
        return workspace_root_path

    def test_missing_workflow_stops_before_snapshot_creation(self):
        with self.assertRaisesRegex(ValueError, 'slime-workflow'):
            snapshot_module_value.copy_multi_repository_workspace(
                self.temporary_root_path, self.snapshot_repository_path,
            )
        self.assertFalse(self.snapshot_repository_path.exists())

    def test_nested_directory_is_not_an_independent_repository(self):
        (self.source_repository_path / 'slime-workflow').mkdir()
        with self.assertRaisesRegex(ValueError, '독립 Git 저장소'):
            snapshot_module_value.copy_multi_repository_workspace(
                self.source_repository_path, self.snapshot_repository_path,
            )
        self.assertFalse(self.snapshot_repository_path.exists())

    def test_unregistered_repository_is_excluded_from_source_heads(self):
        workspace_root_path = self._prepare_linked_workspace()
        shutil.copytree(workspace_root_path / 'slime-server', workspace_root_path / 'other-project')
        snapshot_baseline_record = snapshot_module_value.copy_multi_repository_workspace(
            workspace_root_path, self.snapshot_repository_path,
        )
        self.assertEqual(list(snapshot_baseline_record['source_heads']), ['slime-server', 'slime-workflow'])
        self.assertFalse((self.snapshot_repository_path / 'other-project').exists())

    def test_cross_repository_link_keeps_relative_target(self):
        workspace_root_path = self._prepare_linked_workspace()
        snapshot_module_value.copy_multi_repository_workspace(workspace_root_path, self.snapshot_repository_path)
        copied_link_path = self.snapshot_repository_path / 'slime-workflow/shared'
        self.assertEqual(copied_link_path.readlink(), Path('../slime-server/tracked.txt'))
        self.assertEqual(copied_link_path.read_text(), 'base\n')

    def test_ignored_link_target_is_rejected_before_copy(self):
        workspace_root_path = self._prepare_linked_workspace()
        server_repository_path = workspace_root_path / 'slime-server'
        (server_repository_path / '.gitignore').write_text('private.txt\n')
        (server_repository_path / 'private.txt').touch()
        (workspace_root_path / 'slime-workflow/private').symlink_to('../slime-server/private.txt')
        with self.assertRaisesRegex(ValueError, '스냅샷에 포함되지 않은'):
            snapshot_module_value.copy_multi_repository_workspace(workspace_root_path, self.snapshot_repository_path)
        self.assertFalse(self.snapshot_repository_path.exists())

    def test_changed_previous_repository_stops_final_baseline(self):
        workspace_root_path = self._prepare_linked_workspace()
        original_snapshot_copy = snapshot_module_value.copy_snapshot_source_files

        def copy_then_modify(source_repository_path, snapshot_workspace_path, **copy_keyword_values):
            repository_copy_result = original_snapshot_copy(
                source_repository_path, snapshot_workspace_path, **copy_keyword_values,
            )
            if source_repository_path.name == 'slime-workflow':
                (workspace_root_path / 'slime-server/late.txt').touch()
            return repository_copy_result

        with patch.object(snapshot_module_value, 'copy_snapshot_source_files', side_effect=copy_then_modify):
            with self.assertRaises(snapshot_module_value.SnapshotSourceChanged):
                snapshot_module_value.copy_multi_repository_workspace(workspace_root_path, self.snapshot_repository_path)
        self.assertFalse((self.snapshot_repository_path / '.git').exists())

    def test_multi_repository_preserves_changes_and_ignores_private_runtime(self):
        root = self.temporary_root_path / 'workspace'
        root.mkdir()
        (root / 'AGENTS.md').write_text('workspace rules')
        shutil.move(str(self.source_repository_path), str(root / 'slime-workflow'))
        server = root / 'slime-server'
        server.mkdir()
        subprocess.run(['git', 'init', '-q', str(server)], check=True)
        subprocess.run(['git', '-C', str(server), 'config', 'user.email', 'test@localhost'], check=True)
        subprocess.run(['git', '-C', str(server), 'config', 'user.name', 'Test'], check=True)
        (server / '.gitignore').write_text('.env\n')
        (server / 'server.py').write_text('old')
        subprocess.run(['git', '-C', str(server), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(server), 'commit', '-qm', 'initial'], check=True)
        (server / 'server.py').write_text('user change')
        (server / '.env').write_text('secret')
        (root / 'backend-archive-prep').mkdir()
        (root / 'backend-archive-prep' / 'private').write_text('archive')
        baseline = snapshot_module_value.copy_multi_repository_workspace(root, self.snapshot_repository_path)
        self.assertEqual(baseline['workspace_mode'], 'multi-repository')
        self.assertEqual((self.snapshot_repository_path / 'slime-server/server.py').read_text(), 'user change')
        self.assertFalse((self.snapshot_repository_path / 'slime-server/.env').exists())
        self.assertFalse((self.snapshot_repository_path / 'backend-archive-prep').exists())
        self.assertFalse((self.snapshot_repository_path / 'slime-server/.git').exists())
        (self.snapshot_repository_path / 'slime-server/server.py').write_text('agent change')
        diff = snapshot_module_value.collect_snapshot_change_diff(self.snapshot_repository_path, baseline['baseline_commit'])
        self.assertIn(b'slime-server/server.py', diff)
        self.assertEqual((server / 'server.py').read_text(), 'user change')

    def test_multi_workspace_retries_only_source_changes(self):
        attempts = []
        def copy(source, destination):
            attempts.append(destination)
            destination.mkdir()
            (destination / 'partial').write_text('data')
            if len(attempts) == 1:
                raise snapshot_module_value.SnapshotSourceChanged('changed')
            return {'baseline_commit': 'a' * 40}
        with patch.object(snapshot_module_value, 'copy_multi_repository_workspace', side_effect=copy):
            result = snapshot_module_value.copy_multi_repository_workspace_with_retry(self.source_repository_path, self.snapshot_repository_path)
        self.assertEqual(result['baseline_commit'], 'a' * 40)
        self.assertEqual(len(attempts), 2)
        self.assertFalse(attempts[0].exists())
        self.assertTrue((self.snapshot_repository_path / 'partial').exists())

    def test_second_source_change_propagates_and_cleans_both_candidates(self):
        attempted_snapshot_paths = []

        def copy_unstable_workspace(source_root_path, snapshot_candidate_path):
            attempted_snapshot_paths.append(snapshot_candidate_path)
            snapshot_candidate_path.mkdir()
            raise snapshot_module_value.SnapshotSourceChanged(f'change {len(attempted_snapshot_paths)}')

        with patch.object(snapshot_module_value, 'copy_multi_repository_workspace', side_effect=copy_unstable_workspace):
            with self.assertRaisesRegex(snapshot_module_value.SnapshotSourceChanged, 'change 2'):
                snapshot_module_value.copy_multi_repository_workspace_with_retry(
                    self.source_repository_path, self.snapshot_repository_path,
                )
        self.assertEqual(len(attempted_snapshot_paths), 2)
        for attempted_snapshot_path in attempted_snapshot_paths:
            self.assertFalse(attempted_snapshot_path.parent.exists())
        self.assertFalse(self.snapshot_repository_path.exists())

    def test_destination_created_during_copy_is_preserved(self):
        def create_competing_destination(source_root_path, snapshot_candidate_path):
            snapshot_candidate_path.mkdir()
            self.snapshot_repository_path.mkdir()
            return {}

        with patch.object(snapshot_module_value, 'copy_multi_repository_workspace',
                          side_effect=create_competing_destination) as copy_workspace_candidate:
            with self.assertRaisesRegex(ValueError, '준비 중 생성'):
                snapshot_module_value.copy_multi_repository_workspace_with_retry(
                    self.source_repository_path, self.snapshot_repository_path,
                )
        copy_workspace_candidate.assert_called_once()
        self.assertTrue(self.snapshot_repository_path.is_dir())
        self.assertFalse(copy_workspace_candidate.call_args.args[1].parent.exists())

    def test_combined_size_limit_discards_temporary_workspace(self):
        workspace_root_path = self._prepare_linked_workspace()
        for source_repository_name in ('slime-server', 'slime-workflow'):
            (workspace_root_path / source_repository_name / 'extra.txt').write_bytes(b'x' * 100)
        with patch.object(snapshot_module_value, 'MAXIMUM_SNAPSHOT_BYTES', 160):
            with self.assertRaisesRegex(ValueError, '전체 격리 작업 파일'):
                snapshot_module_value.copy_multi_repository_workspace_with_retry(
                    workspace_root_path, self.snapshot_repository_path,
                )
        self.assertEqual(list(self.temporary_root_path.iterdir()), [workspace_root_path])
        self.assertTrue((workspace_root_path / 'slime-server/.git').is_dir())

    def test_multi_workspace_does_not_retry_other_errors(self):
        with patch.object(snapshot_module_value, 'copy_multi_repository_workspace', side_effect=ValueError('denied')) as copy:
            with self.assertRaisesRegex(ValueError, 'denied'):
                snapshot_module_value.copy_multi_repository_workspace_with_retry(self.source_repository_path, self.snapshot_repository_path)
        self.assertEqual(copy.call_count, 1)

    def test_ignored_heartmula_runtime_link_is_not_snapshot_source(self):
        project_ignore = Path(__file__).resolve().parents[2] / '.gitignore'
        (self.source_repository_path / '.gitignore').write_text(project_ignore.read_text())
        runtime = self.source_repository_path / '.local' / 'heartmula-runtime'
        runtime.mkdir(parents=True)
        (runtime / 'weights').write_text('runtime data')
        (self.source_repository_path / '.venv-music-heartmula').symlink_to('.local/heartmula-runtime')
        snapshot_module_value.copy_snapshot_source_files(self.source_repository_path, self.snapshot_repository_path)
        self.assertFalse((self.snapshot_repository_path / '.venv-music-heartmula').exists())
        self.assertFalse((self.snapshot_repository_path / '.local').exists())

    def test_snapshot_preserves_only_the_fixed_compatibility_link(self):
        target = self.source_repository_path / 'tools/management/generators'
        target.mkdir(parents=True)
        (target / 'source.py').write_text('value = 1\n')
        (self.source_repository_path / 'generators').symlink_to('tools/management/generators')
        snapshot_module_value.copy_snapshot_source_files(self.source_repository_path, self.snapshot_repository_path)
        self.assertTrue((self.snapshot_repository_path / 'generators').is_symlink())
        self.assertEqual((self.snapshot_repository_path / 'generators/source.py').read_text(), 'value = 1\n')
        (self.source_repository_path / 'generators').unlink()
        (self.source_repository_path / 'generators').symlink_to('/tmp')
        with self.assertRaisesRegex(ValueError, '심볼릭 링크'):
            snapshot_module_value.copy_snapshot_source_files(self.source_repository_path, self.temporary_root_path / 'other')

    def test_restored_tracked_file_invalidates_snapshot_before_baseline_commit(self):
        deleted_source_path = self.source_repository_path / 'deleted.txt'
        deleted_source_path.unlink()
        original_copy_function = shutil.copy2

        def restore_after_copy(*copy_path_arguments, **copy_keyword_values):
            copied_file_path = original_copy_function(*copy_path_arguments, **copy_keyword_values)
            deleted_source_path.write_text('restored')
            return copied_file_path

        with patch.object(shutil, 'copy2', side_effect=restore_after_copy):
            with self.assertRaisesRegex(snapshot_module_value.SnapshotSourceChanged, 'deleted.txt'):
                snapshot_module_value.copy_snapshot_source_files(self.source_repository_path, self.snapshot_repository_path)
        self.assertFalse((self.snapshot_repository_path / '.git').exists())

    def test_same_size_replacement_is_detected_immediately(self):
        original_copy_function = shutil.copy2

        def replace_after_copy(source_file_path, destination_file_path, **copy_keyword_values):
            copied_file_path = original_copy_function(source_file_path, destination_file_path, **copy_keyword_values)
            replacement_file_path = self.temporary_root_path / 'replacement'
            original_copy_function(source_file_path, replacement_file_path)
            replacement_file_path.replace(source_file_path)
            return copied_file_path

        with patch.object(shutil, 'copy2', side_effect=replace_after_copy) as copy_snapshot_file:
            with self.assertRaises(snapshot_module_value.SnapshotSourceChanged):
                snapshot_module_value.copy_snapshot_source_files(self.source_repository_path, self.snapshot_repository_path)
            copy_snapshot_file.assert_called_once()

    def test_snapshot_rejects_a_previously_copied_file_changed_later(self):
        snapshot_original_copy = snapshot_module_value.shutil.copy2
        def copy_and_modify_source(source_current_path, snapshot_current_path, **copy_keyword_values):
            if Path(source_current_path).name == 'tracked.txt':
                (self.source_repository_path / 'deleted.txt').write_text('changed after copy')
            return snapshot_original_copy(source_current_path, snapshot_current_path, **copy_keyword_values)
        with patch.object(snapshot_module_value.shutil, 'copy2', side_effect=copy_and_modify_source):
            with self.assertRaisesRegex(ValueError, '원본이 변경'):
                snapshot_module_value.copy_snapshot_source_files(self.source_repository_path, self.snapshot_repository_path)


if __name__ == '__main__':
    unittest.main()
