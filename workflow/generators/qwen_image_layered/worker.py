from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT/'.local/minimax-h3-diffusers/deps')]
from generators.common.reference_video_worker import run_reference_video_worker
from workflow.generators.qwen_image_layered.assets import JOBS, DIRECTORY, validate


def separate(job, attempt, request, recorder):
    from PIL import Image
    with Image.open(job/'reference-1.png') as source:
        original_size = source.size
        image = source.convert('RGBA')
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
    def save_output(image_layer, index, *, clean_edges=False):
        final_layer_image = image_layer.crop((x,y,x+image.width,y+image.height)).resize(original_size,Image.Resampling.LANCZOS)
        if clean_edges:
            from workflow.generators.qwen_image_layered.edge_merge import clean_merged_edges
            final_layer_image = clean_merged_edges(final_layer_image)
        final_layer_image.save(attempt/f'output-{index:03d}.png')

    for index, layer in enumerate(layers):
        if layer.mode != 'RGBA' or layer.size != canvas.size:
            raise ValueError('출력 레이어 규격 오류')
        save_output(layer, index)
        if request.get('merge_edges', True):
            from workflow.generators.qwen_image_layered.edge_merge import merge_source_edges
            merged = merge_source_edges(canvas, layer)
            if merged is not None:
                save_output(merged, len(layers) + index, clean_edges=True)
                merged_indices.append(index)
    return {'attempt':attempt.name,'layers':len(layers),'merged_indices':merged_indices}


if __name__ == '__main__':
    run_reference_video_worker(JOBS,Path(__file__),validate,separate,use_attempt_temp=True)
