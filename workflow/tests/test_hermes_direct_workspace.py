import subprocess
import tempfile
import unittest
from pathlib import Path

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


if __name__ == '__main__':
    unittest.main()
