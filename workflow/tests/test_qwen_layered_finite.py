import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import torch
from PIL import Image

from workflow.generators.qwen_image_layered.worker import check_finite, install_finite_checks, separate


class LayeredFiniteTest(unittest.TestCase):
    def test_checks_each_pipeline_boundary(self):
        pipeline = SimpleNamespace(
            encode_prompt=lambda: (torch.tensor([1.]), None),
            prepare_latents=lambda: (torch.tensor([1.]), torch.tensor([1.])),
            vae=SimpleNamespace(decode=lambda z, **kwargs: (z,)),
        )
        install_finite_checks(pipeline, torch)
        pipeline.encode_prompt()
        pipeline.prepare_latents()
        pipeline.vae.decode(torch.tensor([1.]))
        with self.assertRaisesRegex(ValueError, 'VAE 디코딩 입력'):
            pipeline.vae.decode(torch.tensor([float('nan')]))
        with self.assertRaisesRegex(ValueError, '추론 1스텝 잠재값'):
            check_finite(torch.tensor([float('inf')]), '추론 1스텝 잠재값', torch)

    def test_all_transparent_layers_fail_before_saving(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            Image.new('RGB', (32, 48), 'white').save(root / 'reference-1.png')
            attempt = root / 'attempt'
            attempt.mkdir()
            recorder = SimpleNamespace(update_generation_stage=lambda stage: None)
            layers = [Image.new('RGBA', (640, 640), (0, 0, 0, 0)) for _ in range(4)]
            with patch('workflow.generators.qwen_image_layered.lightx2v.infer', return_value=layers):
                with self.assertRaisesRegex(ValueError, '완전 투명'):
                    separate(root, attempt, {'engine': 'lightx2v'}, recorder)
            self.assertFalse(list(attempt.glob('output-*.png')))
