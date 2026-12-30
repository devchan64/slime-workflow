import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from workflow.common import management_gateway as gateway
from workflow.domains.animationgpt import contract, generate, service


class AnimationGptServiceTests(unittest.TestCase):
    def test_model_preparation_and_generation_share_route_without_confusion(self):
        parsed = gateway._parse_gateway_arguments('animationgpt', [
            'generate', '--prompt', 'Raise both hands.', '--seed', '0', '--yaw', '90',
            '--include-face', '--tag', '준비·r1', '--detach'])
        payload = gateway._build_gateway_payload('animationgpt', parsed)
        self.assertEqual(payload, dict(prompt='Raise both hands.', seed=0, yaw_degrees=90,
                                       scale=.8, include_face=True, history_tag='준비·r1'))
        for op, data in [('generate', payload), ('prepare', {'action':'prepare'}), ('model-status', {})]:
            method, route = gateway.resolve_management_command('animationgpt', op, data)
            self.assertEqual(gateway.identify_management_command(route, method, data), ('animationgpt', op, data))

    def test_validation_precedes_launch(self):
        for invalid in [dict(seed=True), dict(scale=-1), dict(history_tag=' '), dict(prompt=''),
                        dict(output='/tmp/test'), dict(include_face='true')]:
            with self.assertRaises(ValueError), patch.object(service, 'ready') as ready:
                service.execute('generate', {**dict(seed=42, prompt='Step back.', history_tag='r1'), **invalid})
            ready.assert_not_called()

    def test_result_without_pose_and_history(self):
        def pipeline(request, folder, *_args, **options):
            options['report'](1)
            folder.mkdir()
            np.save(folder / 'joints.npy', np.zeros((180,22,3)))
            return dict(motion=dict(frames=180, fps=20), pose_manifest=None, pose_unavailable_reason='길이 제한')

        with tempfile.TemporaryDirectory() as directory, patch.object(contract, 'ROOT', Path(directory)), \
                patch.object(service,'ready'), patch.object(service.cpu.subprocess,'Popen'), \
                patch.object(generate,'run_pipeline', side_effect=pipeline):
            state = service.execute('generate', dict(prompt='Step back.', seed=42, history_tag='r1'))
            job = Path(directory) / '.local/generation-history/animationgpt/jobs' / state['id']
            generate.run(job)
            payload = dict(id=state['id'])
            current = service.execute('status', payload)
            self.assertEqual(current['status'], 'completed')
            self.assertFalse(current['pose_available'])
            self.assertEqual(service.execute('history', {})['jobs'], [current])
            result = service.execute('motion-preview', payload)
            self.assertEqual(len(result['joints']), 180)
            self.assertIsNone(result['video'])
            self.assertEqual(service.execute('motion-export', payload)['sha256'], current['sha256'])
            self.assertEqual(json.loads((job / 'request.json').read_text())['request']['seed'], 42)

    def test_cancel_before_inference(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(contract, 'ROOT', Path(directory)), \
                patch.object(service,'ready'), patch.object(service.cpu.subprocess,'Popen'), \
                patch.object(generate, 'run_pipeline') as pipeline:
            state = service.execute('generate', dict(prompt='Step back.', seed=42, history_tag='r2'))
            job = Path(directory) / '.local/generation-history/animationgpt/jobs' / state['id']
            (job / 'cancel.requested').touch()
            generate.run(job)
            pipeline.assert_not_called()
            self.assertEqual(service.execute('status', dict(id=state['id']))['status'], 'cancelled')
