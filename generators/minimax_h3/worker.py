"""MiniMax H3 first-frame experiment on Diffusers, executed by the shared GPU queue."""
import gc,hashlib,json,os,sys,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'.local/minimax-h3-diffusers/deps'),str(ROOT/'.local/minimax-h3-diffusers/backend')]
os.environ['HF_HUB_OFFLINE']='1';os.environ['UNSLOTH_DIFFUSION_FP8_STORAGE']='1';os.environ['PYTORCH_ALLOC_CONF']='expandable_segments:False'
from generators.minimax_h3.runtime_contract import (
    CPU_DEVICE,
    GPU_DEVICE,
    LOADER_REVISION,
)
from workflow.common.gpu_job_contract import WORKER_RUNNING_STATE, WORKER_STATUS_FILENAME
from generators.minimax_h3.video_contract import (
    ART_REFERENCE_MODE,
    BOTH_FRAMES,
    inference_steps,
    FIRST_FRAME,
    LAST_FRAME,
    NO_MOTION_LORA,
)
from workflow.common.minimax_recovery_contract import (
    AUDIO_FALLBACK,
    INITIAL_ROLE,
    NUMERIC_MODE,
    RETRY_PLAN_ENV,
    RETRY_ROLE,
    RETRY_EXIT_CODE,
    ROLE_ENV,
)
from generators.common.reference_video_worker import run_reference_video_worker,save_video_outputs
from workflow.common.generation_records import write_record_atomically
from workflow.common.model_storage_layout import resolve_minimax_snapshot
BASE=resolve_minimax_snapshot(ROOT / '.model')
from generators.minimax_h3.video_output import detach_audio_decoder, save_with_optional_audio
from generators.minimax_h3.loading_memory import record_loading_memory
from generators.minimax_h3.assets import ASSETS, FILES, current_files
from generators.minimax_h3.contracts import JOB_STORAGE, MOTION_LORAS, selected_motion_lora
from generators.minimax_h3.numeric_diagnostics import check_transformer_output, check_boundary_tensor

from generators.minimax_h3.numeric_guard import NonfiniteLayer, trace_transformer

