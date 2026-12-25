import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow.domains.hermes_agent import direct_workspace
from workflow.domains.hermes_agent.direct_workspace import prepare_direct_workspace, collect_direct_diff, direct_mounts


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


if __name__ == '__main__':
    unittest.main()
