"""MiniMax H3 등록과 입력·작업 계약."""
import base64
import io
import unittest
from unittest.mock import patch
from PIL import Image
from generators.minimax_h3.contracts import validate_request
from workflow.common.management_gateway import MANAGEMENT_SERVICE_COMMANDS, MANAGEMENT_SERVICE_ROUTES
from workflow.common.gpu_job_queue import GPU_EXCLUSIVE_SERVICES, GPU_MEMORY_REQUIREMENTS, is_dedicated_gpu_source_verifiable
from workflow.domains.hermes_agent.video_operations import make_hermes_video_source_manager, validate_hermes_video_service


def png(width=768,height=768):
    buffer=io.BytesIO();Image.new('RGB',(width,height),'white').save(buffer,format='PNG')
    return base64.b64encode(buffer.getvalue()).decode('ascii')


class MiniMaxH3GeneratorTests(unittest.TestCase):
    def test_history_tag_is_validated_without_changing_model_tag(self):
        result=validate_request({**self.request,'history_tag':' 걷기 '})
        self.assertEqual((result['history_tag'],result['tag']),('걷기','minimax-h3-i2v'))
        with self.assertRaises(ValueError): validate_request({**self.request,'history_tag':'bad\nline'})

    def test_landscape_1024x768_accepts_matching_first_frame(self):
        request={**self.request,'mode':'first','width':1024,'height':768,'frames':73,'images':[png(1024,768)]}
        result=validate_request(request)
        self.assertEqual((result['width'],result['height'],result['frames']),(1024,768,73))
        with self.assertRaises(ValueError):
            validate_request({**request,'images':[png(768,768)]})

    def test_square_1280_short_clip(self):
        request = {**self.request, "mode": "first", "width": 1280, "height": 1280, "frames": 39, "images": [png(1280, 1280)]}
        self.assertEqual(validate_request(request)["frames"], 39)
        with self.assertRaises(ValueError):
            validate_request({**request, "images": [png(1280, 1024)]})

    def test_portrait_first_last_512x768(self):
        image = png(512, 768)
        request = dict(action="generate", mode="first_last", images=[image, image], prompt="Idle",
                       width=512, height=768, frames=124, steps=4, turbo=True, seed=42)
        self.assertEqual(validate_request(request)["images"], [image, image])
        with self.assertRaises(ValueError):
            validate_request({**request, "images": [image, png()]})

    def test_encoder_path_conflict_reports_not_ready_for_all_consumers(self):
        from generators.minimax_h3 import contracts as video
        from generators.minimax_h3_image import contracts as image
        from workflow.generators.minimax_h3_ref2va import assets as ref
        for module in (video, image, ref):
            with self.subTest(module=module.__name__), patch.object(module, 'current_files', side_effect=ValueError('경로 충돌')):
                result = module.inspect_runtime()
                self.assertFalse(result['ready'])
                self.assertIn('경로 충돌', result['message'])
                if module is image:
                    self.assertFalse(result['generation_ready'])

    def setUp(self):
        self.request={'action':'generate','prompt':'  Step and slash.  ','images':[png()],'width':768,'height':768,'frames':124,'steps':8,'seed':42}

    def test_request_preserves_validated_fixed_settings(self):
        result=validate_request(self.request)
        self.assertEqual(result['prompt'],'Step and slash.')
        self.assertEqual(result['tag'],'minimax-h3-i2v')
        self.assertEqual(validate_request({**self.request,'width':768,'height':448,'images':[png(832,480)]},allow_legacy=True)['width'],768)
        for name,value in (('width',800),('height',432),('frames',74),('steps',0),('seed',True)):
            with self.subTest(name=name),self.assertRaises(ValueError):
                validate_request({**self.request,name:value})
        with self.assertRaises(ValueError):validate_request({**self.request,'images':[png(640,480)]})
        with self.assertRaises(ValueError):validate_request({**self.request,'prompt':'  '})

    def test_736p_inputs_match_output_size(self):
        request={**self.request,'width':1280,'height':736,'images':[png(1280,736)]}
        with self.assertRaises(ValueError): validate_request(request)
        self.assertEqual(validate_request(request,allow_legacy=True)['width'],1280)
        with self.assertRaises(ValueError): validate_request({**request,'height':720,'images':[png(1280,720)]})
        self.assertEqual(validate_request({**request,'height':720,'images':[png(1280,720)]},allow_legacy=True)['height'],720)
        with self.assertRaises(ValueError): validate_request({**request,'images':[png()]})

    def test_square_inputs_match_output_size_and_legacy_restore(self):
        from workflow.domains.image.three_reference_generation import save_three_reference_inputs
        from workflow.domains.minimax_h3.input_restore import load_saved_input
        import json, tempfile
        from pathlib import Path
        request={**self.request,'mode':'first_last','width':1024,'height':1024,'images':[png(1024,1024),png(1024,1024)]}
        validated=validate_request(request)
        self.assertEqual((validated['width'],validated['height']),(1024,1024))
        with self.assertRaises(ValueError): validate_request({**request,'images':[png(1024,1024),png()]},allow_legacy=True)
        with tempfile.TemporaryDirectory() as tmp:
            job='2026-11-27_11-07-54-bd6804c6'; directory=Path(tmp)/job;directory.mkdir()
            (directory/'request.json').write_text(json.dumps(save_three_reference_inputs(directory,validated)))
            loaded=load_saved_input(Path(tmp),job)['request']
            self.assertEqual((loaded['width'],loaded['height']),(1024,1024))
            self.assertEqual(len(loaded['images']),2)

    def test_1216_square_input_and_saved_restore(self):
        import json, tempfile
        from pathlib import Path
        from workflow.domains.image.three_reference_generation import save_three_reference_inputs
        from workflow.domains.minimax_h3.input_restore import load_saved_input
        request={**self.request,'width':1216,'height':1216,'mode':'first_last','images':[png(1216,1216),png(1216,1216)]}
        with self.assertRaises(ValueError): validate_request(request)
        validated=validate_request(request,allow_legacy=True)
        self.assertEqual((validated['width'],validated['height']),(1216,1216))
        with self.assertRaises(ValueError): validate_request({**request,'images':[png(1024,1024),png(1216,1216)]},allow_legacy=True)
        with tempfile.TemporaryDirectory() as tmp:
            job='2026-11-27_11-07-54-bd6804c6'; directory=Path(tmp)/job;directory.mkdir()
            (directory/'request.json').write_text(json.dumps(save_three_reference_inputs(directory,validated)))
            restored=load_saved_input(Path(tmp),job)['request']
            self.assertEqual((restored['width'],restored['height']),(1216,1216))
            self.assertEqual(len(restored['images']),2)

    def test_512_square_first_frame_and_restore(self):
        import json, tempfile
        from pathlib import Path
        from workflow.domains.image.three_reference_generation import save_three_reference_inputs
        from workflow.domains.minimax_h3.input_restore import load_saved_input
        request={**self.request,'width':512,'height':512,'mode':'first','images':[png(512,512)]}
        with self.assertRaises(ValueError): validate_request(request)
        valid=validate_request(request,allow_legacy=True)
        with self.assertRaises(ValueError): validate_request({**request,'images':[png()]},allow_legacy=True)
        with tempfile.TemporaryDirectory() as tmp:
            job='2026-11-27_11-07-54-bd6804c6';directory=Path(tmp)/job;directory.mkdir()
            (directory/'request.json').write_text(json.dumps(save_three_reference_inputs(directory,valid)))
            restored=load_saved_input(Path(tmp),job)['request']
            self.assertEqual((restored['width'],restored['height']),(512,512))

    def test_1216_by_1024_input_and_saved_restore(self):
        import json, tempfile
        from pathlib import Path
        from workflow.domains.image.three_reference_generation import save_three_reference_inputs
        from workflow.domains.minimax_h3.input_restore import load_saved_input
        request={**self.request,'width':1216,'height':1024,'mode':'first_last','images':[png(1216,1024),png(1216,1024)]}
        with self.assertRaises(ValueError): validate_request(request)
        validated=validate_request(request,allow_legacy=True)
        self.assertEqual((validated['width'],validated['height']),(1216,1024))
        with self.assertRaises(ValueError): validate_request({**request,'images':[png(1024,1024),png(1216,1024)]},allow_legacy=True)
        with tempfile.TemporaryDirectory() as tmp:
            job='2026-11-27_11-07-54-bd6804c6';directory=Path(tmp)/job;directory.mkdir()
            (directory/'request.json').write_text(json.dumps(save_three_reference_inputs(directory,validated)))
            restored=load_saved_input(Path(tmp),job)['request']
            self.assertEqual((restored['width'],restored['height']),(1216,1024))
            self.assertEqual(len(restored['images']),2)

    def test_1344_by_768_input_and_saved_restore(self):
        import json, tempfile
        from pathlib import Path
        from workflow.domains.image.three_reference_generation import save_three_reference_inputs
        from workflow.domains.minimax_h3.input_restore import load_saved_input
        request={**self.request,'width':1344,'height':768,'mode':'first_last','images':[png(1344,768),png(1344,768)]}
        validated=validate_request(request)
        self.assertEqual((validated['width'],validated['height']),(1344,768))
        with self.assertRaises(ValueError): validate_request({**request,'images':[png(1280,736),png(1344,768)]})
        with tempfile.TemporaryDirectory() as tmp:
            job='2026-11-27_11-07-54-bd6804c6';directory=Path(tmp)/job;directory.mkdir()
            (directory/'request.json').write_text(json.dumps(save_three_reference_inputs(directory,validated)))
            restored=load_saved_input(Path(tmp),job)['request']
            self.assertEqual((restored['width'],restored['height']),(1344,768))
            self.assertEqual(len(restored['images']),2)

    def test_1920_by_1088_input_and_saved_restore(self):
        import json, tempfile
        from pathlib import Path
        from workflow.domains.image.three_reference_generation import save_three_reference_inputs
        from workflow.domains.minimax_h3.input_restore import load_saved_input
        request={**self.request,'width':1920,'height':1088,'mode':'first_last','images':[png(1920,1088),png(1920,1088)]}
        validated=validate_request(request)
        with self.assertRaises(ValueError): validate_request({**request,'images':[png(1344,768),png(1920,1088)]})
        with tempfile.TemporaryDirectory() as tmp:
            job='2026-11-27_11-07-54-bd6804c6';directory=Path(tmp)/job;directory.mkdir()
            (directory/'request.json').write_text(json.dumps(save_three_reference_inputs(directory,validated)))
            restored=load_saved_input(Path(tmp),job)['request']
            self.assertEqual((restored['width'],restored['height'],len(restored['images'])),(1920,1088,2))

    def test_1280_by_1024_107_frame_first_last(self):
        request={**self.request,'width':1280,'height':1024,'frames':107,'mode':'first_last','images':[png(1280,1024),png(1280,1024)]}
        result=validate_request(request)
        self.assertEqual((result['width'],result['height'],result['frames']),(1280,1024,107))
        with self.assertRaises(ValueError): validate_request({**request,'images':[png(768,768),png(1280,1024)]})

    def test_768_by_1344_input_and_saved_restore(self):
        import json, tempfile
        from pathlib import Path
        from workflow.domains.image.three_reference_generation import save_three_reference_inputs
        from workflow.domains.minimax_h3.input_restore import load_saved_input
        request={**self.request,'width':768,'height':1344,'mode':'first_last','images':[png(768,1344),png(768,1344)]}
        validated=validate_request(request)
        self.assertEqual((validated['width'],validated['height']),(768,1344))
        with self.assertRaises(ValueError): validate_request({**request,'images':[png(1344,768),png(768,1344)]})
        with tempfile.TemporaryDirectory() as tmp:
            job='2026-11-27_11-07-54-bd6804c6';directory=Path(tmp)/job;directory.mkdir()
            (directory/'request.json').write_text(json.dumps(save_three_reference_inputs(directory,validated)))
            restored=load_saved_input(Path(tmp),job)['request']
            self.assertEqual((restored['width'],restored['height']),(768,1344))
            self.assertEqual(len(restored['images']),2)

    def test_768_by_768_input_and_saved_restore(self):
        import json, tempfile
        from pathlib import Path
        from workflow.domains.image.three_reference_generation import save_three_reference_inputs
        from workflow.domains.minimax_h3.input_restore import load_saved_input
        request={**self.request,'width':768,'height':768,'mode':'first_last','images':[png(768,768),png(768,768)]}
        validated=validate_request(request)
        self.assertEqual((validated['width'],validated['height']),(768,768))
        with self.assertRaises(ValueError): validate_request({**request,'images':[png(512,512),png(768,768)]})
        with tempfile.TemporaryDirectory() as tmp:
            job='2026-11-27_11-07-54-bd6804c6';directory=Path(tmp)/job;directory.mkdir()
            (directory/'request.json').write_text(json.dumps(save_three_reference_inputs(directory,validated)))
            restored=load_saved_input(Path(tmp),job)['request']
            self.assertEqual((restored['width'],restored['height']),(768,768))
            self.assertEqual(len(restored['images']),2)

    def test_steps_and_optional_turbo(self):
        for steps in (4, 8):
            self.assertEqual(validate_request({**self.request,'steps':steps,'turbo':True})['steps'],steps)
        for steps in (2, 6, 20, 50):
            with self.subTest(steps=steps):
                self.assertEqual(validate_request({**self.request,'steps':steps,'turbo':False})['steps'],steps)
                with self.assertRaises(ValueError): validate_request({**self.request,'steps':steps,'turbo':True})
        self.assertEqual(validate_request({**self.request,'steps':6,'turbo':True},allow_legacy=True)['steps'],6)
        for steps in (0, 1, 52, True, 1.5):
            with self.subTest(steps=steps), self.assertRaises(ValueError):
                validate_request({**self.request,'steps':steps,'turbo':False})
        with self.assertRaises(ValueError): validate_request({**self.request,'turbo':'false'})

    def test_motion_lora_selection_and_legacy(self):
        from generators.minimax_h3.contracts import selected_motion_lora
        self.assertEqual(selected_motion_lora(validate_request(self.request)), ('none', 0))
        for name in ('combat_base_v2',):
            request={**self.request,'motion_lora':name,'motion_lora_weight':0.45}
            self.assertEqual(selected_motion_lora(validate_request(request)), (name, 0.45))
        legacy={**self.request,'motion_lora':'motion_repair_v2','motion_lora_weight':0.45}
        with self.assertRaises(ValueError): validate_request(legacy)
        self.assertEqual(selected_motion_lora(validate_request(legacy,allow_legacy=True)), ('motion_repair_v2',0.45))
        with self.assertRaisesRegex(ValueError, '폐기'): validate_request({**self.request,'weapon_combat_weight':0.45})
        self.assertEqual(selected_motion_lora(validate_request({**self.request,'weapon_combat_weight':0.45},allow_legacy=True)), ('weapon_combat', 0.45))
        for changes in ({'motion_lora':'other','motion_lora_weight':0.5}, {'motion_lora':'weapon_combat','motion_lora_weight':0}, {'motion_lora':'none','motion_lora_weight':0.5}, {'motion_lora':'weapon_combat','motion_lora_weight':True}, {'motion_lora':'weapon_combat','motion_lora_weight':float('nan')}, {'weapon_combat_weight':0.5,'motion_lora':'weapon_combat','motion_lora_weight':0.5}):
            with self.subTest(changes=changes), self.assertRaises(ValueError): validate_request({**self.request,**changes})

    def test_weapon_combat_is_retired_for_new_requests(self):
        request={**self.request,'motion_lora':'weapon_combat','motion_lora_weight':0.45}
        with self.assertRaisesRegex(ValueError, '폐기'): validate_request(request)
        self.assertEqual(validate_request(request,allow_legacy=True)['prompt'], 'Step and slash.')
        self.assertEqual(validate_request({**self.request,'prompt':'A bunny moves.'})['prompt'], 'A bunny moves.')

    def test_modes_and_frame_lengths(self):
        for mode,images in [('text',[]),('first',[png()]),('last',[png()]),('first_last',[png(),png()])]:
            with self.subTest(mode=mode):
                request={**self.request,'mode':mode,'images':images,'frames':192}
                self.assertEqual(validate_request(request)['mode'],mode)
                with self.assertRaises(ValueError):
                    validate_request({**request,'images':images+[png()]})
        for frames in (123,125,346,362,True):
            with self.subTest(frames=frames), self.assertRaises(ValueError):
                validate_request({**self.request,'frames':frames})

    def test_output_duration_limits_and_legacy_read(self):
        for frames in (48,55,57,90,96,120,123,346,362):
            with self.subTest(frames=frames), self.assertRaises(ValueError):
                validate_request({**self.request,'frames':frames})
        for frames in (22,39,56,73,107,124,141,345):
            with self.subTest(frames=frames):
                self.assertEqual(validate_request({**self.request,'frames':frames})['frames'],frames)
        for frames in (39,48,56,90):
            with self.subTest(legacy=frames):
                self.assertEqual(validate_request({**self.request,'frames':frames},allow_legacy=True)['frames'],frames)

    def test_experimental_56_frames_with_start_and_end_images(self):
        request={**self.request,'mode':'first_last','images':[png(),png()],'frames':56}
        for allow_legacy in (False,True):
            with self.subTest(allow_legacy=allow_legacy):
                self.assertEqual(validate_request(request,allow_legacy=allow_legacy)['frames'],56)

    def test_saved_inputs_roundtrip_new_modes_and_legacy(self):
        import tempfile
        from pathlib import Path
        from workflow.domains.image.three_reference_generation import save_three_reference_inputs
        from workflow.domains.minimax_h3.input_restore import load_saved_input
        import json
        for mode,images in [(None,[png()]),('text',[]),('last',[png()]),('first_last',[png(),png()])]:
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                job='2026-11-27_11-07-54-bd6804c6'; path=Path(tmp)/job; path.mkdir()
                request={**self.request,'images':images,'prompt':self.request['prompt'].strip()}
                if mode: request['mode']=mode
                saved=save_three_reference_inputs(path,validate_request(request))
                (path/'request.json').write_text(json.dumps(saved))
                self.assertEqual(load_saved_input(Path(tmp),job)['request'],{**request,'step_convention':'diffusers'})

    def test_legacy_evaluation_count_restores_equivalent_diffusers_argument(self):
        import json, tempfile
        from pathlib import Path
        from workflow.domains.image.three_reference_generation import save_three_reference_inputs
        from workflow.domains.minimax_h3.input_restore import load_saved_input
        job='2026-11-27_11-07-54-bd6804c6'
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)/job; directory.mkdir()
            request={**self.request,'prompt':'Step and slash.','steps':4}
            saved=save_three_reference_inputs(directory,request)
            (directory/'request.json').write_text(json.dumps(saved))
            restored=load_saved_input(Path(tmp),job)['request']
            self.assertEqual((restored['steps'], restored['step_convention']), (5, 'diffusers'))

    def test_short_legacy_job_remains_readable(self):
        import json, tempfile
        from pathlib import Path
        from workflow.domains.image.three_reference_generation import save_three_reference_inputs
        from workflow.domains.minimax_h3.input_restore import load_saved_input
        job='2026-11-27_11-07-54-bd6804c6'
        with tempfile.TemporaryDirectory() as tmp:
            directory=Path(tmp)/job; directory.mkdir()
            request={**self.request,'prompt':'Step and slash.','frames':39,'mode':'first'}
            saved=save_three_reference_inputs(directory,validate_request(request,allow_legacy=True))
            (directory/'request.json').write_text(json.dumps(saved))
            self.assertEqual(load_saved_input(Path(tmp),job)['request'],{**request,'step_convention':'diffusers'})

    def test_motion_lora_saved_inputs_restore(self):
        import json, tempfile
        from pathlib import Path
        from workflow.domains.image.three_reference_generation import save_three_reference_inputs
        from workflow.domains.minimax_h3.input_restore import load_saved_input
        job='2026-11-27_11-07-54-bd6804c6'
        for fields in ({'motion_lora':'combat_base_v2','motion_lora_weight':0.5},{'weapon_combat_weight':0.45}):
            with self.subTest(fields=fields), tempfile.TemporaryDirectory() as tmp:
                directory=Path(tmp)/job;directory.mkdir()
                request={**self.request,'prompt':'Step and slash.',**fields}
                (directory/'request.json').write_text(json.dumps(save_three_reference_inputs(directory,validate_request(request,allow_legacy=True))))
                self.assertEqual(load_saved_input(Path(tmp),job)['request'],{**request,'step_convention':'diffusers'})

    def test_registered_commands_source_and_gpu_reservation(self):
        self.assertEqual(MANAGEMENT_SERVICE_ROUTES['minimax-h3-i2v'],'/minimax-h3-i2v')
        self.assertTrue({'generate','status','history-observe','prioritize','cancel','history-delete','history-reset','model-status'} <= set(MANAGEMENT_SERVICE_COMMANDS['minimax-h3-i2v']))
        manager=make_hermes_video_source_manager('minimax-h3-i2v')
        self.assertEqual(manager.select_generation_service(),'minimax-h3-i2v')
        self.assertEqual(manager.select_generation_runner(),'generators/minimax_h3/worker.py')
        self.assertNotIn('minimax-h3-i2v',GPU_EXCLUSIVE_SERVICES)
        self.assertEqual(GPU_MEMORY_REQUIREMENTS['minimax-h3-i2v'],81920)
        self.assertTrue(is_dedicated_gpu_source_verifiable('minimax-h3-i2v'))
        validate_hermes_video_service('minimax-h3-i2v')

    def test_runtime_reports_missing_files_without_crashing(self):
        from generators.minimax_h3 import contracts
        with patch.object(contracts,'FILES',[(contracts.ROOT/'does-not-exist',1,'')]):
            result=contracts.inspect_runtime()
        self.assertFalse(result['ready']);self.assertIn('does-not-exist',result['missing'])

if __name__=='__main__':unittest.main()
