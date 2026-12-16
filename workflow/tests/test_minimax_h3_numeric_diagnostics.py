"""FL2VA 수치 이상 로그가 출력 경계와 입력 관측 범위를 구분하는지 검증한다."""
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

try:
    import torch
except ModuleNotFoundError:
    torch = None

from generators.minimax_h3.numeric_diagnostics import check_transformer_output, check_boundary_tensor


@unittest.skipIf(torch is None, 'PyTorch가 설치된 생성기 환경에서 실행')
class MiniMaxNumericDiagnosticsTests(unittest.TestCase):
    def test_boundary_records_in_order_and_stops_at_first_nonfinite(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            check_boundary_tensor(torch,root,'keyframe.first.vae_encoded',torch.ones(2))
            with self.assertRaisesRegex(ValueError,'keyframe.last.vae_encoded'):
                check_boundary_tensor(torch,root,'keyframe.last.vae_encoded',torch.tensor([float('nan')]))
            rows=json.loads((root/'numeric-boundaries.json').read_text())
            self.assertEqual([r['boundary'] for r in rows],['keyframe.first.vae_encoded','keyframe.last.vae_encoded'])
            self.assertTrue(rows[0]['finite'])
            self.assertEqual(rows[1]['nan_count'],1)

    def test_finite_output_does_not_write_diagnostics(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            check_transformer_output(torch,root,1,(),{'hidden_states':torch.ones(2)},(torch.ones(2),torch.zeros(1)))
            self.assertFalse((root/'numeric-diagnostics.json').exists())

    def test_nonfinite_records_exact_output_and_named_inputs(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            with self.assertRaisesRegex(ValueError,r'평가 1, output\[1\]'):
                check_transformer_output(torch,root,1,(),{'hidden_states':torch.ones((1,3)), 'audio':torch.tensor([float('inf')])},(torch.ones(2),torch.tensor([float('nan'),float('inf')])))
            record=json.loads((root/'numeric-diagnostics.json').read_text())
            self.assertEqual(record['first_nonfinite_outputs'],['output[1]'])
            self.assertEqual(record['output_slots']['output[1]'],'audio_noise_pred')
            tensors={t['path']:t for t in record['tensors']}
            self.assertEqual(tensors['input.kwargs.hidden_states']['shape'],[1,3])
            self.assertTrue(tensors['input.kwargs.hidden_states']['finite'])
            self.assertEqual(tensors['input.kwargs.audio']['inf_count'],1)
            self.assertEqual((tensors['output[1]']['nan_count'],tensors['output[1]']['inf_count']),(1,1))
            self.assertIn('호출 반환 후',record['input_observation'])

    def test_log_failure_does_not_hide_invalid_output(self):
        with TemporaryDirectory() as directory, patch('generators.minimax_h3.numeric_diagnostics.write_record_atomically',side_effect=OSError('disk')):
            with self.assertRaisesRegex(ValueError,'비유한 값'):
                check_transformer_output(torch,Path(directory),2,(),{},(torch.tensor([float('nan')]),))
