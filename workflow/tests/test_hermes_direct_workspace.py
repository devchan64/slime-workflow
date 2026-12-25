import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow.domains.hermes_agent import direct_workspace, workspace_snapshot
from workflow.domains.hermes_agent.direct_workspace import prepare_direct_workspace, collect_direct_diff, direct_mounts


class WorkspaceRepositoryDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.workspace_root_path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.workflow_repository_path = self.workspace_root_path / 'slime-workflow'

    def test_multi_workspace_requires_workflow_repository(self):
        with self.assertRaisesRegex(ValueError, 'slime-workflow'):
            direct_workspace.repositories(self.workspace_root_path, True)

    def test_parent_repository_does_not_make_subdirectory_independent(self):
        subprocess.run(['git', 'init', '-q'], cwd=self.workspace_root_path, check=True)
        self.workflow_repository_path.mkdir()
        with self.assertRaisesRegex(ValueError, '독립 Git 저장소'):
            direct_workspace.repositories(self.workspace_root_path, True)

    def test_linked_repository_is_rejected_before_git_lookup(self):
        self.workflow_repository_path.symlink_to(self.workspace_root_path)
        with patch.object(workspace_snapshot, 'run_snapshot_git_command') as run_git_command:
            with self.assertRaisesRegex(ValueError, '저장소 경로 오류'):
                direct_workspace.repositories(self.workspace_root_path, True)
            run_git_command.assert_not_called()

    def test_same_filename_is_preserved_in_each_repository(self):
        server_repository_path = self.workspace_root_path / 'slime-server'
        for source_repository_path in (self.workflow_repository_path, server_repository_path):
            source_repository_path.mkdir()
            subprocess.run(['git', 'init', '-q'], cwd=source_repository_path, check=True)
            (source_repository_path / 'shared.txt').touch()
        workspace_repository_paths = direct_workspace.repositories(self.workspace_root_path, True)
        self.assertEqual(workspace_repository_paths, [
            ('slime-server', server_repository_path),
            ('slime-workflow', self.workflow_repository_path),
        ])
        self.assertEqual(direct_workspace.names_for_repositories(workspace_repository_paths), [
            'slime-server/shared.txt', 'slime-workflow/shared.txt',
        ])


