"""패턴 단계 실행·재개·입력 계약 검증."""
import tempfile
import unittest
from pathlib import Path
from workflow.domains.image.seamless_generation import validate_seamless_request
from generators.image.common_art_style import compose_common_style_prompt, load_common_style_record

class SeamlessPatternTests(unittest.TestCase):
    def test_legacy_prompt_validation_matches_stage_limits(self):
        from workflow.domains.image.seamless_pattern import build_pattern_request
        base={'action':'generate','images':[],'steps':40,'seed':1,'width':768,'height':768}
        with self.assertRaises(ValueError):validate_seamless_request({**base,'prompt':' '})
        current_final_prompt, _ = build_pattern_request('grass')
        current_fixed_count = len(current_final_prompt.split()) - 1 + load_common_style_record()['word_count']
        self.assertTrue(validate_seamless_request({**base,'prompt':' '.join(['grass'] * (99-current_fixed_count))}))
        with self.assertRaises(ValueError):validate_seamless_request({**base,'prompt':' '.join(['grass'] * (100-current_fixed_count))})

    def create_pattern_request(self):
        return validate_seamless_request({'action':'generate','prompt':'낙엽','images':[],'steps':40,'seed':1,'width':768,'height':768})

    def create_legacy_pattern_request(self):
        current_request_record=self.create_pattern_request()
        current_request_record['seamless_tile'].update(schema_version=4,grid_size=768,repair_size=512,vertical_erasure=16,horizontal_erasure=16,feather_width=0)
        return current_request_record


    def test_text_prompt_contract(self):
        current_request_record=self.create_pattern_request()
        self.assertEqual(current_request_record['seamless_tile']['schema_version'],7)
        self.assertEqual(current_request_record['seamless_tile']['stage_prompts'][0], compose_common_style_prompt('낙엽\nOverhead view, camera pointing straight down at the surface. Softly shaded illustration.')[0])
        self.assertEqual(current_request_record['seamless_tile']['grid_prompt'], 'Overhead view, camera pointing straight down at the surface. Softly shaded illustration.')
        self.assertEqual(current_request_record['seamless_tile']['stage_prompts'][1], compose_common_style_prompt('Connect the boundaries naturally.')[0])
        self.assertTrue(all(current_word_count<100 for current_word_count in current_request_record['seamless_tile']['stage_prompt_words']))

    def test_archived_cli_rejects_generation_and_partial_preview_remains(self):
        import contextlib
        import io
        from unittest.mock import patch
        from workflow.common.management_gateway import execute_gateway_arguments
        from workflow.domains.image.seamless_generation import SeamlessGenerationManager
        with patch('workflow.common.management_gateway.call_management_api',return_value={'id':'test'}) as gateway_call_mock, contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, '폐기'):
                execute_gateway_arguments('seamless-tile',['generate','--prompt','낙엽','--detach'])
        gateway_call_mock.assert_not_called()
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            current_job_root=Path(temporary_directory_name)
            (current_job_root/'grid-input.png').touch()
            (current_job_root/'pipeline-progress.json').write_text('{"stage":"stage-2-repair","index":2,"total":2}')
            current_status_record=SeamlessGenerationManager().enrich_generation_status(current_job_root,{'status':'running'})
            self.assertEqual(current_status_record['pipeline']['index'],2)
            self.assertIn('grid-input.png',current_status_record['previews'])
            self.assertNotIn('tiled-preview.png',current_status_record['previews'])
