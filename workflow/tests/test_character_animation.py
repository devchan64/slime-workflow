"""캐릭터 애니메이션 입력·공용 기록·취소·프레임 실행 계약 검증."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from workflow.domains.character_animation import character_animation_assets as assets
from workflow.domains.character_animation import character_animation_jobs as jobs
from workflow.common import management_gateway as gateway
from workflow.domains.character_animation.character_animation import CharacterAnimationManager

class CharacterAnimationTests(unittest.TestCase):

    def test_retired_motions_are_rejected(self):
        self.assertEqual([record['id'] for record in assets.build_animation_catalog()['motions']], [])
        for retired_motion_name in ('standing-v10', 'resting-v3', 'walking-v13'):
            with self.assertRaises(ValueError):
                assets.prepare_animation_request({'motion': retired_motion_name, 'character': 'character-default', 'source': 'anny', 'directions': ['down_left']})

    def test_retired_motion_resume_preserves_saved_state(self):
        with tempfile.TemporaryDirectory() as temporary_root_name:
            generation_root_path = Path(temporary_root_name)
            generation_job_identifier = '2026-10-05_17-00-00-12345678'
            generation_root_path.joinpath('request.json').write_text(json.dumps({'motion': 'standing-v10'}))
            generation_root_path.joinpath('cancel.request').touch()
            with patch.object(jobs, 'resolve_generation_directory') as resolve_mock:
                with self.assertRaisesRegex(ValueError, '폐기된 AnyPose'):
                    jobs.resume_animation_generation({'id': generation_job_identifier})
                resolve_mock.assert_not_called()
            self.assertTrue(generation_root_path.joinpath('cancel.request').exists())


    def make_selection_record(self,**selection_override_values):
        return dict(motion='walking-v13',character='character-default',source='anny',directions=['down_left'],**selection_override_values)


    def test_catalog_skips_missing_asset_and_reports_reason(self):
        with tempfile.TemporaryDirectory() as temporary_root_name:
            temporary_root_path=Path(temporary_root_name)
            (temporary_root_path/'prompts').mkdir()
            for prompt_file_name in ('base.txt','front.txt','rear.txt','action.txt'):
                (temporary_root_path/'prompts'/prompt_file_name).write_text('short prompt')
            (temporary_root_path/'assets/motions/available').mkdir(parents=True)
            (temporary_root_path/'assets/motions/available/manifest.yaml').write_text('frames: 8\nfps: 4\n')
            (temporary_root_path/'assets/characters/default').mkdir(parents=True)
            (temporary_root_path/'assets/characters/default/manifest.yaml').write_text('baseline_crops: {}\n')
            temporary_config_path=temporary_root_path/'character-animation.yaml'
            temporary_config_path.write_text('''schema_version: 1
prompts:
  base: prompts/base.txt
  auxiliary: prompts/front.txt
  auxiliary_rear: prompts/rear.txt
motions:
  available:
    action_prompt: prompts/action.txt
    label: 사용 가능
    root: assets/motions/available
    manifest: manifest.yaml
    openpose: openpose/{direction}/frame-{frame:04d}.png
    anny: anny/{direction}/frame-{frame:04d}.png
    target_fps: 8
  removed:
    action_prompt: prompts/action.txt
    label: 제거됨
    root: assets/motions/removed
    manifest: manifest.yaml
    openpose: openpose/{direction}/frame-{frame:04d}.png
    anny: anny/{direction}/frame-{frame:04d}.png
    target_fps: 8
characters:
  default:
    label: 기본 캐릭터
    root: assets/characters/default
    manifest: manifest.yaml
''')
            with patch.object(assets,'WORKFLOW_ROOT_DIRECTORY',temporary_root_path),patch.object(assets,'ANIMATION_CONFIG_PATH',temporary_config_path):
                catalog_record_value=assets.build_animation_catalog()
            self.assertEqual([record['id'] for record in catalog_record_value['motions']],['available'])
            self.assertEqual(catalog_record_value['characters'][0]['id'],'default')
            self.assertEqual(catalog_record_value['unavailable_assets'][0]['id'],'removed')
            self.assertIn('등록 파일을 찾을 수 없습니다',catalog_record_value['unavailable_assets'][0]['reason'])



    def test_eight_fps_sampling_is_independent_of_source_fps(self):
        for source_frame_rate in (4,8,20):
            self.assertEqual(assets.select_target_fps_frames(28,source_frame_rate,8,2),list(range(1,29,2)))
        self.assertEqual(assets.select_target_fps_frames(5,4,8,2),[1,3,5])





    def test_progress_separates_images_source_frames_and_inference(self):
        request_record_value={'frames':[{'direction':direction,'frame':frame} for direction in ('down_left','up_right') for frame in range(1,61,2)],'steps':30}
        with tempfile.TemporaryDirectory() as temporary_root_name:
            generation_job_path=Path(temporary_root_name)
            frame_log_path=generation_job_path/'down_left/frame-0003/execution.log'
            frame_log_path.parent.mkdir(parents=True)
            frame_log_path.write_text('date/qwen-pose/load model=x\ndate/qwen-pose/inference steps=30\ndate/qwen-pose/denoise step=7/30\n')
            status_record_value={'status':'running','progress':{'completed':1,'total':999}}
            result_record_value=jobs.describe_generation_progress(generation_job_path,request_record_value,status_record_value)
            self.assertEqual((result_record_value['completed'],result_record_value['total']),(1,60))
            self.assertEqual((result_record_value['direction_index'],result_record_value['direction_total'],result_record_value['frame']),(2,30,3))
            self.assertEqual((result_record_value['inference_completed'],result_record_value['inference_steps']),(7,30))
            for final_status_name in ('cancelled','failed'):
                result_record_value=jobs.describe_generation_progress(generation_job_path,request_record_value,{**status_record_value,'status':final_status_name})
                self.assertEqual(result_record_value['stage'],final_status_name)
                self.assertEqual(result_record_value['completed'],1)
                self.assertNotIn('direction',result_record_value)

    def test_remaining_time_uses_completed_images(self):
        request_record_value={'frames':[{'direction':'down_left','frame':frame} for frame in range(1,61,2)]}
        with tempfile.TemporaryDirectory() as temporary_root_name:
            job_path=Path(temporary_root_name)
            state={'status':'running','progress':{'completed':0}}
            self.assertIsNone(jobs.estimate_generation_remaining(job_path,request_record_value,state)['remaining_seconds'])
            result_path=job_path/'down_left/frame-0001/result.json';result_path.parent.mkdir(parents=True);result_path.write_text('{"elapsed_seconds":120}')
            state['progress']['completed']=1
            estimate=jobs.estimate_generation_remaining(job_path,request_record_value,state)
            self.assertEqual(estimate['remaining_seconds'],3480)
            self.assertEqual(estimate['samples'],1)
            state['status']='cancelled'
            self.assertIsNone(jobs.estimate_generation_remaining(job_path,request_record_value,state)['remaining_seconds'])

    def test_rear_auxiliary_selection_keeps_common_base(self):
        prompt_values={'base':'Common base.','auxiliary':'Front {direction}.','auxiliary_rear':'Rear head {direction}.'}
        result_values=assets.compose_direction_prompts(prompt_values)
        for direction_name,record_value in result_values.items():
            self.assertTrue(record_value['text'].startswith('Common base.\n\n'))
            self.assertEqual(record_value['auxiliary'].startswith('Rear head'),direction_name.startswith('up_'))
            self.assertEqual(record_value['words'],len(record_value['text'].split()))



    def test_reject_prompt_override_and_bad_selection(self):
        for invalid_selection_values in ({'prompt':'override'},{'motion':'../bad'},{'source':[]},{'directions':[]},{'directions':['down_left','down_left']},{'directions':['bad']},{'character':{}}):
            with self.assertRaises((ValueError,TypeError)):
                assets.prepare_animation_request({**self.make_selection_record(),**invalid_selection_values})


    def test_cli_and_http_envelope_have_same_selection(self):
        selection_request_record=self.make_selection_record(resolution=512)
        with patch.object(gateway,'execute_management_command',return_value={'id':'test'}) as command_execute_mock,contextlib.redirect_stdout(io.StringIO()):
            gateway.execute_gateway_cli(['command','character-animation','generate','--motion','walking-v13','--character','character-default','--directions','down_left','--detach'])
        self.assertEqual(command_execute_mock.call_args.args[:3],('character-animation','generate',selection_request_record))
        command_request_bytes=json.dumps({'service':'character-animation','command':'generate','payload':selection_request_record}).encode()
        http_request_handler=SimpleNamespace(command='POST',path='/management/command',headers={'Host':'127.0.0.1:8770','Origin':'http://127.0.0.1:8770','Content-Type':'application/json','Content-Length':str(len(command_request_bytes))},server=SimpleNamespace(server_port=8770),rfile=io.BytesIO(command_request_bytes),wfile=io.BytesIO(),send_response=MagicMock(),send_header=MagicMock(),end_headers=MagicMock())
        with patch('workflow.domains.character_animation.character_animation.execute_animation_command',return_value={'id':'test'}) as service_execute_mock:
            gateway.ManagementCommandGateway({'character-animation':CharacterAnimationManager().handle}).handle(http_request_handler)
        service_execute_mock.assert_called_once_with('generate',selection_request_record)

    def test_retired_page_returns_gone(self):
        response_status_values=[]
        current_http_handler=SimpleNamespace(command='GET',path='/character-animation/',headers={},server=SimpleNamespace(server_port=8770),wfile=io.BytesIO(),send_response=response_status_values.append,send_header=lambda *current_header_values:None,end_headers=lambda:None)
        self.assertTrue(CharacterAnimationManager().handle(current_http_handler))
        self.assertEqual(response_status_values,[410])
        self.assertIn('이전 관리 화면은 폐기되었습니다.',json.loads(current_http_handler.wfile.getvalue())['error'])









if __name__=='__main__':unittest.main()
