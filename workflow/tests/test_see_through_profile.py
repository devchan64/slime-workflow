import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from workflow.generators.see_through.service import validate_request
from workflow.generators.see_through.unet_profile import UnetProfile
from workflow.tests.test_see_through import sample


class ProfileTests(unittest.TestCase):
    def test_request(self):
        payload = dict(action='generate', images=[sample(255)], seed=42)
        self.assertNotIn('profile_unet', validate_request(payload))
        self.assertTrue(validate_request(dict(payload, profile_unet=True))['profile_unet'])
        for value in (1, 'false', None):
            with self.assertRaises(ValueError):
                validate_request(dict(payload, profile_unet=value))

    def test_timing_and_hook_cleanup(self):
        import torch
        module = torch.nn.Identity()
        pipe = SimpleNamespace(unet=module, _slime_progress={'count':0})
        events = Mock()
        order = []
        events.cuda.Event.return_value.record.side_effect = lambda: order.append('event')
        events.cuda.Event.return_value.elapsed_time.return_value = 7.5
        module.register_forward_hook(lambda *_: order.append('check'))
        with TemporaryDirectory() as folder, patch('workflow.generators.see_through.unet_profile.sensor_path', return_value=None):
            profile = UnetProfile(Path(folder), dict(steps=60, seed=42, resolution=1024))
            with profile.trace(pipe, events, 'layerdiff'):
                module(1)
                pipe._slime_progress['count'] = 30
                module(1)
            pipe._slime_progress['count'] = 0
            with self.assertRaisesRegex(ValueError, 'stop'), profile.trace(pipe, events, 'depth'):
                module(1)
                raise ValueError('stop')
            module(1)
            self.assertEqual(order, ['event', 'event', 'check']*3 + ['check'])
            profile.save(False)
            result = json.loads(profile.path.read_text())
            self.assertFalse(result['success'])
            self.assertEqual([row['part'] for row in result['calls']], ['body', 'head', 'depth'])
            self.assertEqual(result['summary']['head']['median_ms'], 7.5)
            self.assertIsNone(result['summary']['body']['median_mhz'])
            events.cuda.Event.return_value.synchronize.assert_called_once()
