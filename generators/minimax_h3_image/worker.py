"""Run a MiniMax H3 Image job inside the common GPU queue."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / '.local/minimax-h3-diffusers/deps'), str(ROOT / '.local/minimax-h3-diffusers/backend')]
os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['PYTORCH_ALLOC_CONF'] = 'expandable_segments:False'
os.environ.pop('PYTORCH_CUDA_ALLOC_CONF', None)

from generators.minimax_h3_image.sampling import EULER_SAMPLER, SAMPLERS, saved_sampler, RESULT_IMAGE_FILENAME, LCM_SAMPLER
from workflow.common.gpu_job_contract import (
    MINIMAX_IMAGE_SERVICE, WORKER_INFERENCE_STAGE, WORKER_REQUEST_FILENAME,
    WORKER_COMPLETED_STATE,
    WORKER_FAILED_STATE,
    WORKER_STATUS_FILENAME,
)
from generators.minimax_h3.runtime_contract import (
    CPU_DEVICE,
    GPU_DEVICE,
    INT8_ENCODER_SHA256,
)
from generators.minimax_h3_image.contracts import BASE, ENCODER_BASE, STORAGE, TRANSFORMER, inspect_runtime, current_encoder_path, current_files
from workflow.common.generation_records import write_record_atomically
from generators.minimax_h3_image.residency import ImageModelCache
from workflow.common.gpu_residency import run_resident_jobs
from generators.minimax_h3_image.preparation import ImagePreparationStage, ImagePreparationTimer
from workflow.common.worker_generation_progress import WorkerGenerationProgress


IMAGE_MODEL_PRECISION = 'int8'
IMAGE_MODEL_SOURCE_KIND = 'path'
IMAGE_RESULT_METADATA = 'result.json'
IMAGE_ORIGINAL_FILENAME = 'raw-result.png'
IMAGE_RUNTIME_DIRECTORY = 'runtime-tmp'
IMAGE_TOKENIZER_DIRECTORY = 'tokenizer'
IMAGE_PROCESSOR_DIRECTORY = 'processor'
IMAGE_JOB_ARGUMENT = '--job-dir'
IMAGE_TRANSFORMER_SHA256 = 'b4d94247ec1292f3fb9aafc738c8eb5961b63685f19f5e5275630b53721e8da5'
IMAGE_VAE_SHA256 = 'a7c8bb1e181865e7cf87c29d3d6bc728d944ce4862b92d0e1cbdcc36b3b180b2'
IMAGE_VAE_FILENAME = 'diffusion_pytorch_model.safetensors'


def verify_image_checksums(checksums, encoder):
    '''설치 위치가 달라져도 실제 선택된 인코더와 두 이미지 가중치를 모두 확인한다.'''
    expected = (
        (TRANSFORMER.name, IMAGE_TRANSFORMER_SHA256, 'INT8 이미지 모델 SHA-256 불일치'),
        (encoder.name, INT8_ENCODER_SHA256, 'INT8 텍스트 인코더 SHA-256 불일치'),
        (IMAGE_VAE_FILENAME, IMAGE_VAE_SHA256, '이미지 VAE SHA-256 불일치'),
    )
    for filename, digest, message in expected:
        if checksums[filename] != digest:
            raise ValueError(message)


def load_verified_image_models(image_preparation_timer):
    image_preparation_timer.begin_preparation_stage(ImagePreparationStage.CHECKSUM)
    checksums = {}
    selected_encoder_path = current_encoder_path()
    for path, size in current_files():
        if path.is_symlink() or path.stat().st_size != size:
            raise ValueError('모델 파일이 변경됐습니다: ' + path.name)
        with path.open('rb') as stream:
            checksums[path.name] = hashlib.file_digest(stream, 'sha256').hexdigest()
    verify_image_checksums(checksums, selected_encoder_path)
    image_preparation_timer.begin_preparation_stage(ImagePreparationStage.RUNTIME)
    import torch
    if not torch.version.hip or not torch.cuda.is_available():
        raise RuntimeError('ROCm GPU를 사용할 수 없습니다.')
    import utils.hf_xet_fallback as helper
    from core.inference.video_minimax_h3_te import load_h3_quantized_text_encoder
    from core.inference.diffusion_prequant import PrequantSource, load_prequantized_transformer
    from core.inference.diffusion_minimax_h3_image import (native_config_transformer_class,
        h3_image_prepare_prequant_model, load_h3_image_vae, install_h3_image_forward,
        install_pdd_head_bank)
    helper.hf_hub_download_with_xet_fallback = lambda *args, **kwargs: str(selected_encoder_path)
    os.environ['UNSLOTH_ALLOW_LOCAL_PREQUANT_PATH'] = str(TRANSFORMER.parent)
    image_preparation_timer.begin_preparation_stage(ImagePreparationStage.ENCODER)
    encoder = load_h3_quantized_text_encoder(str(ENCODER_BASE), IMAGE_MODEL_PRECISION, dtype=torch.bfloat16,
                                             local_base=str(ENCODER_BASE), local_files_only=True)
    if encoder is None:
        raise RuntimeError('INT8 텍스트 인코더 적재 실패')
    encoder._apply(lambda value: value.clone().to(GPU_DEVICE) if value.device.type == CPU_DEVICE else value.to(GPU_DEVICE))
    if any(value.device.type != GPU_DEVICE for value in list(encoder.parameters()) + list(encoder.buffers())):
        raise RuntimeError('텍스트 인코더 GPU 적재 확인 실패')
    image_preparation_timer.begin_preparation_stage(ImagePreparationStage.TRANSFORMER)
    transformer = load_prequantized_transformer(native_config_transformer_class(), str(BASE),
        PrequantSource(kind=IMAGE_MODEL_SOURCE_KIND, location=str(TRANSFORMER)), device=GPU_DEVICE, dtype=torch.bfloat16,
        scheme=IMAGE_MODEL_PRECISION, prepare_model=h3_image_prepare_prequant_model(), local_files_only=True,
        placement_device=GPU_DEVICE, family=MINIMAX_IMAGE_SERVICE)
    if transformer is None:
        raise RuntimeError('INT8 이미지 모델 적재 실패; 다른 정밀도로 전환하지 않습니다.')
    if any(value.device.type != GPU_DEVICE for value in list(transformer.parameters()) + list(transformer.buffers())):
        raise RuntimeError('이미지 모델 GPU 적재 확인 실패')
    install_h3_image_forward(transformer)
    install_pdd_head_bank(transformer)
    image_preparation_timer.begin_preparation_stage(ImagePreparationStage.VAE)
    vae = load_h3_image_vae(BASE).to(GPU_DEVICE)
    return encoder, transformer, vae, checksums


def execute(job, image_model_cache=None):
    image_preparation_timer = ImagePreparationTimer()
    image_preparation_timer.begin_preparation_stage(ImagePreparationStage.INPUT)
    job = Path(job)
    if job.is_symlink() or job.resolve().parent != STORAGE.resolve():
        raise ValueError('이미지 작업 경로 오류')
    # Keep compiler temporary files with this job instead of the quota-limited /tmp.
    temp_root = job / IMAGE_RUNTIME_DIRECTORY
    if temp_root.is_symlink():
        raise ValueError('임시 작업 경로 오류')
    temp_root.mkdir(mode=0o700, exist_ok=True)
    os.environ['TMPDIR'] = str(temp_root.resolve())
    import tempfile
    tempfile.tempdir = None
    print('임시 작업 경로:', temp_root.resolve(), flush=True)
    request = json.loads((job / WORKER_REQUEST_FILENAME).read_text())
    sampler = saved_sampler(request)
    if sampler not in SAMPLERS:
        raise ValueError('저장된 샘플러 설정 오류')
    from generators.minimax_h3_image.contracts import verify_saved_request
    from workflow.domains.image.three_reference_generation import validate_three_reference_request, verify_reference_snapshots
    if 'common_style' in request:
        verify_saved_request(request)
    elif any(key in request for key in ('user_prompt', 'prompt_sha256')):
        raise ValueError('공용 화풍 입력 기록이 불완전합니다.')
    else:
        # Existing queued jobs predate common-style metadata; preserve their input.
        request['user_prompt'] = request['prompt']
        request['prompt_sha256'] = hashlib.sha256(request['prompt'].encode('utf-8')).hexdigest()
    validate_three_reference_request({key: request[key] for key in ('action', 'width', 'height', 'steps', 'seed', 'tag')}
        | {'prompt': request['user_prompt'], 'images': []}, allowed_inference_steps=(6,), maximum_reference_count=0,
        minimum_output_size=480, maximum_output_size=2048)
    if request['width'] % 32 or request['height'] % 32:
        raise ValueError('출력 크기는 32의 배수여야 합니다.')
    verify_reference_snapshots(job, request)
    if len(request['references']) > 2:
        raise ValueError('참조 이미지는 2장까지 사용할 수 있습니다.')
    from PIL import Image
    references = []
    for name in request['references']:
        with Image.open(job / name) as source:
            references.append(source.convert('RGB'))
    status = inspect_runtime()
    if not status['generation_ready']:
        raise ValueError(status['message'])
    if image_model_cache is None:
        image_model_cache = ImageModelCache()
    loaded_image_models, reused_image_models = image_model_cache.acquire_image_models(
        lambda: load_verified_image_models(image_preparation_timer))
    encoder, transformer, vae, checksums = loaded_image_models
    print(f'H3 모델 재사용={reused_image_models} pid={os.getpid()}', flush=True)
    image_preparation_timer.begin_preparation_stage(ImagePreparationStage.PIPELINE)
    import torch
    from core.inference.diffusion_minimax_h3_image import MiniMaxH3ImagePipeline, MiniMaxH3ImageScheduler, H3_IMAGE_SIGMAS
    from transformers import AutoProcessor, AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(str(BASE / IMAGE_TOKENIZER_DIRECTORY), local_files_only=True)
    scheduler = MiniMaxH3ImageScheduler(sample_sigmas=list(H3_IMAGE_SIGMAS))
    if sampler == LCM_SAMPLER:
        from generators.minimax_h3_image.lcm_experiment import make_lcm_scheduler
        scheduler = make_lcm_scheduler(scheduler, request['seed'])
    pipe = MiniMaxH3ImagePipeline(transformer=transformer, vae=vae, text_encoder=encoder,
        tokenizer=tokenizer, processor=AutoProcessor.from_pretrained(str(BASE / IMAGE_PROCESSOR_DIRECTORY), local_files_only=True) if references else None, scheduler=scheduler)
    pipe._unsloth_h3_device = GPU_DEVICE
    def check(module, args, output):
        def visit(value):
            if torch.is_tensor(value) and not torch.isfinite(value).all().item():
                raise ValueError('모델 출력에 NaN 또는 무한대가 있습니다.')
            if isinstance(value, (tuple, list)):
                for item in value: visit(item)
        visit(output)
    image_preparation_timer.finish_preparation_stage()
    progress = WorkerGenerationProgress(job)
    progress.record_worker_progress({'stage': WORKER_INFERENCE_STAGE, 'step': 0, 'total': 6})
    def on_step(_pipe, index, _timestep, payload):
        for value in payload.values():
            if torch.is_tensor(value) and not torch.isfinite(value).all().item():
                raise ValueError('잠재값에 NaN 또는 무한대가 있습니다.')
        progress.record_worker_progress({'stage': WORKER_INFERENCE_STAGE, 'step': index + 1, 'total': 6})
        print(f'stage=inference step={index + 1}/6', flush=True)
        return payload
    hook = transformer.register_forward_hook(check)
    try:
        with torch.inference_mode():
            image = pipe(prompt=request['prompt'], image=references or None, width=request['width'], height=request['height'],
                         num_inference_steps=6, generator=torch.Generator(CPU_DEVICE).manual_seed(request['seed']),
                         callback_on_step_end=on_step).images[0]
    finally:
        hook.remove()
    output_size = request.get('output_size')
    if output_size is not None:
        from generators.minimax_h3_image.contracts import validate_output_size
        validate_output_size(output_size, request['width'], request['height'])
        import cv2
        import numpy as np
        image.save(job / IMAGE_ORIGINAL_FILENAME)
        pixels = cv2.resize(np.asarray(image.convert('RGB')), (output_size['width'], output_size['height']), interpolation=cv2.INTER_AREA)
        Image.fromarray(pixels).save(job / RESULT_IMAGE_FILENAME)
    else:
        image.save(job / RESULT_IMAGE_FILENAME)
    write_record_atomically(job / IMAGE_RESULT_METADATA, {'seed': request['seed'], 'width': request['width'],
        'height': request['height'], 'steps': 6, 'sampler': sampler, 'sampler_details': ({'version': 'flow-lcm-v1', 'noise_start': 1.1, 'noise_end': 0.9, 'noise_rng': 'torch-cpu', 'noise_seed': request['seed']} if sampler == LCM_SAMPLER else {'version': EULER_SAMPLER}),
        'model_reused': reused_image_models, 'preparation_seconds': image_preparation_timer.completed_stage_seconds,
        'weights': checksums, 'prompt_sha256': request['prompt_sha256'],
        'image_sha256': hashlib.sha256((job / RESULT_IMAGE_FILENAME).read_bytes()).hexdigest(),
        'torch': str(torch.__version__), 'hip': torch.version.hip, 'gpu': torch.cuda.get_device_name(0),
        'allocator': os.environ['PYTORCH_ALLOC_CONF'], 'sdpa': '기본 경로; 정확도 미검증',
        'quality_status': '사용자 검수 대기', **({'output_size': output_size, 'resize_method': 'opencv_inter_area', 'original_image_sha256': hashlib.sha256((job / IMAGE_ORIGINAL_FILENAME).read_bytes()).hexdigest()} if output_size is not None else {})})


def run_image_job(image_model_cache):
    parser = argparse.ArgumentParser()
    parser.add_argument(IMAGE_JOB_ARGUMENT, required=True)
    job = Path(parser.parse_args().job_dir)
    try:
        execute(job, image_model_cache)
        write_record_atomically(job / WORKER_STATUS_FILENAME, {'status': WORKER_COMPLETED_STATE, 'image': f'/{MINIMAX_IMAGE_SERVICE}/jobs/{job.name}/{RESULT_IMAGE_FILENAME}'})
    except BaseException as error:
        traceback.print_exc()
        write_record_atomically(job / WORKER_STATUS_FILENAME, {'status': WORKER_FAILED_STATE, 'error': str(error)})
        raise


if __name__ == '__main__':
    resident_image_cache = ImageModelCache()
    run_resident_jobs(lambda: run_image_job(resident_image_cache), STORAGE)
