import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from generators.minimax_h3.recovery import supervise, retry_plan
from generators.minimax_h3.numeric_guard import LayerProbe, NonfiniteLayer, math_attention, trace_transformer


class ProcessRecoveryTests(unittest.TestCase):
    def test_new_process_only_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            job = Path(tmp)
            worker = job/'child.py'
            worker.write_text("""
import json, os, pathlib, sys
job=pathlib.Path(sys.argv[-1])
role=os.environ['H3_PROCESS_ROLE']
(job/role).write_text(str(os.getpid()))
if role=='initial':
    (job/'status.json').write_text(json.dumps(dict(attempt='a'*32,retry_pending=True,status='running')))
else:
    assert json.loads(os.environ['H3_RETRY_PLAN'])['previous']=='a'*32
    (job/'status.json').write_text('{"status":"failed"}')
sys.exit(75)
""")
            attempt = job/'attempts'/('a'*32)
            attempt.mkdir(parents=True)
            for root in (attempt, job):
                (root/'request.json').write_text('{"seed":42}')
            self.assertEqual(supervise(job,worker),75)
            self.assertNotEqual((job/'initial').read_text(), (job/'retry').read_text())
            (job/'request.json').write_text('{}')
            with self.assertRaises(ValueError):
                retry_plan(job, attempt.name)

    def test_no_retry_on_cancel_or_other_failure(self):
        with tempfile.TemporaryDirectory() as tmp, patch('subprocess.call',return_value=1) as run:
            job=Path(tmp)
            self.assertEqual(supervise(job,'worker'),1)
            run.assert_called_once()
            (job/'status.json').write_text(json.dumps(dict(attempt='f'*32,retry_pending=True)))
            (job/'cancel.request').touch()
            run.return_value=75
            self.assertEqual(supervise(job,'worker'),75)
            self.assertEqual(run.call_count,2)


@unittest.skipUnless(os.environ.get('H3_ROCM_TEST') == '1','ROCm 전용 수치 검사')
class RocmProbeTests(unittest.TestCase):
    def test_attention_paths_and_failure(self):
        import torch
        self.assertTrue(torch.version.hip and torch.cuda.is_available())
        torch.manual_seed(42)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            probe=LayerProbe(torch,root,lambda:1,{})
            probe.layer='transformer_blocks.0.attn'
            inputs=tuple(torch.randn(1, 537, 5, 128, device='cuda', dtype=torch.bfloat16) for _ in range(3))
            def dispatch(q,k,v,**kw):
                return torch.nn.functional.scaled_dot_product_attention(
                    q.transpose(1,2), k.transpose(1,2), v.transpose(1,2)).transpose(1,2)
            ref=dispatch(*(x.float() for x in inputs))
            for dtype in (torch.bfloat16, torch.float32):
                out=math_attention(torch,inputs,dtype)
                torch.testing.assert_close(out.float(),ref,rtol=.03,atol=.004)
            probe.attention(dispatch,*inputs)
            with self.assertRaises(NonfiniteLayer):
                probe.attention(lambda *args: torch.full_like(args[0],float('nan')),*inputs)
            report=json.loads((root/'numeric-layer.json').read_text())
            self.assertEqual(set(report['math']),{'bf16','fp32'})
            self.assertEqual(report['precision'],'bf16')
            probe.retry=report
            torch.testing.assert_close(probe.attention(None,*inputs).float(),ref,rtol=.03,atol=.004)
            inputs[0][0,0,0,0]=float('inf')
            with self.assertRaisesRegex(NonfiniteLayer,'qkv'):
                probe.attention(None,*inputs)

    def test_first_layer_and_restoration(self):
        import torch
        from diffusers.models.transformers import transformer_minimax_h3 as h3
        dispatch=h3.dispatch_attention_fn
        with tempfile.TemporaryDirectory() as tmp:
            model=torch.nn.Sequential(torch.nn.Identity(),torch.nn.Identity())
            model[0].register_forward_hook(lambda m,a,y:y*float('nan'))
            with self.assertRaisesRegex(NonfiniteLayer,'평가 2 · 0 · output'):
                with trace_transformer(torch,model,Path(tmp),lambda:2,{}):
                    model(torch.ones(4,device='cuda'))
            self.assertIs(dispatch,h3.dispatch_attention_fn)
            self.assertFalse(model[1]._forward_hooks)

    def test_diffusers_h3_forward(self):
        import torch
        from diffusers.models.transformers import transformer_minimax_h3 as h3
        torch.manual_seed(42)
        with tempfile.TemporaryDirectory() as tmp, torch.no_grad(), torch.device('cuda'):
            model=h3.MiniMaxH3Transformer3DModel(num_attention_heads=2, attention_head_dim=128,
                hidden_size=128, num_layers=2, num_refiner_layers=1, ffn_dim=256,
                text_dim=128, time_embed_hidden_dim=128, time_embed_dim=64).eval().bfloat16()
            tags=torch.tensor([0]*16+[2]*4+[1]*8)
            inputs=dict(hidden_states=torch.randn(1,16,96),audio_hidden_states=torch.randn(1,4,32),
                encoder_hidden_states=torch.randn(1,8,128),timestep=torch.tensor([.5]),
                timestep_indices=torch.zeros_like(tags), token_tags=tags,position_ids=torch.zeros(28,3),
                video_indices=torch.arange(16),audio_indices=torch.arange(16,20),
                text_indices=torch.arange(20,28),return_dict=False)
            with trace_transformer(torch,model,Path(tmp),lambda:1,{}):
                normal=model(**inputs)
            with trace_transformer(torch,model,Path(tmp),lambda:1,
                                   {'math_layer':'transformer_blocks.0.attn','precision':'fp32'}):
                with patch('generators.minimax_h3.numeric_guard.math_attention',wraps=math_attention) as math:
                    retry=model(**inputs)
                    math.assert_called_once()
            for a,b in zip(normal,retry):
                self.assertTrue(torch.isfinite(b).all().item())
                torch.testing.assert_close(a,b,atol=.05,rtol=.05)


class DiagnosticStatusTests(unittest.TestCase):
    def test_prior_diagnostics_and_repeat_notice(self):
        from workflow.common.minimax_failure_guard import recovery_summary
        with tempfile.TemporaryDirectory() as tmp:
            job=Path(tmp)
            a='a'*32
            root=job/'attempts'/a
            root.mkdir(parents=True)
            (root/'repeated-failure.json').write_text('{}')
            (root/'numeric-diagnostics.json').write_text(json.dumps(
                dict(model_evaluation=1,boundary='transformer.forward.output',
                     tensors=[dict(path='output[0]',nan_count=1200,inf_count=0)])))
            summary=recovery_summary(job,dict(status='failed',attempt=a))
            for word in ('평가 1','영상 NaN 1,200','2회 연속','생성 재개 검토'):
                self.assertIn(word,summary)
            self.assertEqual(recovery_summary(job,dict(status='failed',attempt='../foo')),'')
            self.assertIn('한 건',recovery_summary(job,dict(status='paused',message='같은 오류가 2회 연속')))
