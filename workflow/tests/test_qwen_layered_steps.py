import base64
import io
import unittest

from PIL import Image

from workflow.generators.qwen_image_layered.service import validate_request


class LayeredStepsTest(unittest.TestCase):
    def test_fixed_steps(self):
        data = io.BytesIO()
        Image.new('RGB', (32, 32)).save(data, format='PNG')
        request = dict(action='generate', images=[base64.b64encode(data.getvalue()).decode()], prompt='test')
        self.assertEqual(validate_request(request)['steps'], 10)
        self.assertEqual(validate_request(dict(request, steps=10))['steps'], 10)
        for steps in (20, 50, 10.0, None):
            with self.subTest(steps=steps), self.assertRaisesRegex(ValueError, '10스텝'):
                validate_request(dict(request, steps=steps))
        self.assertEqual(validate_request(dict(request, engine='lightx2v'))['steps'], 50)