class DirectWorkspaceTest(unittest.TestCase):
    def test_direct_edits_preserve_original_index_and_capture_changes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / 'repo'
            root.mkdir()
            subprocess.run(['git', '-C', str(root), 'init', '-q'], check=True)
            (root / '.gitignore').write_text('.env\n')
            (root / '.env').write_text('secret')
            (root / 'tracked').write_text('before\n')
            subprocess.run(['git', '-C', str(root), 'add', '.gitignore', 'tracked'], check=True)
            index_before = (root / '.git/index').read_bytes()
            control = Path(temporary) / 'control'
            baseline, repos = prepare_direct_workspace(root, control, False)
            (root / 'tracked').write_text('after\n')
            (root / 'new').write_text('new content\n')
            diff = collect_direct_diff(root, control, baseline['baseline_commit'], repos)
            self.assertIn(b'-before', diff)
            self.assertIn(b'+after', diff)
            self.assertIn(b'+new content', diff)
            self.assertNotIn(b'secret', diff)
            self.assertEqual(index_before, (root / '.git/index').read_bytes())
            mounts = direct_mounts(repos, control, False)
            self.assertIn('/workspace/.env', mounts)
            self.assertIn('/workspace/.git', mounts)

    def test_repeated_diff_tracks_deleted_and_binary_files_without_inherited_index(self):
        with tempfile.TemporaryDirectory() as temporary_workspace_directory:
            temporary_root_path = Path(temporary_workspace_directory)
            source_repository_path = temporary_root_path / 'repo'
            baseline_control_path = temporary_root_path / 'control'
            inherited_index_path = temporary_root_path / 'other-index'
            source_repository_path.mkdir()
            subprocess.run(['git', 'init', '-q'], cwd=source_repository_path, check=True)
            removed_file_path = source_repository_path / 'removed.txt'
            removed_file_path.write_text('original')
            inherited_index_path.write_bytes(b'untouched')
            with patch.dict('os.environ', {'GIT_INDEX_FILE': str(inherited_index_path)}):
                workspace_baseline_record, workspace_repository_paths = prepare_direct_workspace(
                    source_repository_path, baseline_control_path, False,
                )
                removed_file_path.unlink()
                (source_repository_path / 'new.bin').write_bytes(b'\0binary')
                for comparison_attempt_number in range(2):
                    with self.subTest(attempt=comparison_attempt_number):
                        workspace_diff_bytes = collect_direct_diff(
                            source_repository_path, baseline_control_path,
                            workspace_baseline_record['baseline_commit'], workspace_repository_paths,
                        )
                        self.assertIn(b'deleted file mode', workspace_diff_bytes)
                        self.assertIn(b'-original', workspace_diff_bytes)
                        self.assertIn(b'GIT binary patch', workspace_diff_bytes)
            self.assertEqual(inherited_index_path.read_bytes(), b'untouched')

    def test_multi_repo_records_files_not_gitlinks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / 'workspace'
            root.mkdir()
            (root / 'AGENTS.md').write_text('rules')
            repo = root / 'slime-workflow'
            repo.mkdir()
            subprocess.run(['git', '-C', str(repo), 'init', '-q'], check=True)
            (repo / 'file').write_text('old')
            subprocess.run(['git', '-C', str(repo), 'add', 'file'], check=True)
            control = Path(temporary) / 'control'
            baseline, repos = prepare_direct_workspace(root, control, True)
            self.assertTrue((control / 'slime-workflow' / '.venv').is_dir())
            (repo / 'file').write_text('new')
            diff = collect_direct_diff(root, control, baseline['baseline_commit'], repos)
            self.assertIn(b'slime-workflow/file', diff)
            self.assertIn(b'+new', diff)

    def test_baseline_keeps_files_from_repositories_without_commits(self):
        with tempfile.TemporaryDirectory() as temporary_workspace_directory:
            workspace_root_path = Path(temporary_workspace_directory)
            workflow_repository_path = workspace_root_path / 'slime-workflow'
            server_repository_path = workspace_root_path / 'slime-server'
            for source_repository_path in (workflow_repository_path, server_repository_path):
                source_repository_path.mkdir()
                subprocess.run(['git', 'init', '-q'], cwd=source_repository_path, check=True)
            subprocess.run(
                ['git', '-c', 'user.name=Test', '-c', 'user.email=test@localhost',
                 'commit', '-q', '--allow-empty', '-m', 'initial'],
                cwd=workflow_repository_path, check=True,
            )
            workflow_source_head = subprocess.check_output(
                ['git', 'rev-parse', 'HEAD'], cwd=workflow_repository_path, text=True,
            ).strip()
            (server_repository_path / 'new.txt').write_text('new')
            (workflow_repository_path / 'link').symlink_to('missing')
            (workspace_root_path / 'AGENTS.md').symlink_to(server_repository_path / 'new.txt')
            baseline_control_path = workspace_root_path / 'control'
            workspace_baseline_record, _ = prepare_direct_workspace(workspace_root_path, baseline_control_path, True)
            self.assertEqual(workspace_baseline_record['source_heads'], {'slime-workflow': workflow_source_head})
            self.assertEqual(workspace_baseline_record['file_count'], 2)
            baseline_file_names = subprocess.check_output(
                ['git', 'ls-tree', '-r', '--name-only', 'HEAD'], cwd=baseline_control_path, text=True,
            ).splitlines()
            self.assertEqual(baseline_file_names, ['slime-server/new.txt', 'slime-workflow/link'])

    def test_existing_control_directory_is_not_reused(self):
        with tempfile.TemporaryDirectory() as temporary_workspace_directory:
            workspace_root_path = Path(temporary_workspace_directory)
            baseline_control_path = workspace_root_path / 'control'
            baseline_control_path.mkdir()
            with self.assertRaises(FileExistsError):
                prepare_direct_workspace(workspace_root_path, baseline_control_path, False)
            self.assertEqual(list(baseline_control_path.iterdir()), [])


