import base64
import io
from pathlib import Path
import tempfile
import unittest

from workflow.common.management_asgi import read_layered_history_input
from workflow.domains.image.three_reference_generation import save_three_reference_inputs

from PIL import Image

from workflow.generators.qwen_image_layered.service import validate_request


class LayeredStepsTest(unittest.TestCase):
    def test_five_layers_supported_only_by_diffusers(self):
        data = io.BytesIO()
        Image.new('RGB', (32, 32)).save(data, format='PNG')
        request = dict(action='generate', images=[base64.b64encode(data.getvalue()).decode()], prompt='test')
        self.assertEqual(validate_request(dict(request, layers=5))['layers'], 5)
        self.assertEqual(validate_request(dict(request, layers=8))['layers'], 8)
        for changes in (dict(layers=2), dict(layers=3), dict(layers=4), dict(layers=6), dict(layers=7), dict(layers=9), dict(engine='lightx2v', layers=5)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_request(dict(request, **changes))

    def test_fixed_steps(self):
        data = io.BytesIO()
        Image.new('RGB', (32, 32)).save(data, format='PNG')
        request = dict(action='generate', images=[base64.b64encode(data.getvalue()).decode()], prompt='test')
        self.assertEqual(validate_request(request)['steps'], 10)
        self.assertEqual(validate_request(request)['layers'], 5)
        self.assertEqual(validate_request(dict(request, history_tag=' 라이트아머 '))['history_tag'], '라이트아머')
        with self.assertRaises(ValueError): validate_request(dict(request, history_tag='잘못된\n태그'))
        with self.assertRaises(ValueError): validate_request(dict(request, engine='lightx2v'))
        self.assertEqual(validate_request(dict(request, steps=10))['steps'], 10)
        for steps in (20, 50, 10.0, None):
            with self.subTest(steps=steps), self.assertRaisesRegex(ValueError, '10스텝'):
                validate_request(dict(request, steps=steps))

    def test_history_displays_historical_values_and_only_offers_supported_restore(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            job_directory = Path(temporary_directory)
            image_buffer = io.BytesIO()
            Image.new('RGB', (32, 48)).save(image_buffer, format='PNG')
            image_base64 = base64.b64encode(image_buffer.getvalue()).decode('ascii')
            request = dict(action='generate', images=[image_base64], prompt='saved prompt', engine='diffusers',
                           layers=5, seed=0, merge_edges=False, clean_background=False, steps=10)
            saved = save_three_reference_inputs(job_directory, validate_request(request))
            current, error = read_layered_history_input(job_directory, saved, validate_request)
            self.assertEqual(error, '')
            self.assertEqual(current['images'], [image_base64])
            self.assertEqual((current['width'], current['height'], current['reference_status']), (32, 48, 'verified'))
            old_layers, error = read_layered_history_input(job_directory, dict(saved, layers=4), validate_request)
            self.assertEqual(old_layers['layers'], 4)
            self.assertIn('현재 지원 범위', error)
            older, error = read_layered_history_input(job_directory, dict(saved, steps=20), validate_request)
            self.assertEqual(older['steps'], 20)
            self.assertEqual(older['images'], [image_base64])
            self.assertIn('현재 지원 범위', error)
            reference_path = job_directory / 'reference-1.png'
            reference_path.write_bytes(b'changed')
            changed, error = read_layered_history_input(job_directory, saved, validate_request)
            self.assertEqual(changed['reference_status'], 'unverified')
            self.assertNotIn('images', changed)
            self.assertTrue(error)
            reference_path.unlink()
            missing, error = read_layered_history_input(job_directory, saved, validate_request)
            self.assertEqual(missing['reference_status'], 'missing')
            self.assertEqual(missing['seed'], 0)
            self.assertTrue(error)
