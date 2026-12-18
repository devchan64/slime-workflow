import base64
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from workflow.common.management_gateway import resolve_management_command
from workflow.domains.image.three_reference_generation import (
    decode_reference_image, save_three_reference_inputs, verify_reference_snapshots,
)
from workflow.generators.see_through import assets
from workflow.generators.see_through.service import SeeThroughManager, validate_request


def sample(alpha):
    stream = io.BytesIO()
    Image.new('RGBA', (32, 32), (20, 35, 120, alpha)).save(stream, format='PNG')
    return base64.b64encode(stream.getvalue()).decode()


class SeeThroughTests(unittest.TestCase):
    def setUp(self):
        self.payload = dict(action='generate', images=[sample(128)], seed=42)

    def test_reviewed_resume_preserves_job_and_rechecks_inputs(self):
        from contextlib import nullcontext
        with TemporaryDirectory() as tmp:
            manager = SeeThroughManager()
            manager.job_storage_root = Path(tmp)
            manager.current_assets_validator = lambda: None
            job = Path(tmp)/'2026-12-18_11-11-50-18ad2fc4'
            job.mkdir()
            saved = save_three_reference_inputs(job, validate_request(self.payload), preserve_alpha=True)
            request = job/'request.json'
            request.write_text(json.dumps(saved))
            status = job/'status.json'
            for command in ('resume-preview','resume-reviewed'):
                payload = {'id':job.name}
                if command == 'resume-reviewed':
                    payload['expected_resume_fingerprint'] = 'a'*64
                self.assertIsNotNone(resolve_management_command('see-through',command,payload))
            with (patch.object(manager,'inspect_video_resume_availability',return_value='available'),
                  patch('workflow.common.reference_video_generation.recover_interrupted_video_job'),
                  patch('workflow.common.model_prepare_process.hold_registered_preparation_guard',return_value=nullcontext()),
                  patch('workflow.common.gpu_job_queue.launch_gpu_process') as launch):
                for state in ('queued','running','completed'):
                    status.write_text(json.dumps({'status':state}))
                    with self.assertRaises(ValueError):
                        manager.preview_generation_resume(job)
                for state in ('failed','cancelled'):
                    status.write_text(json.dumps({'status':state}))
                    preview = manager.preview_generation_resume(job)
                    self.assertEqual(preview['status'],state)
                fingerprint = preview['expected_resume_fingerprint']
                request.write_text(json.dumps(dict(saved,seed=43)))
                with self.assertRaises(ValueError):
                    manager.resume_reviewed_generation_job(job,fingerprint)
                request.write_text(json.dumps(dict(saved,steps=99)))
                with self.assertRaises(ValueError):
                    manager.preview_generation_resume(job)
                request.write_text(json.dumps(saved))
                launch.assert_not_called()
                (job/'cancel.request').touch()
                result = manager.resume_reviewed_generation_job(job,fingerprint)
                self.assertEqual(result,{'id':job.name,'status':'queued'})
                self.assertEqual(launch.call_args.args[1:3],(job,'see-through'))
                self.assertEqual(json.loads(request.read_text()),saved)
                self.assertFalse((job/'cancel.request').exists())
                with self.assertRaises(ValueError):
                    manager.resume_reviewed_generation_job(job,fingerprint)
                launch.assert_called_once()
                status.write_text(json.dumps({'status':'failed'}))
                (job/'reference-1.png').write_bytes(b'changed')
                with self.assertRaises(ValueError):
                    manager.preview_generation_resume(job)

    def test_transparent_snapshot_preserves_alpha_and_default_rejects(self):
        checked = validate_request(self.payload)
        self.assertEqual((checked['resolution'], checked['steps']), (1024, 120))
        with self.assertRaises(ValueError):
            decode_reference_image(self.payload['images'][0])
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            record = save_three_reference_inputs(folder, checked, preserve_alpha=True)
            verify_reference_snapshots(folder, record)
            self.assertEqual((folder/'reference-1.png').read_bytes(), base64.b64decode(self.payload['images'][0]))

    def test_omitted_seed_is_random_and_explicit_seed_is_preserved(self):
        request={k:v for k,v in self.payload.items() if k!='seed'}
        with patch('workflow.generators.see_through.service.secrets.randbelow',side_effect=[0,2147483647]) as rng:
            self.assertEqual(validate_request(request)['seed'],0)
            self.assertEqual(validate_request(request)['seed'],2147483647)
            self.assertEqual(validate_request(self.payload)['seed'],42)
            with self.assertRaises(ValueError):
                validate_request(dict(request,seed=None))
            self.assertEqual(rng.call_count,2)
            rng.assert_called_with(2**31)

    def test_supported_steps(self):
        for steps in (60, 80, 100, 120):
            self.assertEqual(validate_request(dict(self.payload, steps=steps))['steps'], steps)
        for steps in (119, 120.0, '120', True):
            with self.assertRaises(ValueError):
                validate_request(dict(self.payload, steps=steps))

    def test_reject_invalid_request(self):
        for change in (dict(images=[]), dict(images=[sample(0)]), dict(seed=True),
                       dict(seed=-1), dict(seed=2**31), dict(resolution=4096),
                       dict(images=['not png']), dict(model='other'), dict(history_tag='a\nb')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_request({**self.payload, **change})

    def test_gateway_and_worker(self):
        self.assertEqual(resolve_management_command('see-through', 'generate', self.payload),
                         ('POST', '/see-through/jobs'))
        manager = SeeThroughManager()
        self.assertEqual(manager.select_generation_service(), 'see-through')
        self.assertTrue((assets.ROOT / manager.select_generation_runner()).is_file())
        with self.assertRaises(ValueError):
            resolve_management_command('see-through', 'prepare', dict(action='prepare', repo='other'))

    def test_verified_files_detect_same_size_replacement(self):
        model = {'files': {'file': [4, hashlib.sha256(b'data').hexdigest()]}}
        with TemporaryDirectory() as tmp, patch.object(assets, 'DIRECTORY', Path(tmp)), \
             patch.object(assets, 'MODELS', {'part': model}):
            path = Path(tmp)/'part/file'
            path.parent.mkdir()
            path.write_bytes(b'data')
            self.assertEqual(assets.missing_files(), ['part/file'])
            assets.prepare()
            self.assertEqual(assets.missing_files(), [])
            path.rename(path.with_suffix('.old'))
            path.write_bytes(b'changed'[:4])
            self.assertEqual(assets.missing_files(), ['part/file'])
            self.assertIsNone(assets.verified_identity(path, *model['files']['file']))

    def test_composite_pairs_depth_by_name_and_preserves_transparency(self):
        from workflow.generators.see_through.psd_preview import compose
        def layer(name, rgba):
            return dict(name=name, x=0, y=0, width=1, height=1, opacity=1,
                        png=base64.b64encode(bytes(rgba)).decode())
        color = dict(width=2,height=1,layers=[layer('front',[40,20,10,255]),layer('back',[255]*4)])
        depth = dict(width=2,height=1,layers=[layer('back',[200]*4),layer('front',[10]*4)])
        with TemporaryDirectory() as tmp, patch('workflow.generators.see_through.psd_preview.extract',
                                                 side_effect=[color,depth]):
            png,count = compose(Path(tmp))
            self.assertEqual(count,2)
            with Image.open(io.BytesIO(png)) as image:
                self.assertEqual(image.getpixel((0,0)),(40,20,10,255))
                self.assertEqual(image.getpixel((1,0)),(0,0,0,0))

    def test_result_routes_only_expose_completed_files(self):
        from http.server import SimpleHTTPRequestHandler
        from fastapi.testclient import TestClient
        from workflow.common.management_asgi import build_management_application
        with TemporaryDirectory() as tmp, patch.object(assets, 'JOBS', Path(tmp)):
            job = '2026-12-17_11-22-33-12345678'
            attempt = 'a'*32
            folder = Path(tmp)/job
            out = folder/'attempts'/attempt
            out.mkdir(parents=True)
            app = build_management_application(SimpleHTTPRequestHandler, Path(tmp), Path(tmp)/'source.json', 8770, [])
            url = '/management/assistant/see-through/'+job+'/'
            with TestClient(app) as client:
                (out/'reference-1.psd').write_bytes(b'8BPS')
                Image.new('RGBA', (16,32), (40,80,160,255)).save(folder/'reference-1.png')
                (folder/'request.json').write_text(json.dumps({'references':['reference-1.png']}))
                original = client.get(url+'original.rgba')
                self.assertEqual(original.status_code, 200)
                self.assertEqual(len(original.content), 1024*1024*4)
                self.assertEqual(original.content[:4], bytes(4))
                self.assertEqual(original.content[2048:2052], bytes([40,80,160,255]))
                for state, code in [('running',404),('failed',404),('completed',200)]:
                    (folder/'status.json').write_text(json.dumps(dict(status=state, attempt=attempt)))
                    self.assertEqual(client.get(url+'layers.psd').status_code, code)
                    if state != 'completed':
                        self.assertEqual(client.get(url+'layers.json').status_code, 404)
                with patch('workflow.generators.see_through.psd_preview.read_preview', return_value={'layers':[]}) as read:
                    self.assertEqual(client.get(url+'layers.json').json(), {'layers':[], 'attempt':attempt, 'stack':None})
                    read.assert_called_once_with(out/'reference-1.psd')
                endpoint = url+'order/'+attempt
                headers = {'origin':'http://testserver'}
                stack = dict(order=[1,0], manual=[0], strokes=[
                    dict(points=[[400,218],[400,320]], radius=45, value=1, serial=1)])
                with patch('workflow.generators.see_through.psd_preview.read_preview',
                           side_effect=lambda path: {'layers':[{},{}]}), patch(
                               'workflow.generators.see_through.psd_preview._render_frame',return_value=b'ordered'):
                    self.assertEqual(client.post(endpoint,json=stack).status_code,403)
                    self.assertEqual(client.post(endpoint,json=stack,headers=headers).json(),{'saved':True})
                    for invalid in (dict(stack,order=[1,1]),dict(stack,strokes=[dict(stack['strokes'][0],value=3)])):
                        self.assertEqual(client.post(endpoint,json=invalid,headers=headers).status_code,422)
                    self.assertEqual((out/'output-000.png').read_bytes(),b'ordered')
                    self.assertEqual(client.get(url+'layers.json').json()['stack'],stack)
                    self.assertEqual((out/'reference-1.psd').read_bytes(),b'8BPS')
                    reset = dict(order=[1,0], manual=[])
                    self.assertEqual(client.post(endpoint,json=reset,headers=headers).status_code,200)
                    self.assertEqual(client.get(url+'layers.json').json()['stack'],reset)
                (out/'layer-order.json').unlink()
                (out/'output-000.png').write_bytes(b'original')
                endpoint = url+'merge/'+attempt
                image = io.BytesIO()
                Image.new('RGBA',(1024,1024),(12,34,56,255)).save(image,'PNG')
                data = dict(scope='selected', visible=[False,True,True],
                            stack=dict(order=[2,1,0],manual=[]))
                payload = dict(data,png=base64.b64encode(image.getvalue()).decode())
                with patch('workflow.generators.see_through.psd_preview.read_preview',
                           side_effect=lambda path: {'layers':[{}, {}, {}]}):
                    self.assertEqual(client.post(endpoint,json=payload).status_code,403)
                    self.assertEqual(client.post(endpoint,json=payload,headers=headers).status_code,200)
                    self.assertEqual(client.get(url+'layers.json').json()['merge'],data)
                    saved = (out/'output-000.png').read_bytes()
                    self.assertEqual(Image.open(io.BytesIO(saved)).getpixel((0,0)),(12,34,56,255))
                    self.assertEqual(client.get(url+'preview.png').content,saved)
                    for invalid in (dict(payload,visible=[False,False,False]),dict(payload,png='bad')):
                        self.assertEqual(client.post(endpoint,json=invalid,headers=headers).status_code,422)
                    self.assertEqual(client.get(url+'layers.json').json()['merge'],data)
                    pattern = dict(source=0, target=1, size=16, pick=[20, 30], feather=4,
                                   strokes=stack['strokes'])
                    corrected = dict(payload, stack=dict(data['stack'], patterns=[pattern]))
                    self.assertEqual(client.post(endpoint, json=corrected, headers=headers).status_code, 200)
                    for invalid in (dict(pattern, target=3), dict(pattern, pick=[0, 1024]),
                                    dict(pattern, strokes=[]), dict(pattern, feather=-1)):
                        bad = dict(payload, stack=dict(data['stack'], patterns=[invalid]))
                        self.assertEqual(client.post(endpoint, json=bad, headers=headers).status_code, 422)
                    self.assertEqual(client.get(url+'layers.json').json()['merge']['stack'], corrected['stack'])
                    self.assertEqual((out/'reference-1.psd').read_bytes(), b'8BPS')
                    single = dict(payload,visible=[True,False,False])
                    self.assertEqual(client.post(endpoint,json=single,headers=headers).status_code,200)
                    self.assertEqual(client.get(url+'layers.json').json()['merge']['visible'],single['visible'])
                    self.assertEqual(client.post(endpoint,json=dict(payload,scope='all'),headers=headers).status_code,200)
                    self.assertEqual(client.get(url+'layers.json').json()['merge']['scope'],'all')
                    # 복구할 PSD가 없으면 기존 저장본과 출력을 함께 유지한다.
                    self.assertEqual(client.post(endpoint,json={'remove':True},headers=headers).status_code,422)
                    self.assertEqual(client.get(url+'layers.json').json()['merge']['scope'],'all')
                    self.assertEqual((out/'output-000.png').read_bytes(),saved)
                    with patch('workflow.generators.see_through.psd_preview._render_frame',return_value=b'composite'):
                        self.assertEqual(client.post(endpoint,json={'remove':True},headers=headers).status_code,200)
                        self.assertEqual((out/'output-000.png').read_bytes(),b'composite')
                        (out/'output-000.png').unlink()
                        self.assertEqual(client.get(url+'preview.png').content,b'composite')
                        self.assertEqual((out/'output-000.png').read_bytes(),b'composite')
                self.assertEqual(client.get(url+'status.json').status_code, 404)
                (out/'reference-1_depth.psd').symlink_to(folder/'status.json')
                self.assertEqual(client.get(url+'depth.psd').status_code, 404)
                self.assertEqual(client.get(url+'depth.json').status_code, 404)

    def test_worker_progress_keeps_queue_metrics(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            attempt = 'b'*32
            out = folder/'attempts'/attempt
            out.mkdir(parents=True)
            (folder/'current-attempt.json').write_text(json.dumps({'id':attempt}))
            (folder/'status.json').write_text('{"status":"running"}')
            metrics = dict(stage='inference', step=33, step_total=60,
                           started_at='2026-12-17T12:00:05+09:00', updated_at='2026-12-17T12:03:00+09:00',
                           estimate={}, inference_estimate=dict(basis='steps', sample_count=5, scope='inference',
                                                                remaining=120, completion='2026-12-17T12:05:00+09:00'))
            (out/'metrics.json').write_text(json.dumps(metrics))
            queue = dict(started_at='2026-12-17T12:00:00+09:00', estimate={}, step=0)
            with patch('workflow.common.queue_generation_telemetry.read_queue_generation_metrics', return_value=queue):
                status = SeeThroughManager().read_generation_status_record(folder)
            self.assertEqual(status['metrics'], queue)
            self.assertEqual(status['progress_event']['generation.step'], 33)
            self.assertEqual(status['progress_event']['generation.estimate.remaining_seconds'], 120)


class SeeThroughAttentionTests(unittest.TestCase):
    def test_only_gfx1151_vae_d512_uses_math_and_restores_backend(self):
        from types import SimpleNamespace
        from workflow.generators.see_through.rocm import install_vae_attention
        from torch.backends.cuda import flash_sdp_enabled, math_sdp_enabled

        class Attention:
            heads = 1
            to_q = SimpleNamespace(out_features=512)

            def processor(self, attn, hidden, **kwargs):
                self_seen.append((flash_sdp_enabled(), math_sdp_enabled(), kwargs))
                return hidden

            def set_processor(self, processor):
                self.processor = processor

        self_seen = []
        modules = {f'{block}.mid_block.attentions.0': Attention() for block in ('encoder', 'decoder', 'unet')}
        vae = SimpleNamespace(named_modules=modules.items)
        self.assertEqual(install_vae_attention(vae, 'gfx1100'), [])
        initial = (flash_sdp_enabled(), math_sdp_enabled())
        self.assertEqual(install_vae_attention(vae, 'gfx1151:xnack-'), list(modules)[:2])
        for module in modules.values():
            self.assertEqual(module.processor(module, 'input', attention_mask='mask', temb='time'), 'input')
            self.assertEqual((flash_sdp_enabled(), math_sdp_enabled()), initial)
        self.assertEqual([event[:2] for event in self_seen], [(False, True), (False, True), initial])
        self.assertEqual(self_seen[0][2]['attention_mask'], 'mask')
        self.assertEqual(self_seen[0][2]['temb'], 'time')


class SeeThroughResidencyTests(unittest.TestCase):
    def test_models_and_hooks_reused_but_steps_and_seed_are_per_job(self):
        import os
        import sys
        from types import SimpleNamespace as NS
        from unittest.mock import Mock, call
        from workflow.generators.see_through import worker

        def pipeline():
            return NS(vae=Mock(), trans_vae=Mock(), unet=Mock(), text_encoder=Mock(),
                      text_encoder_2=Mock(), scheduler=NS(step=lambda: (1,)), to=Mock())

        color, depth = pipeline(), pipeline()
        api = Mock()
        api.KDiffusionStableDiffusionXLPipeline.from_pretrained.return_value = color
        api.MarigoldDepthPipeline.from_pretrained.return_value = depth
        def infer(*args, **kwargs):
            folder = Path(kwargs['save_dir'])/'reference-1'
            folder.mkdir()
            Image.new('RGBA',(1,1),'white').save(folder/'reconstruction.png')
            color.scheduler.step()
            color.scheduler.step()
        api.apply_layerdiff.side_effect = infer
        api.apply_marigold.side_effect = lambda *a, **kw: depth.scheduler.step()
        fake_torch = Mock(__version__='test', Tensor=bytes)
        fake_torch.cuda.get_device_properties.return_value.gcnArchName='gfx1151'
        fake_torch.cuda.get_device_name.return_value='test'
        fake_torch.cuda.memory._snapshot.return_value={}
        fake_torch.version.hip='test'
        psd = Mock()
        psd.PSDImage.open.return_value=[NS(width=1,height=1)]
        seeds=Mock()
        modules={'torch':fake_torch, 'diffusers':Mock(), 'psd_tools':psd,
                 'utils':NS(inference_utils=api), 'utils.torch_utils':NS(seed_everything=seeds)}
        with (TemporaryDirectory() as tmp, patch.dict(sys.modules, modules),
              patch.dict(os.environ, SLIME_GPU_RESIDENT_KEY='test'), patch.object(sys,'path',sys.path.copy()),
              patch('workflow.generators.see_through.psd_preview.compose',return_value=(b'composite',1)),
              patch.object(worker,'_pipelines',{}), patch.object(worker,'install_vae_attention',return_value=[]) as install):
            for seed,mode in [(42,'load'),(43,'reuse')]:
                out=Path(tmp)/str(seed)
                out.mkdir()
                recorder=Mock()
                worker.separate(out,out,dict(seed=seed,resolution=1024,steps=60),recorder)
                self.assertEqual((out/'output-000.png').read_bytes(),b'composite')
                self.assertEqual(recorder.record_generation_step.call_args_list,[call(1),call(2)])
                self.assertEqual(json.loads((out/'runtime-environment.json').read_text())['residency'],mode)
        self.assertEqual(seeds.call_args_list,[call(42),call(43)])
        self.assertEqual(install.call_count,2)
        color.unet.register_forward_hook.assert_called_once()
        depth.unet.register_forward_hook.assert_called_once()
        api.KDiffusionStableDiffusionXLPipeline.from_pretrained.assert_called_once()
        api.MarigoldDepthPipeline.from_pretrained.assert_called_once()
