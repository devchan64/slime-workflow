import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import torch

from workflow.generators.qwen_image_layered.dit_profile import DitProfile
from workflow.generators.qwen_image_layered.worker import install_denoising_checks


class ProfileTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.profile = DitProfile(Path(tmp.name),dict(layers=8,steps=3,seed=42,prompt='private prompt'))
        self.clock = Mock()
        self.profile.torch = self.clock
        class Model(torch.nn.Module):
            def forward(self,hidden_states):
                return (hidden_states,)
        self.model = Model()
        self.pipe = SimpleNamespace(transformer=self.model,scheduler=SimpleNamespace(step=lambda *a:a))
        install_denoising_checks(self.pipe,torch,self.profile)

    def test_cfg_timings_and_median_excluding_first(self):
        self.clock.cuda.Event.return_value.elapsed_time.side_effect = [8,7,4,2,3,1]
        for step in range(1,4):
            self.model(torch.ones(2))
            self.model(torch.ones(2))
            self.profile.step(step)
        self.profile.mark('decode')
        self.profile.save(True)
        report = json.loads(self.profile.path.read_text())
        self.assertTrue(report['complete'])
        self.assertNotIn('private prompt',self.profile.path.read_text())
        self.assertEqual(report['summary']['dit_ms'],25)
        self.assertEqual(report['summary']['first_step_dit_ms'],15)
        self.assertEqual(report['summary']['later_median_dit_ms'],5)
        self.assertEqual(report['steps'][1]['uncond_ms'],2)
        self.assertIn('denoise',report['phase_ms'])
        self.clock.cuda.synchronize.assert_not_called()

    def test_missing_call_is_not_a_valid_benchmark(self):
        self.model(torch.ones(1))
        self.profile.step(1)
        self.profile.save(True)
        report=json.loads(self.profile.path.read_text())
        self.assertFalse(report['complete'])
        self.assertNotIn('summary',report)
        self.assertIn('CFG',report['error'])

    def test_event_failure_does_not_bypass_numerical_checks(self):
        self.clock.cuda.Event.side_effect=RuntimeError('event unavailable')
        self.model(torch.ones(1))
        with self.assertRaisesRegex(ValueError,'비유한'):
            self.model(torch.tensor([float('nan')]))
        self.profile.save(False)
        report=json.loads(self.profile.path.read_text())
        self.assertFalse(report['complete'])
        self.assertIn('event unavailable',report['error'])