class PrivateWorkspaceIndexTests(unittest.TestCase):
    def setUp(self):
        temporary_root_path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source_repository_path = temporary_root_path / 'repo'
        self.baseline_control_path = temporary_root_path / 'control'
        self.source_repository_path.mkdir()
        subprocess.run(['git', 'init', '-q'], cwd=self.source_repository_path, check=True)
        prepare_direct_workspace(self.source_repository_path, self.baseline_control_path, False)

    def test_index_preserves_modes_tab_names_and_deletions(self):
        source_script_path = self.source_repository_path / 'run\tme'
        source_script_path.write_text('script')
        source_script_path.chmod(0o755)
        (self.source_repository_path / 'link').symlink_to('missing')
        (self.source_repository_path / 'note').write_text('text')
        direct_workspace.stage_names(self.baseline_control_path, self.source_repository_path,
                                     ['note', 'run\tme', 'link', 'note'])
        self.assertEqual(self._read_index_modes(), {
            b'link': b'120000', b'note': b'100644', b'run\tme': b'100755',
        })

        source_script_path.unlink()
        direct_workspace.stage_names(self.baseline_control_path, self.source_repository_path, ['run\tme'])
        self.assertEqual(self._read_index_modes(), {b'link': b'120000', b'note': b'100644'})

    def _read_index_modes(self) -> dict[bytes, bytes]:
        private_index_bytes = subprocess.check_output(
            ['git', 'ls-files', '--stage', '-z'], cwd=self.baseline_control_path,
        )
        return {
            index_entry_bytes.split(b'\t', 1)[1]: index_entry_bytes.split(b' ', 1)[0]
            for index_entry_bytes in private_index_bytes.split(b'\0') if index_entry_bytes
        }

    def test_incomplete_object_list_stops_before_index_update(self):
        (self.source_repository_path / 'note').write_text('text')
        with patch.object(direct_workspace, 'record_git', return_value=b'') as record_git_command:
            with self.assertRaises(ValueError):
                direct_workspace.stage_names(self.baseline_control_path, self.source_repository_path, ['note', 'gone'])
            record_git_command.assert_called_once()
            self.assertEqual(record_git_command.call_args.args[2][0], 'hash-object')

    def test_symlink_parent_is_skipped_and_line_breaks_are_rejected(self):
        (self.source_repository_path / 'alias').symlink_to(self.baseline_control_path)
        with patch.object(direct_workspace, 'record_git') as record_git_command:
            direct_workspace.stage_names(self.baseline_control_path, self.source_repository_path, ['alias/HEAD'])
            for invalid_file_name in ('a\nb', 'a\rb'):
                with self.assertRaises(ValueError):
                    direct_workspace.stage_names(self.baseline_control_path, self.source_repository_path, [invalid_file_name])
            record_git_command.assert_not_called()


class DirectWorkspaceMountTests(unittest.TestCase):
    def setUp(self):
        temporary_root_path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source_repository_path = temporary_root_path / 'repo'
        self.baseline_control_path = temporary_root_path / 'control'
        self.source_repository_path.mkdir()
        subprocess.run(['git', 'init', '-q'], cwd=self.source_repository_path, check=True)

    def test_single_repository_masks_files_before_mounting_baseline(self):
        source_repository_path = self.source_repository_path
        (source_repository_path / '.gitignore').write_text('cache/\nlinked\nnested/private\n')
        (source_repository_path / 'cache').mkdir()
        (source_repository_path / 'linked').symlink_to('cache')
        (source_repository_path / 'nested').mkdir()
        (source_repository_path / 'nested/private').touch()
        (source_repository_path / 'nested/public').touch()
        subprocess.run(['git', 'add', 'nested/public'], cwd=source_repository_path, check=True)
        (source_repository_path / '.env').touch()
        (source_repository_path / '.open-api-key').touch()
        workspace_mount_arguments = direct_mounts([('', source_repository_path)], self.baseline_control_path, False)
        self.assertEqual(workspace_mount_arguments, [
            '--bind', str(source_repository_path), '/workspace',
            '--ro-bind', '/dev/null', '/workspace/.env',
            '--ro-bind', '/dev/null', '/workspace/.open-api-key',
            '--tmpfs', '/workspace/cache',
            '--ro-bind', '/dev/null', '/workspace/nested/private',
            '--tmpfs', '/workspace/.git',
            '--ro-bind', str(self.baseline_control_path / '.git'), '/workspace/.git',
        ])

    def test_readonly_multi_repository_hides_original_git_without_baseline_overlay(self):
        workspace_mount_arguments = direct_mounts(
            [('slime-workflow', self.source_repository_path)], self.baseline_control_path, True, readonly=True,
        )
        self.assertEqual(workspace_mount_arguments, [
            '--ro-bind', str(self.source_repository_path), '/workspace/slime-workflow',
            '--tmpfs', '/workspace/slime-workflow/.git',
        ])

    def test_linked_git_metadata_rejects_mount_plan(self):
        source_metadata_path = self.source_repository_path / '.git'
        relocated_metadata_path = self.source_repository_path.parent / 'metadata'
        source_metadata_path.rename(relocated_metadata_path)
        source_metadata_path.symlink_to(relocated_metadata_path)
        with self.assertRaisesRegex(ValueError, '원본 Git 메타데이터'):
            direct_mounts([('', self.source_repository_path)], self.baseline_control_path, False)


if __name__ == '__main__':
    unittest.main()
