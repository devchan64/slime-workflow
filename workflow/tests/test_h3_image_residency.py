"""임시 큐에 실제 이미지 워커 흐름을 연결한다. 모델과 GPU API만 CPU 대역을 쓴다."""
import json
import unittest
from unittest.mock import Mock, patch

from generators.common.setup_rocm import ROCM_PYTHON_EXECUTABLE, WORKSPACE_DIRECTORY
from generators.minimax_h3_image.residency import IMAGE_WORKER_PATH, ImageModelCache
from workflow.tests import test_gpu_residency as fixtures

IMAGE_TEST_EXECUTOR = fixtures.EXECUTOR.replace('49152', '98304').replace(
    '12000', '49000').replace('sys.exit(queue.execute', """
queue.residency.image_model_identity = lambda: ((root / 'weights').read_bytes(),)
sys.exit(queue.execute""")

IMAGE_TEST_WORKER = """
import os, sys, time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from PIL import Image
from generators.minimax_h3_image import worker, residency, lcm_experiment
from workflow.common.gpu_residency import write_record_atomically
worker.STORAGE = Path(sys.argv[-1]).parent
worker.inspect_runtime = lambda: {'generation_ready': True}
residency.image_model_identity = lambda: ('fixture',)
torch = MagicMock(__version__='fixture')
torch.version.hip = 'fixture'
torch.cuda.get_device_name.return_value = 'cpu'
torch.Generator.return_value.manual_seed.side_effect = lambda seed: seed
sys.modules['torch'] = torch
sys.modules['transformers'] = MagicMock()
transformer = MagicMock()
worker.current_files = lambda: ()
worker.current_encoder_path = lambda: Path('fixture')
worker.verify_image_checksums = Mock()
sys.modules['utils'] = MagicMock()
sys.modules['utils.hf_xet_fallback'] = MagicMock()
sys.modules['core.inference.video_minimax_h3_te'] = MagicMock()
def load(*args, **kwargs):
    with (worker.STORAGE/'loads').open('a') as stream:
        print('loaded', file=stream)
    return transformer
sys.modules['core.inference.diffusion_prequant'] = SimpleNamespace(
    PrequantSource=Mock(), load_prequantized_transformer=load)
lcm_experiment.make_lcm_scheduler = lambda scheduler, seed: seed
def pipeline(**options):
    def generate(generator, callback_on_step_end, **inputs):
        assert options['scheduler'] == generator
        assert transformer.register_forward_hook.call_count == transformer.register_forward_hook.return_value.remove.call_count + 1
        job = Path(sys.argv[-1])
        write_record_atomically(job/'started.json', {'pid':os.getpid(), 'seed': generator})
        time.sleep(.35)
        for step in range(6):
            callback_on_step_end(None, step, None, {})
        return SimpleNamespace(images=[Image.new('RGB',(1,1),(generator,0,0))])
    return generate
sys.modules['core.inference.diffusion_minimax_h3_image'] = SimpleNamespace(
    install_h3_image_forward=Mock(), install_pdd_head_bank=Mock(), load_h3_image_vae=Mock(),
    native_config_transformer_class=Mock(), h3_image_prepare_prequant_model=Mock(),
    MiniMaxH3ImagePipeline=pipeline, MiniMaxH3ImageScheduler=Mock(), H3_IMAGE_SIGMAS=[])
cache = worker.ImageModelCache()
worker.run_resident_jobs(lambda: worker.run_image_job(cache), worker.STORAGE)
"""


