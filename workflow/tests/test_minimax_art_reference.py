"""원화 참조의 접수·이력·재개와 GPU 모델 호출 경계를 임시 작업으로 검사한다."""
import base64
import io
import json
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

from generators.minimax_h3 import worker
from generators.minimax_h3.contracts import validate_request
from workflow.common.management_gateway import resolve_management_command
from workflow.domains.image.three_reference_generation import save_three_reference_inputs
from workflow.domains.minimax_h3.generation import MiniMaxH3GenerationManager
from workflow.domains.minimax_h3.input_restore import load_saved_input
from workflow.generators.minimax_h3_ref2va import worker as reference_worker
from workflow.generators.minimax_h3_ref2va.contracts import validate_request as validate_edit_request


def encode_test_png(width, height):
    data = io.BytesIO()
    Image.new('RGB', (width, height), 'white').save(data, format='PNG')
    return base64.b64encode(data.getvalue()).decode()


class MiniMaxArtReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.originals = [encode_test_png(2048, 2048), encode_test_png(2400, 1600)]

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.manager = MiniMaxH3GenerationManager()
        self.manager.job_storage_root = Path(directory.name)
        self.job = Path(directory.name) / '2026-12-30_12-34-56-abcdef12'
        self.job.mkdir()
        self.request = dict(action='generate', prompt='<Picture 1> walks', mode='ref2va',
                            images=self.originals, width=768, height=768, frames=39,
                            steps=8, turbo=True, seed=42, history_tag='걷기')

    def save_generation_request(self):
        validated = self.manager.validate_generation_request(self.request)
        saved = save_three_reference_inputs(self.job, validated)
        (self.job / 'request.json').write_text(json.dumps(saved))
        (self.job / 'status.json').write_text('{"status":"failed"}')
        return saved

    def test_image_count_and_mode_boundaries(self):
        small = encode_test_png(32, 128)
        for count in (1, 9):
            request = dict(self.request, images=[small] * count)
            self.assertIsNotNone(resolve_management_command('minimax-h3-i2v', 'generate', request))
            self.assertEqual(validate_request(request)['images'], request['images'])
        for change in [dict(images=[]), dict(images=[small] * 10), dict(images=[encode_test_png(129, 32)]),
                       dict(mode='first', images=self.originals[:1]), dict(mode=[]), dict(frames=22),
                       dict(frames=48), dict(edit_video='mp4'), dict(motion_lora='combat_base_v2', motion_lora_weight=0.5)]:
            with self.subTest(change=list(change)), self.assertRaises(ValueError):
                validate_request(dict(self.request, **change), allow_legacy=True)
        editor_request = self.request.copy()
        del editor_request['mode']
        with self.assertRaises(ValueError):
            validate_edit_request(editor_request)

    def test_restore_and_worker_preserve_order_and_original_bytes(self):
        saved = self.save_generation_request()
        restored = load_saved_input(self.job.parent, self.job.name)['request']
        self.assertEqual(restored['images'], self.originals)
        self.assertEqual((restored['width'], restored['height'], restored['mode']), (768, 768, 'ref2va'))
        with patch.object(reference_worker, 'validate') as validate, patch.object(reference_worker, 'execute') as execute:
            worker.validate(saved)
            worker.execute(self.job, self.job, saved, None)
            validate.assert_called_once_with(saved)
            execute.assert_called_once_with(self.job, self.job, saved, None, image_only_generation=True)
        loader = Mock()
        loader.from_file.side_effect = lambda name: Path(name).read_bytes()
        inputs, extra = reference_worker.prepare_pipeline_references(self.job, saved, loader, None, None, None)
        self.assertEqual(inputs, [base64.b64decode(image) for image in self.originals])
        self.assertEqual(extra, {})
        video = object()
        with_video, _ = reference_worker.prepare_pipeline_references(self.job, saved, loader, video, None, None)
        self.assertEqual(with_video, [*inputs, video])

    @patch('workflow.domains.minimax_h3.generation.inspect_reference_runtime')
    def test_runtime_and_reviewed_resume_use_reference_model(self, inspect_model):
        inspect_model.return_value = dict(ready=True, turbo_ready=False)
        with self.assertRaisesRegex(ValueError, 'Turbo'):
            self.manager.validate_generation_runtime(self.request)
        self.manager.validate_generation_runtime(dict(self.request, turbo=False))
        inspect_model.return_value['turbo_ready'] = True
        self.request['images'] = [*self.originals, encode_test_png(32, 32)]
        self.save_generation_request()
        self.manager.current_assets_validator = Mock(side_effect=AssertionError('FL2VA'))
        self.assertEqual(self.manager.select_resume_profile({}), 'minimax-h3-i2v-licenses')
        with patch.object(self.manager, 'inspect_video_resume_availability', return_value='available'), \
             patch('workflow.common.model_prepare_process.hold_registered_preparation_guard', return_value=nullcontext()) as guard, \
             patch('workflow.common.gpu_job_queue.resume_gpu_generation') as enqueue:
            preview = self.manager.preview_generation_resume(self.job)
            self.manager.resume_reviewed_generation_job(self.job, preview['expected_resume_fingerprint'])
            self.assertEqual(guard.call_args.args[1], 'minimax-h3-ref2va')
            self.assertEqual(enqueue.call_args.kwargs['expected_resume_service'], 'minimax-h3-i2v')
            (self.job / 'reference-3.png').write_bytes(b'changed')
            with self.assertRaises(ValueError):
                self.manager.resume_reviewed_generation_job(self.job, preview['expected_resume_fingerprint'])
            with self.assertRaises(ValueError):
                load_saved_input(self.job.parent, self.job.name)
            enqueue.assert_called_once()
