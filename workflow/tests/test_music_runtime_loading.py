"""MiniMax 오프라인 구성요소 연결과 불완전 로딩 거절 검증."""
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from generators.music.runtime import load_minimax_music


class MusicRuntimeLoadingTests(unittest.TestCase):
    def test_resident_pipeline_does_not_survive_failure_or_leak_to_direct_jobs(self):
        from generators.music.runtime import resident_minimax_pipeline
        root = Path('/models/minimax')
        with patch('generators.music.runtime._load_minimax_pipeline', side_effect=lambda _: object()) as load:
            with self.assertRaises(InterruptedError), resident_minimax_pipeline():
                first = load_minimax_music(root)
                self.assertIs(load_minimax_music(root), first)
                raise InterruptedError
            self.assertIsNot(load_minimax_music(root), first)
            self.assertIsNot(load_minimax_music(root), first)
            self.assertEqual(load.call_count, 3)

    def test_local_components_load_without_remote_lookup(self):
        current_pipeline_mock = Mock(null_component_names=[])
        current_diffusers_mock = SimpleNamespace(ComponentsManager=Mock(),ModularPipeline=Mock())
        current_diffusers_mock.ModularPipeline.from_pretrained.return_value = current_pipeline_mock
        current_hooks_mock = SimpleNamespace(apply_group_offloading=Mock())
        current_torch_mock = SimpleNamespace(bfloat16='bf16',device=Mock(return_value='cuda'),cuda=Mock(mem_get_info=Mock(return_value=(0, 0))))
        with patch.dict('sys.modules',{'torch':current_torch_mock,'diffusers':current_diffusers_mock,'diffusers.hooks':current_hooks_mock}):
            self.assertIs(load_minimax_music(Path('/models/minimax')),current_pipeline_mock)
        current_pipeline_mock.load_components.assert_called_once_with(dtype='bf16',pretrained_model_name_or_path='/models/minimax/model',local_files_only=True)
        current_hooks_mock.apply_group_offloading.assert_called_once()

    def test_missing_component_fails_before_offload_setup(self):
        current_pipeline_mock = Mock(null_component_names=['language_model'])
        current_diffusers_mock = SimpleNamespace(ComponentsManager=Mock(),ModularPipeline=Mock())
        current_diffusers_mock.ModularPipeline.from_pretrained.return_value = current_pipeline_mock
        current_hooks_mock = SimpleNamespace(apply_group_offloading=Mock())
        with patch.dict('sys.modules',{'torch':Mock(cuda=Mock(mem_get_info=Mock(return_value=(0, 0)))),'diffusers':current_diffusers_mock,'diffusers.hooks':current_hooks_mock}):
            with self.assertRaisesRegex(RuntimeError,'language_model'):
                load_minimax_music(Path('/models/minimax'))
        current_hooks_mock.apply_group_offloading.assert_not_called()


class MiniMaxRecoveryTests(unittest.TestCase):
    def test_only_reviewed_preparation_pair_is_reusable(self):
        from generators.music.preparation_versions import compatible_preparation, REVIEWED_RUNTIME
        from generators.music import runtime

        previous = 'c1d3a10a35beb3c37d38ce6bcf49a0b61a63f5299b95b2074c13349173db04c4'
        self.assertEqual(runtime.calculate_music_checksum(Path(runtime.__file__)), REVIEWED_RUNTIME)
        self.assertTrue(compatible_preparation(previous, REVIEWED_RUNTIME))
        self.assertFalse(compatible_preparation(previous, '0' * 64))
        self.assertFalse(compatible_preparation('0' * 64, REVIEWED_RUNTIME))
        self.assertTrue(compatible_preparation('1' * 64, '1' * 64))

    def test_chunked_convolution_matches_reference(self):
        import torch
        from generators.music import minimax_convolution as recovery

        with torch.no_grad(), patch.object(recovery, 'WINDOW_ELEMENT_LIMIT', 72):
            for groups in (1, 2, 4):
                for bias in (True, False):
                    layer = torch.nn.Conv1d(4, 8, 3, stride=2, padding=2, dilation=2, groups=groups, bias=bias)
                    signal = torch.randn(2, 4, 47)
                    torch.testing.assert_close(recovery.grouped_convolution(layer, signal), layer(signal))

    def test_only_miopen_failure_retries_and_restores_forward(self):
        from generators.music import minimax_convolution as recovery

        class Conv:
            padding = (1,)
            padding_mode = 'zeros'
            weight = SimpleNamespace(dtype='bf16')

            def forward(self, input):
                raise RuntimeError(input.error)

        original = Conv.forward
        torch = SimpleNamespace(version=SimpleNamespace(hip='test'), nn=SimpleNamespace(Conv1d=Conv),
                                is_grad_enabled=lambda: False)
        signal = SimpleNamespace(device=SimpleNamespace(type='cuda'), dtype='bf16', ndim=3,
                                 shape=(1, 4, 8), error='miopenStatusUnknownError')
        layer = Conv()
        with patch.object(recovery, 'grouped_convolution', return_value=123) as retry:
            with self.assertRaisesRegex(RuntimeError, 'out of memory'), recovery.recover_minimax_convolutions(torch):
                self.assertEqual(layer.forward(signal), 123)
                signal.error = 'out of memory'
                layer.forward(signal)
            retry.assert_called_once_with(layer, signal)
        self.assertIs(Conv.forward, original)
