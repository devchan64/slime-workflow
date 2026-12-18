import importlib
from pathlib import Path
import unittest

from workflow.common.model_prepare_worker import MODEL_PREPARATION_PROFILES


class LightX2VRuntimeTest(unittest.TestCase):
    def test_shared_runtime_location(self):
        from workflow.common.model_file_inventory import resolve_model_inventory_paths

        (module, function), = MODEL_PREPARATION_PROFILES['lightx2v-runtime']
        self.assertEqual(module, 'workflow.common.lightx2v_runtime')
        runtime = importlib.import_module(module)
        self.assertIs(getattr(runtime, function), runtime.prepare)
        root = Path(__file__).resolve().parents[2]
        directory = root / '.local' / 'lightx2v-runtime' / runtime.REVISION
        self.assertEqual(runtime.DIRECTORY, directory)
        self.assertEqual(resolve_model_inventory_paths()['lightx2v-runtime'],
                         [directory / 'lightx2v/infer.py'])
