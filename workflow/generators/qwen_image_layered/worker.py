from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT/'.local/minimax-h3-diffusers/deps')]
from generators.common.reference_video_worker import run_reference_video_worker
from workflow.generators.qwen_image_layered.assets import JOBS, DIRECTORY, validate


def separate(job, attempt, request, recorder):
    from PIL import Image
    with Image.open(job/'reference-1.png') as source:
        original = source.convert('RGBA')
    image = original.copy()
    image.thumbnail((640,640),Image.Resampling.LANCZOS)
    x, y = (640-image.width)//2, (640-image.height)//2
    canvas = Image.new('RGBA',(640,640),'white')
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
        def record_step(pipe, step, timestep, tensors):
            recorder.record_generation_step(step + 1)
            return tensors

        recorder.update_generation_stage("inference")
        result = pipeline(image=canvas,prompt=request['prompt'],negative_prompt=' ',layers=request['layers'],
                          resolution=640,num_inference_steps=request['steps'],true_cfg_scale=4,cfg_normalize=True,
                          callback_on_step_end=record_step,generator=torch.Generator('cpu').manual_seed(request['seed']))
        layers = result.images[0]
    recorder.update_generation_stage("save")
    merged_indices = []
    alpha_reports = {}
    crop_box = (x, y, x + image.width, y + image.height)
    for index, layer in enumerate(layers):
        if layer.mode != 'RGBA' or layer.size != canvas.size:
            raise ValueError('출력 레이어 규격 오류')
        # 마스크 폭은 추론 캔버스가 아닌 최종 PNG 픽셀 기준이다.
        output = layer.crop(crop_box).resize(original.size, Image.Resampling.LANCZOS)
        output.save(attempt/f'output-{index:03d}.png')
        if request.get('merge_edges', True):
            from workflow.generators.qwen_image_layered.edge_merge import merge_source_edges
            report = {}
            merged = merge_source_edges(original, output, report)
            if merged is not None:
                merged.save(attempt/f'output-{len(layers) + index:03d}.png')
                merged_indices.append(index)
                alpha_reports[str(len(layers) + index)] = report
    return {'attempt':attempt.name,'layers':len(layers),'merged_indices':merged_indices,'alpha_reports':alpha_reports}


if __name__ == '__main__':
    run_reference_video_worker(JOBS,Path(__file__),validate,separate,use_attempt_temp=True)
