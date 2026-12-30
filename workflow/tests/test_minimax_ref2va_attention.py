import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from workflow.generators.minimax_h3_ref2va.contiguous_attention import install_contiguous_attention


class Tensor:
    def __init__(self, length=32025, contiguous=False):
        self.shape = (1, length, 56, 128)
        self.device = types.SimpleNamespace(type='cuda')
        self.dtype = 'bf16'
        self.contiguous_value = contiguous
    def numel(self): return 100
    def element_size(self): return 2
    def permute(self, *dims): return self
    def contiguous(self): self.contiguous_value = True; return self
    def is_contiguous(self): return self.contiguous_value


class AttentionPolicyTests(unittest.TestCase):
    def setUp(self):
        self.original = Mock(side_effect=AssertionError('비연속 기본 경로가 호출됨'))
        self.h3 = types.SimpleNamespace(dispatch_attention_fn=self.original)
        self.registry = types.SimpleNamespace(get_active_backend=lambda: ('native', None))
        fake_transformers = types.ModuleType('diffusers.models.transformers')
        fake_transformers.transformer_minimax_h3 = self.h3
        fake_dispatch = types.ModuleType('diffusers.models.attention_dispatch')
        fake_dispatch._AttentionBackendRegistry = self.registry
        fake_dispatch.AttentionBackendName = types.SimpleNamespace(NATIVE='native')
        self.modules = patch.dict(sys.modules, {'diffusers':types.ModuleType('diffusers'),
            'diffusers.models':types.ModuleType('diffusers.models'),
            'diffusers.models.transformers':fake_transformers,
            'diffusers.models.attention_dispatch':fake_dispatch})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.result = Tensor()
        self.sdpa = Mock(return_value=self.result)
        self.torch = types.SimpleNamespace(bfloat16='bf16',
            cuda=types.SimpleNamespace(mem_get_info=lambda device:(10*1024**3, 16*1024**3)),
            nn=types.SimpleNamespace(functional=types.SimpleNamespace(scaled_dot_product_attention=self.sdpa)))
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = install_contiguous_attention(Path(self.temp.name), self.torch)

    def test_supported_calls_use_contiguous_qkv_without_baseline(self):
        for length in (2751, 32025, 45985):
            tensors = [Tensor(length) for _ in range(3)]
            self.h3.dispatch_attention_fn(*tensors)
            self.assertTrue(all(t.is_contiguous() for t in self.sdpa.call_args.args[:3]))
        self.assertEqual(self.sdpa.call_count, 3)
        self.original.assert_not_called()
        self.assertEqual([json.loads(line)['event'] for line in self.path.read_text().splitlines()],
                         ['contiguous_attention', 'contiguous_attention', 'contiguous_attention'])

    def test_h3_int8_reserves_quantization_buffers(self):
        from workflow.generators.minimax_h3_ref2va.contiguous_attention import select_heads
        size = 63134 * 56 * 128 * 2
        self.assertEqual(select_heads(size, 9922215936), 56)
        self.assertEqual(select_heads(size, 9922215936, 'comfy_kitchen_int8'), 14)
        self.assertEqual(select_heads(size, 5 * 1024**3, 'comfy_kitchen_int8'), 0)

    def test_kitchen_preserves_scale_and_never_retries_with_sdpa(self):
        kernel = Mock(return_value=self.result)
        with patch('workflow.generators.minimax_h3_ref2va.contiguous_attention.load_int8_attention',return_value=kernel):
            install_contiguous_attention(Path(self.temp.name), self.torch, 'comfy_kitchen_int8')
        tensors = [Tensor(63134) for _ in range(3)]
        self.h3.dispatch_attention_fn(*tensors,scale=0.125)
        self.assertEqual(kernel.call_args.kwargs, {'scale':0.125})
        self.assertTrue(all(t.is_contiguous() for t in kernel.call_args.args))
        kernel.side_effect=RuntimeError('HIP failure')
        with self.assertRaisesRegex(RuntimeError,'HIP failure'):
            self.h3.dispatch_attention_fn(*tensors)
        self.sdpa.assert_not_called()

    def test_unsupported_conditions_and_low_memory_stop_without_baseline(self):
        tensors = [Tensor() for _ in range(3)]
        with self.assertRaisesRegex(RuntimeError, '지원하지 않는'):
            self.h3.dispatch_attention_fn(*tensors, attn_mask=object())
        self.torch.cuda.mem_get_info = lambda device:(1000, 10000)
        with self.assertRaisesRegex(RuntimeError, '메모리 부족'):
            self.h3.dispatch_attention_fn(*tensors)
        self.original.assert_not_called()
        self.sdpa.assert_not_called()
        self.assertEqual([json.loads(line)['event'] for line in self.path.read_text().splitlines()],
                         ['stopped', 'stopped'])


class EncoderReleaseTests(unittest.TestCase):
    def test_release_and_retained_reference_detection(self):
        import weakref
        from workflow.generators.minimax_h3_ref2va.encoder_release import release_text_encoder
        class Encoder: pass
        class Pipeline:
            def __init__(self, value): self.encoder=value
            def unload_components(self, name):
                self.assert_name=name
                self.encoder=None
        cuda=types.SimpleNamespace(mem_get_info=Mock(side_effect=[(10,100),(20,100)]),empty_cache=Mock(),synchronize=Mock())
        encoder=Encoder();ref=weakref.ref(encoder);pipe=Pipeline(encoder);del encoder
        self.assertEqual(release_text_encoder(pipe,ref,cuda),(10,20))
        self.assertEqual(pipe.assert_name,'text_encoder')
        self.assertIsNone(ref())
        held=Encoder();pipe=Pipeline(held);cuda.mem_get_info=Mock(side_effect=[(10,100),(20,100)])
        with self.assertRaisesRegex(RuntimeError,'참조가 남아'):
            release_text_encoder(pipe,weakref.ref(held),cuda)




class HeadSplitTests(unittest.TestCase):
    def test_original_failure_and_boundaries(self):
        from workflow.generators.minimax_h3_ref2va.contiguous_attention import select_heads
        size = 90799 * 56 * 128 * 2
        self.assertEqual(select_heads(size, 7174946816), 4)
        for heads, smaller in ((56, 14), (14, 8), (8, 4), (4, 0)):
            limit = 5 * 1024**3 + (4 * size if heads == 56 else size + 4 * size * heads // 56)
            self.assertEqual(select_heads(size, limit), heads)
            self.assertEqual(select_heads(size, limit - 1), smaller)

    def test_split_matches_full_attention(self):
        try:
            import torch
        except ImportError:
            self.skipTest('requires torch')
        from workflow.generators.minimax_h3_ref2va.contiguous_attention import run_heads
        rng = torch.Generator().manual_seed(42)
        inputs = [torch.randn(1, 31, 56, 128, dtype=torch.bfloat16, generator=rng) for _ in range(3)]
        expected = run_heads(torch, *inputs, 56, 0.125)
        for heads in (14, 8, 4):
            actual = run_heads(torch, *inputs, heads, 0.125)
            self.assertTrue(actual.is_contiguous())
            self.assertTrue(torch.isfinite(actual).all())
            torch.testing.assert_close(actual, expected, atol=0, rtol=0)


if __name__ == '__main__':
    unittest.main()
