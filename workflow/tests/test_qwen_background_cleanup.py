import unittest
import io
import base64
import numpy as np
from PIL import Image
from workflow.generators.qwen_image_layered.background_cleanup import clean_connected_background
from workflow.generators.qwen_image_layered.service import validate_request


class BackgroundCleanupTests(unittest.TestCase):
    def test_connected_background_is_cleaned_without_foreground(self):
        a=np.full((40,40,4),255,dtype=np.uint8)
        a[5:35,15:25,:3]=[80,50,30]
        a[15:20,18:22,:3]=[248,248,248]  # 피사체에 둘러싸인 밝은 부분
        a[5:35,4:8,:3]=[248,248,248]
        result,report=clean_connected_background(Image.fromarray(a))
        b=np.asarray(result)
        self.assertTrue(report['applied'])
        self.assertEqual(b[20,5,:3].tolist(),[255,255,255])
        self.assertEqual(b[17,20,:3].tolist(),[248,248,248])
        self.assertEqual(b[20,15,:3].tolist(),[80,50,30])

    def test_dark_background_is_left_unchanged(self):
        im=Image.new('RGBA',(20,20),(20,30,40,255));result,report=clean_connected_background(im)
        self.assertFalse(report['applied'])
        self.assertEqual(result.tobytes(),im.tobytes())

    def test_rejects_non_boolean_option(self):
        with self.assertRaises(ValueError):
            validate_request({'action':'generate','clean_background':'true'})

    def test_new_requests_default_on_and_can_opt_out(self):
        image=io.BytesIO()
        Image.new('RGB',(16,16),'white').save(image,format='PNG')
        request={'action':'generate','images':[base64.b64encode(image.getvalue()).decode()],
                 'prompt':'character'}
        self.assertTrue(validate_request(request)['clean_background'])
        self.assertFalse(validate_request({**request,'clean_background':False})['clean_background'])

if __name__=='__main__': unittest.main()