class ImageResidencyTests(unittest.TestCase):
    def test_image_cache_rejects_changed_files(self):
        current_model_cache = ImageModelCache()
        load_verified_models = Mock(return_value=(object(),))
        with patch('generators.minimax_h3_image.residency.image_model_identity',
                   side_effect=[1, 1, 2, 3, 4]):
            current_model_cache.acquire_image_models(load_verified_models)
            with self.assertRaisesRegex(ValueError, '인계'):
                current_model_cache.acquire_image_models(load_verified_models)
            with self.assertRaisesRegex(ValueError, '적재'):
                ImageModelCache().acquire_image_models(load_verified_models)
        self.assertEqual(load_verified_models.call_count, 2)

    def test_image_worker_reuses_models_but_resets_seed(self):
        isolated_queue_fixture = fixtures.ResidencyTests()
        self.addCleanup(isolated_queue_fixture.doCleanups)
        isolated_queue_fixture.setUp()
        temporary_root_path = isolated_queue_fixture.root
        (temporary_root_path/'weights').write_bytes(b'fixture')
        image_worker_path = temporary_root_path / IMAGE_WORKER_PATH
        image_worker_path.parent.mkdir(parents=True)
        image_worker_path.write_text(IMAGE_TEST_WORKER)
        runtime_python_path = temporary_root_path / ROCM_PYTHON_EXECUTABLE.relative_to(WORKSPACE_DIRECTORY)
        runtime_python_path.parent.mkdir(parents=True)
        runtime_python_path.symlink_to(isolated_queue_fixture.python)
        temporary_image_jobs = temporary_root_path / '.local/generation-history/minimax-h3-image/jobs'

        def launch_mock_image(request_seed_value, available_memory_mib, job_name_suffix=""):
            image_job_path = temporary_image_jobs / (str(request_seed_value) + job_name_suffix)
            image_job_path.mkdir(parents=True)
            image_job_request = dict(action='generate', seed=request_seed_value, prompt='sample',
                                     tag='', sampler='lcm', width=512, height=512, steps=6, references=[])
            (image_job_path/'request.json').write_text(json.dumps(image_job_request))
            image_worker_command = [str(runtime_python_path), str(image_worker_path), '--job-dir', str(image_job_path)]
            with patch.object(fixtures, 'EXECUTOR', IMAGE_TEST_EXECUTOR):
                return isolated_queue_fixture.start_executor(image_job_path, image_worker_command,
                                                             'minimax-h3-image', available_memory_mib)

        first_image_process, first_image_path = launch_mock_image(7, 95000)
        first_worker_pid = isolated_queue_fixture.started(first_image_path)
        second_image_process, second_image_path = launch_mock_image(42, 46000)
        self.assertEqual(isolated_queue_fixture.started(second_image_path), first_worker_pid)
        for image_process_handle, image_job_path, expected_reuse_flag in (
                (first_image_process, first_image_path, False), (second_image_process, second_image_path, True)):
            self.assertEqual(image_process_handle.wait(8), 0, (image_job_path/'worker.log').read_text()[-1000:])
            image_result_record = fixtures.resident.read(image_job_path/'result.json')
            self.assertEqual(image_result_record['model_reused'], expected_reuse_flag)
            expected_image_stages = {'input', 'pipeline'}
            if not expected_reuse_flag:
                expected_image_stages.update({'checksum', 'runtime', 'encoder', 'transformer', 'vae'})
            self.assertEqual(set(image_result_record['preparation_seconds']), expected_image_stages)
            self.assertEqual(fixtures.resident.read(image_job_path/'worker-progress.json')['step'], 6)
        self.assertEqual(fixtures.resident.read(second_image_path/'started.json')['seed'], 42)
        self.assertEqual((temporary_image_jobs/'loads').read_text().splitlines(), ['loaded'])
        self.assertNotEqual((first_image_path/'result.png').read_bytes(), (second_image_path/'result.png').read_bytes())
        self.assertFalse(list((isolated_queue_fixture.queue/'active').glob('*.json')))

        # 앞선 예약이 반환된 뒤 같은 시드로 새 워커를 기동해 인계 경로와 비교한다.
        cold_image_process, cold_image_path = launch_mock_image(42, 95000, '-cold')
        self.assertEqual(cold_image_process.wait(8), 0, (cold_image_path/'worker.log').read_text()[-1000:])
        self.assertFalse(fixtures.resident.read(cold_image_path/'result.json')['model_reused'])
        self.assertEqual((cold_image_path/'result.png').read_bytes(), (second_image_path/'result.png').read_bytes())
