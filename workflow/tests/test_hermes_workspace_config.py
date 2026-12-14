import tempfile
import unittest
from pathlib import Path
from workflow.domains.hermes_agent.workspace_config import resolve_workspace


class HermesWorkspaceConfigTests(unittest.TestCase):
    def test_default_empty_and_relative_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            workspace = root / 'workspace'
            workspace.mkdir()
            self.assertEqual(resolve_workspace(root), root)
            (root / '.env').write_text('SLIME_HERMES_WORKSPACE=\n')
            self.assertEqual(resolve_workspace(root), root)
            (root / '.env').write_text('SLIME_HERMES_WORKSPACE="workspace"\n')
            self.assertEqual(resolve_workspace(root), workspace)

    def test_duplicate_and_missing_path_fail_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / '.env').write_text('SLIME_HERMES_WORKSPACE=.\nSLIME_HERMES_WORKSPACE=.\n')
            with self.assertRaises(ValueError): resolve_workspace(root)
            (root / '.env').write_text('SLIME_HERMES_WORKSPACE=missing\n')
            with self.assertRaises(FileNotFoundError): resolve_workspace(root)
