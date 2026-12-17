"""고정된 See-through V3 실행 환경에서 한 캐릭터의 PSD를 생성한다."""
from contextlib import nullcontext
import gc
import platform
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from workflow.common.gpu_residency import run_resident_jobs
from workflow.common.generation_records import write_record_atomically
from workflow.generators.see_through.rocm import install_vae_attention
from generators.common.reference_video_worker import run_reference_video_worker
from workflow.generators.see_through.assets import DEPS, DIRECTORY, JOBS, MODELS, REVISION, SOURCE, validate


_pipelines = {}


def monitor(pipe, stage, recorder=None):
    # 파이프라인 훅은 한 번만 설치한다. 진행률은 작업마다 새 대상으로 바꾼다.
    if hasattr(pipe, '_slime_progress'):
        pipe._slime_progress.update(recorder=recorder, count=0)
        return
    progress = pipe._slime_progress = dict(recorder=recorder, count=0)
    import torch

    def check(value, name):
        if isinstance(value, torch.Tensor) and value.is_floating_point():
            if not torch.isfinite(value).all().item():
                raise ValueError(f'{stage}/{name} 비유한 값 · {value.shape} {value.dtype} {value.stride()} {value.device}')
        elif isinstance(value, dict):
            for key, part in value.items():
                check(part, f'{name}/{key}')
        elif isinstance(value, (tuple, list)):
            for i, part in enumerate(value):
                check(part, f'{name}/{i}')

    def hook(name, module):
        module.register_forward_hook(lambda mod, args, out: check(out, name))

    for name in ('unet', 'text_encoder', 'text_encoder_2'):
        module = getattr(pipe, name, None)
        if module is not None:
            hook(name, module)
    hook('vae.encoder', pipe.vae.encoder)
    hook('vae.decoder', pipe.vae.decoder)
    if recorder:
        decoder = pipe.trans_vae.decoder
        estimate = decoder.estimate_augmented

        def checked_estimate(*args, **kwargs):
            value = estimate(*args, **kwargs)
            check(value, 'rgba')
            return value

        decoder.estimate_augmented = checked_estimate
    original_step = pipe.scheduler.step

    def step(*args, **kwargs):
        result = original_step(*args, **kwargs)
        check(result, 'scheduler')
        progress['count'] += 1
        if progress['recorder']:
            progress['recorder'].record_generation_step(progress['count'])
        return result

    pipe.scheduler.step = step


def separate(job, attempt, request, recorder):
    if not request.get('profile_unet'):
        return _separate(job, attempt, request, recorder, None)
    from workflow.generators.see_through.unet_profile import UnetProfile
    profile = UnetProfile(attempt, request)
    success = False
    try:
        result = _separate(job, attempt, request, recorder, profile)
        success = True
        return result
    finally:
        try:
            profile.save(success)
        except Exception as exc:
            print('UNet 계측 저장 실패', exc, flush=True)