def mux_preview_audio(attempt_root, frame_count, frame_rate):
    import imageio_ffmpeg
    import subprocess

    video_path = attempt_root / 'preview.mp4'
    merged_path = attempt_root / 'preview-audio.mp4'
    subprocess.run([
        imageio_ffmpeg.get_ffmpeg_exe(), '-y', '-i', str(video_path),
        '-i', str(attempt_root / 'audio.wav'), '-c:v', 'copy', '-af', 'apad',
        '-c:a', 'aac', '-t', str(frame_count / frame_rate), str(merged_path),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    os.replace(merged_path, video_path)


def validate(request):
 if request.get('mode') == ART_REFERENCE_MODE:
  from workflow.generators.minimax_h3_ref2va import worker as reference_worker
  return reference_worker.validate(request)
 for path,size,digest in current_files(FILES):
  if path.is_symlink() or not path.is_file() or path.stat().st_size!=size:raise ValueError(f'파일 준비 오류: {path}')
  with path.open('rb') as f:
   if hashlib.file_digest(f,'sha256').hexdigest()!=digest:raise ValueError(f'파일 해시 불일치: {path}')
 motion,weight=selected_motion_lora(request)
 if motion!=NO_MOTION_LORA:
  filename,size,digest=MOTION_LORAS[motion];path=ROOT/'.model/minimax-h3-motion-loras'/filename
  if path.is_symlink() or not path.is_file() or path.stat().st_size!=size:raise ValueError('동작 LoRA 파일 준비 오류')
  with path.open('rb') as f:
   if hashlib.file_digest(f,'sha256').hexdigest()!=digest:raise ValueError('동작 LoRA 해시 불일치')

def execute(job,attempt,request,metrics):
 if request.get('mode') == ART_REFERENCE_MODE:
  from workflow.generators.minimax_h3_ref2va import worker as reference_worker
  from workflow.domains.minimax_h3.input_restore import restore_video_request
  restore_video_request(job, request)
  return reference_worker.execute(job, attempt, request, metrics, image_only_generation=True)
 files=current_files(FILES)
 import logging,torch,numpy as np
 retry=json.loads(os.environ[RETRY_PLAN_ENV]) if os.environ.get(ROLE_ENV)==RETRY_ROLE else {}
 write_record_atomically(attempt/NUMERIC_MODE,dict(pid=os.getpid(),retry=retry,seed=request['seed'],allocator=os.environ['PYTORCH_ALLOC_CONF'],checks='blocks, attention, feed-forward and projections'))
 if retry:
  write_record_atomically(job/WORKER_STATUS_FILENAME,dict(status=WORKER_RUNNING_STATE,attempt=attempt.name))
 from PIL import Image
 import diffusers,utils.hf_xet_fallback as helper
 from safetensors import safe_open
 from core.inference.video_minimax_h3_te import load_h3_quantized_text_encoder
 from core.inference.diffusion_comfy_quant import load_comfy_quant_transformer,scan_comfy_quant
 from transformers import AutoTokenizer,AutoProcessor
 assert torch.version.hip and torch.cuda.is_available()
 helper.hf_hub_download_with_xet_fallback=lambda *args,**kwargs:str(files[1][0])
 metrics.update_generation_stage('load')
 with record_loading_memory(attempt):
  pipe=diffusers.ModularPipeline.from_pretrained(str(BASE),workflow='fl2va',local_files_only=True)
  tokenizer=AutoTokenizer.from_pretrained(str(BASE/'tokenizer'),local_files_only=True)
  processor=AutoProcessor.from_pretrained(str(BASE/'processor'),local_files_only=True)
  scheduler=diffusers.MiniMaxH3Scheduler.from_pretrained(str(BASE/'scheduler'),local_files_only=True)
  audio_scheduler=diffusers.MiniMaxH3Scheduler.from_pretrained(str(BASE/'audio_scheduler'),local_files_only=True)
  pipe.update_components(tokenizer=tokenizer,processor=processor,scheduler=scheduler,audio_scheduler=audio_scheduler)
  encoder=load_h3_quantized_text_encoder(str(BASE),'int8',dtype=torch.bfloat16,local_base=str(BASE),local_files_only=True,logger=logging.getLogger('h3'))
  if encoder is None:raise RuntimeError('Diffusers 인코더 변환 실패')
  encoder._apply(lambda t:t.clone().to(GPU_DEVICE) if t.device.type==CPU_DEVICE else t.to(GPU_DEVICE))
  if any(t.device.type!=GPU_DEVICE for t in list(encoder.parameters())+list(encoder.buffers())):raise RuntimeError('인코더 GPU 적재 실패')
  pipe.update_components(text_encoder=encoder)
  vae=diffusers.AutoencoderKLMiniMaxH3.from_pretrained(str(ASSETS/'vae'),torch_dtype=torch.float16,local_files_only=True).to(GPU_DEVICE)
  audio_vae=diffusers.AutoencoderKLMiniMaxH3Audio.from_pretrained(str(ASSETS/'audio_vae'),torch_dtype=torch.float32,local_files_only=True).to(GPU_DEVICE)
  pipe.update_components(vae=vae,audio_vae=audio_vae)
  path=str(files[0][0]);scan=scan_comfy_quant(path)
  model=load_comfy_quant_transformer(diffusers.MiniMaxH3Transformer3DModel,path,scan,{'config':str(BASE),'subfolder':'transformer','torch_dtype':torch.bfloat16,'local_files_only':True},int8_backend=None,fp8_backend=None,fp8_storage=True,family='minimax-h3')
  if getattr(model,'_unsloth_comfy_quant',{}).get('fp8_stored')!=300:raise RuntimeError('FP8 계층 수 불일치')
  model=model.to(GPU_DEVICE)
  # Diffusers-native LightX2V LoRA, each factor is applied at alpha/rank.
  class LoRALinear(torch.nn.Module):
   def __init__(self,base,a,b,scale):
    super().__init__();self.base=base;self.in_features=base.in_features;self.out_features=base.out_features;self.register_buffer('lora_a',a);self.register_buffer('lora_b',b);self.scale=scale
   def forward(self,x,*args,**kwargs):
    return self.base(x,*args,**kwargs)+torch.nn.functional.linear(torch.nn.functional.linear(x,self.lora_a),self.lora_b)*self.scale
  names=[];alpha=None
  if request.get('turbo', True):
   with safe_open(str(files[6][0]),framework='pt',device=CPU_DEVICE) as f:
    keys=list(f.keys()); suffix='.lora_A.default.weight'; names=sorted(k[:-len(suffix)] for k in keys if k.endswith(suffix))
    if len(names)*2!=len(keys) or not names:raise ValueError('LoRA 키 구성 오류')
    alpha=float(f.metadata()['alpha'])
    for name in names:
     parent_name,_,leaf=name.rpartition('.');parent=model.get_submodule(parent_name);old=getattr(parent,leaf)
     a=f.get_tensor(name+suffix);b=f.get_tensor(name+'.lora_B.default.weight')
     if len(a.shape)!=2 or len(b.shape)!=2 or b.shape[1]!=a.shape[0] or getattr(old,'in_features',None)!=a.shape[1] or getattr(old,'out_features',None)!=b.shape[0]:raise ValueError(f'LoRA 차원 불일치: {name}')
     setattr(parent,leaf,LoRALinear(old,a.clone().to(GPU_DEVICE),b.clone().to(GPU_DEVICE),alpha/a.shape[0]))
  weapon_count=0;motion,weight=selected_motion_lora(request)
  if motion!=NO_MOTION_LORA:
   from core.inference.video_minimax_h3_comfy import h3_comfy_key_map
   path=ROOT/'.model/minimax-h3-motion-loras'/MOTION_LORAS[motion][0]
   with safe_open(str(path),framework='pt',device=CPU_DEVICE) as f:
    keys=list(f.keys());suffix='.lora_A.weight';names_motion=sorted(k[:-len(suffix)] for k in keys if k.endswith(suffix))
    if not names_motion or len(names_motion)*2!=len(keys):raise ValueError('Weapon Combat LoRA 키 구성 오류')
    for name in names_motion:
     a=f.get_tensor(name+suffix);b=f.get_tensor(name+'.lora_B.weight')
     if not name.startswith('diffusion_model.') or len(a.shape)!=2 or len(b.shape)!=2 or b.shape[1]!=a.shape[0]:raise ValueError('Weapon Combat LoRA 차원 오류')
     for mapped,rows in h3_comfy_key_map(name.removeprefix('diffusion_model.')+'.weight',b.shape):
      parent_name,_,leaf=mapped.removesuffix('.weight').rpartition('.');parent=model.get_submodule(parent_name);old=getattr(parent,leaf)
      part=torch.cat([b[start:start+length] for start,length in rows]) if rows else b
      if old.in_features!=a.shape[1] or old.out_features!=part.shape[0]:raise ValueError(f'Weapon Combat LoRA 차원 불일치: {mapped}')
      setattr(parent,leaf,LoRALinear(old,a.clone().to(GPU_DEVICE),part.clone().to(GPU_DEVICE),float(weight)))
      weapon_count+=1
   if weapon_count!=312:raise ValueError(f'Weapon Combat LoRA 대상 수 불일치: {weapon_count}')
  pipe.update_components(transformer=model)
  write_record_atomically(attempt/'runtime-environment.json',{'backend':'Hugging Face Diffusers','diffusers':diffusers.__version__,'torch':str(torch.__version__),'hip':torch.version.hip,'gpu':torch.cuda.get_device_name(0),'transformer':'FP8 storage / BF16 GPU compute','text_encoder':'INT8 ConvRot','turbo_enabled':request.get('turbo',True),'turbo_lora_applied':len(names),'turbo_alpha':alpha,'turbo_rank':128,'motion_lora':motion,'motion_lora_weight':weight,'motion_lora_targets':weapon_count,'motion_lora_scale_assumption':'alpha equals rank','unsloth_revision':LOADER_REVISION,'offloading':False,'experimental_resolution':(request['width'],request['height']) not in ((512,768),(768,768),(1024,1024),(1024,768),(1280,1024),(1280,1280))})
  mode=request.get('mode',FIRST_FRAME)
  def load_reference(index):
   with Image.open(job/f'reference-{index}.png') as im:
    im=im.convert('RGB');im.thumbnail((request['width'],request['height']),Image.Resampling.LANCZOS);out=Image.new('RGB',(request['width'],request['height']),'white');out.paste(im,((out.width-im.width)//2,(out.height-im.height)//2));return out
  image=load_reference(1) if mode in (FIRST_FRAME,BOTH_FRAMES) else None
  last_image=load_reference(2 if mode==BOTH_FRAMES else 1) if mode in (LAST_FRAME,BOTH_FRAMES) else None
  if request['frames'] in (22,39,56,73,90,107):
   # Explicit opt-in experiment: the checkpoint's documented minimum is longer.
   from diffusers.modular_pipelines.minimax_h3.modular_pipeline import MiniMaxH3ModularPipeline
   MiniMaxH3ModularPipeline.min_duration=property(lambda self: 22 / 24)
   print(f"{request['frames']}프레임 실험: Diffusers 최소 길이 검사를 이 작업에서 완화합니다.",flush=True)
 metrics.update_generation_stage('inference')
 step=[0]
 from diffusers.modular_pipelines.minimax_h3 import encoders as h3_encoders
 original_encode=h3_encoders.encode_vae_condition
 encoded_count=[0]
 labels=([FIRST_FRAME, LAST_FRAME] if mode==BOTH_FRAMES else [mode])
 def checked_encode(*args,**kwargs):
  index=encoded_count[0]
  latent=original_encode(*args,**kwargs)
  label=labels[index] if index<len(labels) else f'additional-{index+1}'
  check_boundary_tensor(torch,attempt,f'keyframe.{label}.vae_encoded',latent)
  encoded_count[0]+=1
  return latent
 h3_encoders.encode_vae_condition=checked_encode
 def check_input(_module,args,kwargs):
  check_boundary_tensor(torch,attempt,f'transformer.forward.input.video.evaluation-{step[0]+1}',kwargs.get('hidden_states'))
 def check_output(_module,args,kwargs,output):
  check_transformer_output(torch,attempt,step[0]+1,args,kwargs,output)
  step[0]+=1;metrics.record_generation_step(step[0])
 pre_hook=model.register_forward_pre_hook(check_input,with_kwargs=True)
 hook=model.register_forward_hook(check_output,with_kwargs=True)
 try:
  with torch.no_grad(), trace_transformer(torch,model,attempt,lambda:step[0]+1,retry):
   decode_audio=detach_audio_decoder(pipe)
   state=pipe(prompt=request['prompt'],image=image,last_image=last_image,width=request['width'],height=request['height'],num_frames=request['frames'],num_inference_steps=inference_steps(request),generator=torch.Generator(device=CPU_DEVICE).manual_seed(request['seed']),output_type='np',output=None)
 finally:
  hook.remove();pre_hook.remove();h3_encoders.encode_vae_condition=original_encode
 videos=state.get('videos');frames=np.asarray(videos[0])
 if not np.isfinite(frames).all():raise ValueError('영상에 비유한 값이 있습니다.')
 frames=(np.clip(frames,0,1)*255).round().astype(np.uint8)
 if len(frames)!=request['frames'] or step[0] != inference_steps(request) - 1:raise ValueError(f'프레임 또는 스텝 수 불일치: {len(frames)}, {step[0]}')
 metrics.update_generation_stage('saving')
 def add_audio():
  _,decoded=decode_audio(pipe,state)
  result=decoded.get(['audio','sampling_rate'])
  import soundfile as sf
  audio=result['audio'];audio=audio.detach().cpu().numpy() if torch.is_tensor(audio) else np.asarray(audio)
  if not np.isfinite(audio).all():raise ValueError('오디오 비유한 값')
  audio=np.squeeze(audio)
  if audio.ndim==2 and audio.shape[0]<=2:audio=audio.T
  sf.write(str(attempt/'audio.wav'),audio,int(result['sampling_rate']))
  mux_preview_audio(attempt,len(frames),24)
 hashes,audio_status=save_with_optional_audio(attempt,frames,request,save_video_outputs,add_audio)
 return {'audio_status':audio_status,'attempt':attempt.name,'frames':len(frames),'fps':24,'video':'preview.mp4','output_sha256':hashes,'video_sha256':hashlib.sha256((attempt/'preview.mp4').read_bytes()).hexdigest(),'turbo':request.get('turbo',True),'steps':request['steps'],'model_id':'MiniMax H3 Diffusers FP8' + (' + Turbo' if request.get('turbo',True) else ''),'quality_status':'사용자 검수 대기 · 오디오 처리 실패로 무음 저장' if audio_status==AUDIO_FALLBACK else '사용자 검수 대기'}
def main():
 import argparse
 from generators.minimax_h3.recovery import supervise
 role=os.environ.get(ROLE_ENV)
 if role is None:
  parser=argparse.ArgumentParser()
  parser.add_argument('--job-dir',type=Path,required=True)
  job=parser.parse_args().job_dir.resolve()
  if job.parent!=JOB_STORAGE.resolve():
   raise ValueError('작업 경로가 관리 루트 밖입니다.')
  return supervise(job,Path(__file__))
 try:
  run_reference_video_worker(JOB_STORAGE,Path(__file__),validate,execute,assets_validator_takes_request=True,
                             use_attempt_temp=True,retryable_errors=(NonfiniteLayer,) if role==INITIAL_ROLE else ())
 except NonfiniteLayer:
  return RETRY_EXIT_CODE if role == INITIAL_ROLE else 1
 return 0


if __name__=='__main__':
 sys.exit(main())
