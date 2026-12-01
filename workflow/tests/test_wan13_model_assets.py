"""1.3B 모델과 참조 인코더의 준비 검증."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from generators.wan_fun import wan13_model_assets


class Wan13ModelAssetsTests(unittest.TestCase):
    def test_queued_retired_prepare_fails_without_downloading(self):
        from generators.wan_fun import prepare_worker
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            job = root/'queued-job'
            job.mkdir()
            (job/'request.json').write_text(json.dumps({'model_profile':'wan21-1.3b'}))
            with patch.object(prepare_worker, 'FUN_JOB_STORAGE', root), \
                 patch('sys.argv', ['prepare_worker', '--job-dir', str(job)]), \
                 patch.object(prepare_worker, 'setup_fun_rocm_environment') as setup, \
                 patch('workflow.common.model_huggingface_download.tracked_hf_hub_download') as download, \
                 patch.object(prepare_worker.traceback, 'print_exc'):
                with self.assertRaisesRegex(ValueError, '폐기'):
                    prepare_worker.run_fun_prepare_worker()
                download.assert_not_called()
                setup.assert_not_called()
            status = json.loads((job/'status.json').read_text())
            self.assertEqual(status['status'], 'failed')
            self.assertIn('폐기', status['error'])
            self.assertFalse((job/'result.json').exists())

    def test_prepare_dispatches_profile_and_progress_is_separate(self):
        from workflow.common.model_preparation_controls import execute_wan13_model_command
        from workflow.common.model_download_progress import format_model_download_status
        with patch('workflow.common.management_client.execute_remote_management_command', return_value={'id': 'job'}) as current_gateway_mock:
            with self.assertRaisesRegex(ValueError, '폐기'):
                execute_wan13_model_command('prepare', {'action': 'prepare'},current_gateway_mock)
            current_gateway_mock.assert_not_called()
        current_progress_records = [{'model': wan13_model_assets.WAN13_REPOSITORY_NAME + '/diffusion_pytorch_model.safetensors', 'status': 'running', 'bytes': 50, 'total_bytes': 100}]
        self.assertIn('50.0%', format_model_download_status(current_progress_records, 'wan21-fun-1.3b'))
        self.assertNotIn('50.0%', format_model_download_status(current_progress_records, 'wan22-fun-control'))

    def test_manager_accepts_only_explicit_wan13_prepare_profile(self):
        from workflow.domains.wan_fun.generation import FunControlGenerationManager
        from workflow.common.management_gateway import resolve_management_command
        current_manager_instance = FunControlGenerationManager()
        with self.assertRaisesRegex(ValueError, '폐기'):
            current_manager_instance.validate_generation_request({'action': 'prepare', 'model_profile': 'wan21-1.3b'})
        with self.assertRaisesRegex(ValueError, '폐기'):
            resolve_management_command('wan22-fun-control', 'prepare', {'action': 'prepare', 'model_profile': 'wan21-1.3b'})
        with self.assertRaisesRegex(ValueError, '폐기'):
            current_manager_instance.validate_generation_runtime({'action': 'generate', 'model_profile': 'wan21-1.3b'})
        with self.assertRaises(ValueError):
            resolve_management_command('wan22-fun-control', 'prepare', {'action': 'prepare', 'model_profile': 'unknown'})
        with self.assertRaises(ValueError):
            current_manager_instance.validate_generation_request({'action': 'prepare', 'model_profile': 'unknown'})

    def test_existing_inputs_can_select_wan13_and_unknown_profile_fails(self):
        import base64
        import io
        from PIL import Image
        from generators.wan_fun.contracts import validate_fun_request
        current_image_buffer = io.BytesIO()
        Image.new('RGB', (832, 480)).save(current_image_buffer, 'PNG')
        current_encoded_image = base64.b64encode(current_image_buffer.getvalue()).decode()
        current_request_record = {'action': 'generate', 'prompt': 'stand', 'negative_prompt': '', 'images': [current_encoded_image] * 6,
                                  'width': 832, 'height': 480, 'frames': 5, 'steps': 2, 'seed': 42, 'flow_shift': 5,
                                  'guidance_scale': 6, 'switch_ratio': .5, 'control_type': 'pose', 'model_profile': 'wan21-1.3b'}
        current_validated_record = validate_fun_request(current_request_record)
        self.assertEqual(current_validated_record['model_profile'], 'wan21-1.3b')
        self.assertEqual(current_validated_record['tag'], 'wan21-fun-1.3b')
        from generators.wan_fun.page.examples import FUN_MODEL_CHOICES
        self.assertEqual({item[1] for item in FUN_MODEL_CHOICES},{'wan22-14b'})
        with self.assertRaises(ValueError):
            validate_fun_request({**current_request_record, 'model_profile': 'unknown'})

    def test_model_explanation_matches_selected_profile(self):
        import os,subprocess
        gui=Path(__file__).resolve().parents[2]/'gui'
        with tempfile.TemporaryDirectory() as directory:
            bundle=Path(directory)/'schema.cjs'
            subprocess.run([str(gui/'node_modules/.bin/esbuild'),'FunControlSchema.jsx','--bundle','--platform=node','--format=cjs','--external:react','--outfile='+str(bundle)],cwd=gui,check=True,capture_output=True)
            script="""const React=require('react'),server=require('react-dom/server');const {FunModelDescription}=require(process.argv[1]);
            for(const profile of ['wan21-1.3b','wan22-14b'])process.stdout.write(server.renderToStaticMarkup(React.createElement(FunModelDescription,{profile}))+'\\n');"""
            rows=subprocess.check_output(['node','-e',script,str(bundle)],cwd=gui,text=True,env={**os.environ,'NODE_PATH':str(gui/'node_modules')}).splitlines()
        self.assertIn('단일 모델',rows[0]);self.assertIn('적용하지 않습니다',rows[0]);self.assertIn('고노이즈',rows[1])

    def test_only_verified_finished_legacy_generation_is_ignored_by_prepare_check(self):
        from workflow.domains.wan_fun.generation import FunControlGenerationManager
        from workflow.domains.image.image_generation import WORKFLOW_ROOT_PATH
        import json
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_manager_instance = FunControlGenerationManager()
            current_manager_instance.job_storage_root = Path(current_directory_name)
            current_job_path = current_manager_instance.job_storage_root / '2026-11-14_19-57-00-a9b8c7d6'
            current_job_path.mkdir()
            current_request_record = {'references': ['reference-1.png'], 'frames': 5}
            (current_job_path/'request.json').write_text(json.dumps(current_request_record))
            (current_job_path/'status.json').write_text(json.dumps({'status': 'completed'}))
            current_command_values = [str(current_manager_instance.select_generation_python(current_request_record)), str(WORKFLOW_ROOT_PATH/current_manager_instance.select_generation_runner(current_request_record)), '--job-dir', str(current_job_path)]
            (current_job_path/'gpu-command.json').write_text(json.dumps({'command': current_command_values, 'service': 'wan-fun'}))
            self.assertEqual(current_manager_instance.inspect_video_resume_availability(), 'available')
            (current_job_path/'status.json').write_text(json.dumps({'status': 'running'}))
            self.assertEqual(current_manager_instance.inspect_video_resume_availability(), 'unknown')

    def test_inspection_requires_exact_size_and_hash_for_both_files(self):
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_root_path = Path(current_directory_name)
            current_fixture_files = {'model.safetensors': b'model', 'clip.pth': b'clip'}
            current_expected_files = {current_name: (len(current_bytes), hashlib.sha256(current_bytes).hexdigest())
                                      for current_name, current_bytes in current_fixture_files.items()}
            with patch.object(wan13_model_assets, 'WAN13_MODEL_DIRECTORY', current_root_path), patch.object(wan13_model_assets, 'WAN13_MODEL_FILES', current_expected_files):
                self.assertFalse(wan13_model_assets.inspect_wan13_model_files()['ready'])
                for current_file_name, current_file_bytes in current_fixture_files.items():
                    (current_root_path / current_file_name).write_bytes(current_file_bytes)
                self.assertTrue(wan13_model_assets.inspect_wan13_model_files()['ready'])
                (current_root_path / 'clip.pth').write_bytes(b'xxxx')
                self.assertEqual(wan13_model_assets.inspect_wan13_model_files()['missing'], ['clip.pth'])
