"""마네킨 제작 단계와 공용 생성 요청 연결 검증."""
import base64
import importlib
import io
import unittest

class MannequinGeneratorTests(unittest.TestCase):
    def test_retired_clothed_preset_is_unavailable(self):
        current_module = importlib.import_module('generators.minimax_h3_mannequin.presets')
        self.assertNotIn('clothed', current_module.MANNEQUIN_PRESET_RECORDS)
        with self.assertRaises(ValueError):
            current_module.load_mannequin_preset('clothed')

    def test_presets_produce_valid_requests(self):
        import io
        from generators.minimax_h3_image.contracts import validate_request
        current_module = importlib.import_module('generators.minimax_h3_mannequin.presets')
        for current_key in current_module.MANNEQUIN_PRESET_RECORDS:
            with self.subTest(preset=current_key):
                current_prompt, *current_images = current_module.load_mannequin_preset(current_key)
                current_bytes=[]
                for image in filter(None,current_images):
                    buffer=io.BytesIO();image.save(buffer,format='PNG');current_bytes.append(base64.b64encode(buffer.getvalue()).decode())
                current_request = validate_request({'action':'generate','prompt':current_prompt,'images':current_bytes,'width':1024,'height':1024,'steps':6,'seed':10107})
                self.assertEqual(current_request['steps'],6)
                self.assertEqual(len(current_bytes), 1)
        for retired in ('face', 'face-on-body'):
            with self.subTest(preset=retired), self.assertRaises(ValueError):
                current_module.load_mannequin_preset(retired)
        with self.assertRaises(ValueError):
            current_module.load_mannequin_preset('../outside')




if __name__ == '__main__':
    unittest.main()
