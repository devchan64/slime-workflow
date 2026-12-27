import importlib
from pathlib import Path
import unittest
from unittest.mock import patch

from workflow.common.model_prepare_worker import MODEL_PREPARATION_PROFILES


class LightX2VRuntimeTest(unittest.TestCase):
    def test_only_missing_inactive_runtime_starts_preparation(self):
        from workflow.common import lightx2v_runtime as runtime

        for command, installed, state, starts in (
            ('prepare', False, 'idle', True),
            ('prepare', False, 'running', False),
            ('prepare', True, 'idle', False),
            ('status', False, 'idle', False),
        ):
            with (
                self.subTest(command=command, installed=installed, state=state),
                patch.object(runtime, 'ready', return_value=installed),
                patch.object(runtime, 'inspect_registered_preparation_strict', return_value=state),
                patch.object(runtime, 'start_registered_preparation', return_value={'preparation_status': 'running'}) as start,
            ):
                result = runtime.manage(command)
                self.assertEqual(start.call_count, int(starts))
                self.assertEqual(result['preparation_status'], 'running' if starts else state)
                self.assertFalse(result['generation_ready'])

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