def _separate(job, attempt, request, recorder, profile):
    os.environ.update(HF_HUB_OFFLINE='1', MPLCONFIGDIR=str(attempt/'runtime-tmp'), OMP_NUM_THREADS='8')
    if not _pipelines:
        sys.path[:0] = [str(SOURCE/'common'), str(DEPS)]
    resident = bool(os.environ.get('SLIME_GPU_RESIDENT_KEY'))
    import torch
    from diffusers import DPMSolverMultistepScheduler
    from psd_tools import PSDImage
    from PIL import Image
    from utils import inference_utils as api
    from utils.torch_utils import seed_everything

    architecture = torch.cuda.get_device_properties(0).gcnArchName
    environment = dict(gpu=torch.cuda.get_device_name(), architecture=architecture,
                       kernel=platform.release(), driver=Path('/sys/module/amdgpu/version').read_text().strip()
                       if Path('/sys/module/amdgpu/version').is_file() else 'unknown',
                       torch=torch.__version__, hip=torch.version.hip, dtype='bfloat16',
                       allocator=torch.cuda.memory._snapshot().get('allocator_settings', {}),
                       seed=request['seed'], resolution=request['resolution'], vae_math_sdpa={},
                       worker_pid=os.getpid(), residency='reuse' if _pipelines else 'load' if resident else 'single')

    def configure_vae(pipeline, name):
        if not hasattr(pipeline, '_slime_attention'):
            pipeline._slime_attention = install_vae_attention(pipeline.vae, architecture)
        selected = pipeline._slime_attention
        environment['vae_math_sdpa'][name] = selected
        write_record_atomically(attempt/'runtime-environment.json', environment)
        print(name, 'VAE math SDPA', selected, flush=True)

    seed = request['seed']
    seed_everything(seed)
    print('See-through', REVISION, torch.cuda.get_device_name(), torch.__version__, torch.version.hip,
          'BF16', seed, request['resolution'], flush=True)
    src = str(job/'reference-1.png')
    folder = attempt/'reference-1'
    recorder.update_generation_stage('load')
    if profile:
        profile.mark('load')
    model = str(DIRECTORY/'layerdiff3d')
    # 배포본에 포함된 DPM++ 스케줄러를 지정해 실행 중 외부 모델 조회를 막는다.
    pipe = _pipelines.get('layerdiff')
    if pipe is None:
        pipe = api.KDiffusionStableDiffusionXLPipeline.from_pretrained(
            model, trans_vae=api.TransparentVAE.from_pretrained(model, subfolder='trans_vae'),
            unet=api.UNetFrameConditionModel.from_pretrained(model, subfolder='unet'),
            scheduler=DPMSolverMultistepScheduler.from_pretrained(model, subfolder='scheduler'))
        for module in (pipe.vae, pipe.trans_vae, pipe.unet, pipe.text_encoder, pipe.text_encoder_2):
            module.to(device='cuda', dtype=torch.bfloat16)
        if resident:
            _pipelines['layerdiff'] = pipe
    configure_vae(pipe, 'layerdiff')
    monitor(pipe, 'layerdiff', recorder)
    api.layerdiff_pipeline = pipe
    recorder.update_generation_stage('inference')
    if profile:
        profile.mark('inference')
    with profile.trace(pipe, torch, 'layerdiff') if profile else nullcontext():
        api.apply_layerdiff(src, model, save_dir=str(attempt), seed=seed,
                            resolution=request['resolution'], num_inference_steps=request['steps']//2)
    pipe._slime_progress['recorder'] = None
    api.layerdiff_pipeline = None
    del pipe
    gc.collect()
    torch.cuda.empty_cache()
    recorder.update_generation_stage('depth')
    if profile:
        profile.mark('depth')
    model = str(DIRECTORY/'marigold')
    depth = _pipelines.get('marigold')
    if depth is None:
        depth = api.MarigoldDepthPipeline.from_pretrained(
            model, unet=api.UNetFrameConditionModel.from_pretrained(model, subfolder='unet'))
        depth.to(device='cuda', dtype=torch.bfloat16)
        if resident:
            _pipelines['marigold'] = depth
    configure_vae(depth, 'marigold')
    monitor(depth, 'marigold')
    api.marigold_pipeline = depth
    if profile:
        profile.mark('depth_inference')
    with profile.trace(depth, torch, 'depth') if profile else nullcontext():
        api.apply_marigold(src, model, save_dir=str(attempt), seed=seed, resolution=768)
    api.marigold_pipeline = None
    recorder.update_generation_stage('save')
    if profile:
        profile.mark('save')
    api.further_extr(str(folder), rotate=False, save_to_psd=True, tblr_split=False)
    for suffix in ('.psd', '_depth.psd'):
        doc = PSDImage.open(attempt/('reference-1'+suffix))
        if not len(doc) or not any(layer.width and layer.height for layer in doc):
            raise ValueError('PSD에 유효한 레이어가 없습니다.')
    with Image.open(folder/'reconstruction.png') as preview:
        if preview.mode != 'RGBA' or not preview.getchannel('A').getbbox():
            raise ValueError('재합성 이미지 오류')
        preview.save(attempt/'output-000.png')
    return dict(attempt=attempt.name, source=REVISION, layers=len(doc),
                models={key: MODELS[key]['revision'] for key in ('layerdiff3d', 'marigold')})


def run_once():
    run_reference_video_worker(JOBS, Path(__file__), validate, separate, use_attempt_temp=True)



if __name__ == '__main__':
    run_resident_jobs(run_once, JOBS)
