"""폐기된 연결 타일 생성 차단과 기존 미리보기 검증."""
import tempfile
import unittest
from pathlib import Path

class SeamlessPatternTests(unittest.TestCase):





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
