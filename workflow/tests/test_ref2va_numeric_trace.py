"""실제 GPU 추론과 분리해 Ref2VA 진단의 경계와 원상 복구를 확인한다."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
import unittest
from unittest.mock import patch

try:
    import torch
except ModuleNotFoundError:
    torch = None

from workflow.generators.minimax_h3_ref2va.numeric_trace import trace_evaluations


@unittest.skipIf(torch is None, 'torch 필요')
class TraceTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.steps = []
        self.h3 = ModuleType('transformer_minimax_h3')
        self.dispatch = lambda q, k, v: torch.full_like(q, float('nan'))
        self.h3.dispatch_attention_fn = self.dispatch
        transformers = ModuleType('diffusers.models.transformers')
        transformers.transformer_minimax_h3 = self.h3
        self.enterContext(patch.dict('sys.modules', {transformers.__name__: transformers}))

    def test_failed_attention_keeps_inputs_and_restores_dispatch(self):
        h3 = self.h3

        class Attention(torch.nn.Module):
            def forward(self, x):
                return h3.dispatch_attention_fn(x, x, x)

        model = torch.nn.Sequential(Attention())
        x = torch.ones(1, 3, 2, 4, dtype=torch.bfloat16)
        with self.assertRaisesRegex(ValueError, 'sdpa.output'):
            with trace_evaluations(torch, model, self.root, self.steps.append, inspect_layers=True):
                model(x)
        self.assertIs(self.h3.dispatch_attention_fn, self.dispatch)
        self.assertEqual(self.steps, [])
        report = json.loads((self.root/'numeric-layer.json').read_text())
        self.assertEqual(report['layer'], '0')
        self.assertEqual(report['math']['fp32']['nan'], 0)
        self.assertTrue(torch.equal(torch.load(self.root/'failed-qkv.pt')['query'], x))

    def test_bad_second_input_stops_before_forward(self):
        class Identity(torch.nn.Module):
            def forward(self, hidden_states):
                return hidden_states

        model = Identity()
        with self.assertRaisesRegex(ValueError, 'video.evaluation-2'):
            with trace_evaluations(torch, model, self.root, self.steps.append, inspect_layers=True):
                model(hidden_states=torch.ones(1))
                model(hidden_states=torch.tensor([float('inf')]))
        model(hidden_states=torch.ones(1))
        self.assertEqual(self.steps, [1])
        self.assertEqual(json.loads((self.root/'numeric-boundaries.json').read_text())[-1]['inf_count'], 1)

    def test_nonfinite_query_stops_before_dispatch(self):
        h3 = self.h3

        class BadProjection(torch.nn.Module):
            def forward(self, x):
                return h3.dispatch_attention_fn(x * float('nan'), x, x)

        model = torch.nn.Sequential(BadProjection())
        with self.assertRaisesRegex(ValueError, 'qkv'):
            with trace_evaluations(torch, model, self.root, self.steps.append, inspect_layers=True):
                model(torch.ones(1, 3, 2, 4))
        report = json.loads((self.root/'numeric-layer.json').read_text())
        self.assertEqual(report['boundary'], 'qkv[0]')
        self.assertFalse((self.root/'failed-qkv.pt').exists())

    def test_output_only_mode_keeps_dispatch_and_reports_audio(self):
        class BadAudio(torch.nn.Module):
            def forward(self, x):
                return x, x * float('inf')

        with self.assertRaisesRegex(ValueError, 'output'):
            model = BadAudio()
            with trace_evaluations(torch, model, self.root, self.steps.append, inspect_layers=False):
                self.assertIs(self.h3.dispatch_attention_fn, self.dispatch)
                model(torch.ones(1))
        self.assertEqual(self.steps, [])
        report = json.loads((self.root/'numeric-diagnostics.json').read_text())
        self.assertEqual(report['first_nonfinite_outputs'], ['output[1]'])
