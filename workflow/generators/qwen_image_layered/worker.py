from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT/'.local/minimax-h3-diffusers/deps')]
from generators.common.reference_video_worker import run_reference_video_worker
from workflow.generators.qwen_image_layered.assets import JOBS, DIRECTORY, validate


def check_finite(value, boundary, torch):
    if value is None:
        return
    if not isinstance(value, torch.Tensor):
        raise ValueError(f'수치 검사 대상 오류: {boundary}')
    if not bool(torch.isfinite(value).all().item()):
        raise ValueError(f'비유한 값 발생: {boundary} · dtype={value.dtype} · shape={tuple(value.shape)}')
    print(f'수치 검사 통과: {boundary} · dtype={value.dtype} · shape={tuple(value.shape)}', flush=True)


def install_finite_checks(pipeline, torch):
    encode_prompt = pipeline.encode_prompt
    def checked_prompt(*args, **kwargs):
        result = encode_prompt(*args, **kwargs)
        check_finite(result[0], '텍스트 인코딩 출력', torch)
        return result
    pipeline.encode_prompt = checked_prompt
    prepare_latents = pipeline.prepare_latents
    def checked_latents(*args, **kwargs):
        latents, image_latents = prepare_latents(*args, **kwargs)
        check_finite(image_latents, '입력 이미지 VAE 인코딩 출력', torch)
        check_finite(latents, '초기 잠재값', torch)
        return latents, image_latents
    pipeline.prepare_latents = checked_latents
    decode = pipeline.vae.decode
    def checked_decode(*args, **kwargs):
        check_finite(args[0] if args else kwargs.get('z'), 'VAE 디코딩 입력', torch)
        result = decode(*args, **kwargs)
        check_finite(result[0] if isinstance(result, (tuple, list)) else result.sample, 'VAE 디코딩 출력', torch)
        return result
    pipeline.vae.decode = checked_decode


def separate(job, attempt, request, recorder):
    from PIL import Image
    with Image.open(job/'reference-1.png') as source:
        original = source.convert('RGBA')
    image = original.copy()
    background_report = {'applied':False,'reason':'사용 안 함'}
    if request.get('clean_background', False):
        from workflow.generators.qwen_image_layered.background_cleanup import clean_connected_background
        image, background_report = clean_connected_background(image)
        image.save(attempt/'input-background-cleaned.png')
    image.thumbnail((640,640),Image.Resampling.LANCZOS)
    x, y = (640-image.width)//2, (640-image.height)//2
    background = tuple(background_report['color']) + (255,) if background_report.get('applied') else 'white'
    canvas = Image.new('RGBA',(640,640),background)
    canvas.alpha_composite(image,(x,y))
    recorder.update_generation_stage("load")
    if request.get('engine', 'diffusers') == 'lightx2v':
        from workflow.generators.qwen_image_layered.lightx2v import infer
        recorder.update_generation_stage("inference")
        layers = infer(canvas, attempt, request)
    else:
        import torch
        from diffusers import QwenImageLayeredPipeline
        pipeline = QwenImageLayeredPipeline.from_pretrained(DIRECTORY, torch_dtype=torch.bfloat16,
                                                           local_files_only=True,device_map='cuda')
        install_finite_checks(pipeline, torch)
        def record_step(pipe, step, timestep, tensors):
            check_finite(tensors['latents'], f'추론 {step + 1}스텝 잠재값', torch)
            recorder.record_generation_step(step + 1)
            return tensors

        recorder.update_generation_stage("inference")
        result = pipeline(image=canvas,prompt=request['prompt'],negative_prompt=' ',layers=request['layers'],
                          resolution=640,num_inference_steps=request['steps'],true_cfg_scale=4,cfg_normalize=True,
                          callback_on_step_end=record_step,generator=torch.Generator('cpu').manual_seed(request['seed']))
        layers = result.images[0]
    recorder.update_generation_stage("save")
    crop_box = (x, y, x + image.width, y + image.height)
    if not layers:
        raise ValueError('분리된 레이어가 없습니다.')
    outputs = []
    for index, layer in enumerate(layers):
        if layer.mode != 'RGBA' or layer.size != canvas.size:
            raise ValueError('출력 레이어 규격 오류')
        output = layer.crop(crop_box).resize(original.size, Image.Resampling.LANCZOS)
        outputs.append(output)
    if not any(output.getchannel('A').getbbox() for output in outputs):
        raise ValueError('모든 출력 레이어가 완전 투명합니다.')
    for index, output in enumerate(outputs):
        output.save(attempt/f'output-{index:03d}.png')
    if request.get('merge_edges',True) and len(layers) in (4,5):
        from workflow.generators.qwen_image_layered.ordered_composites import create_ordered_candidates
        try:
            create_ordered_candidates(attempt,{'layers':len(layers),'attempt':attempt.name})
        except (OSError,ValueError) as error:
            print(f'순차 병합 후보 생성 실패: {error}',flush=True)
    return {'attempt':attempt.name,'layers':len(layers),'merged_indices':[],'merge_edges':request.get('merge_edges', True),'background_cleanup':background_report}


if __name__ == '__main__':
    run_reference_video_worker(JOBS,Path(__file__),validate,separate,use_attempt_temp=True)
