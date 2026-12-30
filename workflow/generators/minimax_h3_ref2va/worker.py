"""Prepared Ref2VA experiment: video reference with Diffusers and the shared GPU queue."""
import gc,hashlib,json,os,sys,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT),str(ROOT/'.local/minimax-h3-diffusers/deps'),str(ROOT/'.local/minimax-h3-diffusers/backend')]
os.environ['HF_HUB_OFFLINE']='1';os.environ['UNSLOTH_DIFFUSION_FP8_STORAGE']='1';os.environ['PYTORCH_ALLOC_CONF']='expandable_segments:False'
from workflow.generators.minimax_h3_ref2va.attention_backend import BACKEND_FIELD, CK_INT8, CK_VERSION, backend_name
from workflow.generators.minimax_h3_ref2va.vanish import VANISH_FIELD, VANISH_PATH, VANISH_SHA256, validate_vanish_file
from workflow.generators.minimax_h3_ref2va import masked
from workflow.common.video_masks import read_snapshot, merge_frames
from generators.minimax_h3.runtime_contract import (
    CPU_DEVICE,
    GPU_DEVICE,
    LOADER_REVISION,
)
from generators.minimax_h3.video_contract import (
    ART_REFERENCE_MODE,
    inference_steps,
    EDIT_VIDEO_FILENAME,
    REFERENCE_TEXT_STAGE,
)
from generators.common.reference_video_worker import run_reference_video_worker,save_video_outputs
from workflow.generators.minimax_h3_ref2va.contracts import JOB_STORAGE, validate_source_fps
from workflow.common.generation_records import write_record_atomically
from workflow.generators.minimax_h3_ref2va.assets import PIPELINE as BASE, prepare_pipeline_config
from generators.minimax_h3.assets import ASSETS, FILES, current_files
REF=ROOT/'.model/minimax-h3-ref2va'
REF_FILES=[(REF/'diffusion_models/minimax_h3_ref2va_pruned_fp8_scaled.safetensors',20958205608,'f86f2f79ebd2d76eb8eeb46091e83982e6ff51d255747e7b16e92834b392b8e9'),(REF/'minimax_h3_ref2v_turbo_8step_v1.0_768p_bf16.safetensors',1383677808,'9bac880b1a5d7ac052171cf6cce769f0cceaaa42ffa51de4b8e41143a2bdd2d2')]
MOTION_REPAIR=ROOT/'.model/minimax-h3-motion-loras/Motion_Repair_V2.safetensors'
MOTION_REPAIR_SHA256='edfa0e2858caeba7be9108883f61da8525d3c58af998c94ac7a449d9603d7574'


def use_video_only_decode(pipe):
 # pipe.blocks는 복사본이다. 이 작업의 실행 그래프에서만 오디오 복원을 제외한다.
 blocks=pipe._blocks.sub_blocks
 # workflow='ref2va' 선택 시 Diffusers가 순차 블록을 점 경로로 펼친다.
 if 'decode' in blocks:
  decoders=blocks['decode'].sub_blocks
  video,audio='video','audio'
 else:
  decoders=blocks
  video,audio='decode.video','decode.audio'
 if video not in decoders or audio not in decoders:
  raise RuntimeError(f'예상하지 못한 Ref2VA 디코더 구성 {list(decoders)}')
 del decoders[audio]


def validate(request):
 backend_name(request)
 if 'mask_method' in request:
  masked.check_asset(request['mask_method'])
 if VANISH_FIELD in request:
  validate_vanish_file(verify_hash=True)
 for path,size,digest in [*current_files(FILES)[1:6],REF_FILES[0],*([REF_FILES[1]] if request.get('turbo',True) else [])]:
  if path.is_symlink() or not path.is_file() or path.stat().st_size!=size:raise ValueError(f'파일 준비 오류: {path}')
  with path.open('rb') as f:
   if hashlib.file_digest(f,'sha256').hexdigest()!=digest:raise ValueError(f'파일 해시 불일치: {path}')
 if request.get('motion_repair_weight',0):
  if MOTION_REPAIR.is_symlink() or not MOTION_REPAIR.is_file() or MOTION_REPAIR.stat().st_size!=155110272:raise ValueError('Motion Repair V2 파일 준비 오류')
  with MOTION_REPAIR.open('rb') as f:
   if hashlib.file_digest(f,'sha256').hexdigest()!=MOTION_REPAIR_SHA256:raise ValueError('Motion Repair V2 해시 불일치')

def load_edit_video_reference(job, request, edit, video_reference_class):
 import numpy as np
 from workflow.common.video_attachment_verification import verify_saved_video_attachments
 verify_saved_video_attachments(job,request,('edit_video',))
 source=job/EDIT_VIDEO_FILENAME
 if not source.is_file() or request.get('edit_video_file')!=EDIT_VIDEO_FILENAME or hashlib.sha256(source.read_bytes()).hexdigest()!=request['edit_video_sha256']:raise ValueError('영상 참조 해시 불일치')
 if edit:
  from workflow.common.video_composite import decoded_frames
  original=np.stack(list(decoded_frames(source,request['frames'])))
  video_reference=video_reference_class(frames=original,fps=24)
 else:
  video_reference=video_reference_class.from_file(str(source))
 validate_source_fps(video_reference.fps)
 if not 22<=len(video_reference.frames)<=345:raise ValueError('영상 참조 프레임 또는 FPS 불일치')
 video_reference.audio=None;video_reference.sample_rate=None
 return video_reference


def prepare_pipeline_references(job, request, image_reference_class, video_reference, edit, video_reference_class):
 references = [image_reference_class.from_file(str(job / name)) for name in request['references']]
 if edit:
  return masked.prepare_inputs(video_reference, references, edit, image_reference_class, video_reference_class)
 if video_reference is not None:
  references.append(video_reference)
 return references, {}


def execute(job,attempt,request,metrics,*,image_only_generation=False):
 # 편집기는 MP4가 누락되어도 원화 참조 생성으로 전환하지 않는다.
 if image_only_generation and request.get('mode') != ART_REFERENCE_MODE:
  raise ValueError('원화 참조 생성 모드를 확인하세요.')
 import logging,torch,numpy as np
 from PIL import Image
 import diffusers,utils.hf_xet_fallback as helper
 from safetensors import safe_open
 from core.inference.video_minimax_h3_te import load_h3_quantized_text_encoder
 from core.inference.diffusion_comfy_quant import load_comfy_quant_transformer,scan_comfy_quant
 from transformers import AutoTokenizer,AutoProcessor
 assert torch.version.hip and torch.cuda.is_available()
 helper.hf_hub_download_with_xet_fallback=lambda *args,**kwargs:str(current_files(FILES)[1][0])
 metrics.update_generation_stage('load')
 prepare_pipeline_config()
 edit = None if image_only_generation else read_snapshot(job, request)
 method=edit['method'] if edit else None
 pipe=masked.inpaint_pipeline(BASE) if method==masked.INPAINT else diffusers.ModularPipeline.from_pretrained(str(BASE),workflow='ref2va',local_files_only=True)
 use_video_only_decode(pipe)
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
 path=str(REF_FILES[0][0]);scan=scan_comfy_quant(path)
 model=load_comfy_quant_transformer(diffusers.MiniMaxH3Transformer3DModel,path,scan,{'config':str(REF),'subfolder':'transformer_ref','torch_dtype':torch.bfloat16,'local_files_only':True},int8_backend=None,fp8_backend=None,fp8_storage=True,family='minimax-h3')
 if getattr(model,'_unsloth_comfy_quant',{}).get('fp8_stored')!=300:raise RuntimeError('FP8 계층 수 불일치')
 model=model.to(GPU_DEVICE)
 # Diffusers-native LightX2V LoRA, each factor is applied at alpha/rank.
 class LoRALinear(torch.nn.Module):
  def __init__(self,base,a,b,scale):
   super().__init__();self.base=base;self.in_features=base.in_features;self.out_features=base.out_features;self.register_buffer('lora_a',a);self.register_buffer('lora_b',b);self.scale=scale
  def forward(self,x,*args,**kwargs):
   return self.base(x,*args,**kwargs)+torch.nn.functional.linear(torch.nn.functional.linear(x,self.lora_a),self.lora_b)*self.scale
 names=[];alpha=None
 if request.get('turbo',True):
  with safe_open(str(REF_FILES[1][0]),framework='pt',device=CPU_DEVICE) as f:
   keys=list(f.keys()); suffix='.lora_A.default.weight'; names=sorted(k[:-len(suffix)] for k in keys if k.endswith(suffix))
   if len(names)*2!=len(keys) or not names:raise ValueError('LoRA 키 구성 오류')
   alpha=float(f.metadata()['alpha'])
   for name in names:
    parent_name,_,leaf=name.rpartition('.');parent=model.get_submodule(parent_name);old=getattr(parent,leaf)
    a=f.get_tensor(name+suffix);b=f.get_tensor(name+'.lora_B.default.weight')
    if len(a.shape)!=2 or len(b.shape)!=2 or b.shape[1]!=a.shape[0] or getattr(old,'in_features',None)!=a.shape[1] or getattr(old,'out_features',None)!=b.shape[0]:raise ValueError(f'LoRA 차원 불일치: {name}')
    setattr(parent,leaf,LoRALinear(old,a.clone().to(GPU_DEVICE),b.clone().to(GPU_DEVICE),alpha/a.shape[0]))
 def apply_comfy_adapter(path,strength,label):
  if not strength:
   return 0
  target_count=0
  from core.inference.video_minimax_h3_comfy import h3_comfy_key_map
  with safe_open(str(path),framework='pt',device=CPU_DEVICE) as f:
   keys=list(f.keys());suffix='.lora_A.weight';adapter_names=sorted(k[:-len(suffix)] for k in keys if k.endswith(suffix))
   if not adapter_names or len(adapter_names)*2!=len(keys):raise ValueError(f'{label} LoRA 키 구성 오류')
   for name in adapter_names:
    a=f.get_tensor(name+suffix);b=f.get_tensor(name+'.lora_B.weight')
    if not name.startswith('diffusion_model.') or len(a.shape)!=2 or len(b.shape)!=2 or b.shape[1]!=a.shape[0]:raise ValueError(f'{label} LoRA 차원 오류')
    for mapped,rows in h3_comfy_key_map(name.removeprefix('diffusion_model.')+'.weight',b.shape):
     parent_name,_,leaf=mapped.removesuffix('.weight').rpartition('.');parent=model.get_submodule(parent_name);old=getattr(parent,leaf)
     part=torch.cat([b[start:start+length] for start,length in rows]) if rows else b
     if old.in_features!=a.shape[1] or old.out_features!=part.shape[0]:raise ValueError(f'{label} LoRA 차원 불일치: {mapped}')
     setattr(parent,leaf,LoRALinear(old,a.clone().to(GPU_DEVICE),part.clone().to(GPU_DEVICE),float(strength)))
     target_count+=1
  if target_count!=312:raise ValueError(f'{label} LoRA 대상 수 불일치: {target_count}')
  return target_count
 motion_weight=request.get('motion_repair_weight',0)
 motion_count=apply_comfy_adapter(MOTION_REPAIR,motion_weight,'Motion Repair')
 vanish_weight=request.get(VANISH_FIELD,0)
 vanish_count=apply_comfy_adapter(VANISH_PATH,vanish_weight,'H3-Vanish-Anything')
 person_count=apply_comfy_adapter(masked.PERSON_PATH,1.0 if method==masked.PERSON else 0,'H3 Person Remover V1')
 pipe.update_components(transformer_ref=model)
 backend = backend_name(request)
 write_record_atomically(attempt/'runtime-environment.json',{'mask_method':method,'mask_asset_sha256':masked.ASSETS[method][2] if edit else None,'person_targets':person_count,BACKEND_FIELD:backend,'comfy_kitchen_version':CK_VERSION if backend == CK_INT8 else None,VANISH_FIELD:vanish_weight,'vanish_targets':vanish_count,'vanish_sha256':VANISH_SHA256 if vanish_count else None,'backend':'Hugging Face Diffusers','diffusers':diffusers.__version__,'torch':str(torch.__version__),'hip':torch.version.hip,'gpu':torch.cuda.get_device_name(0),'transformer':'Ref2VA FP8 storage / BF16 GPU compute','text_encoder':'INT8 ConvRot','turbo_enabled':request.get('turbo',True),'turbo_lora_applied':len(names),'turbo_alpha':alpha,'turbo_rank':128 if names else None,'motion_repair_weight':motion_weight,'motion_repair_targets':motion_count,'motion_repair_scale_assumption':'alpha equals rank','unsloth_revision':LOADER_REVISION,'memory_management':{'release_text_encoder':request.get('text_encoder_offload',False)},'experimental_resolution':True,'reference_canvas':'Diffusers native reference normalization','vae_clip_profiling':True,'pytorch_alloc_conf':os.environ.get('PYTORCH_ALLOC_CONF')})
 from diffusers.modular_pipelines.minimax_h3 import MiniMaxH3ImageReference, MiniMaxH3VideoReference
 video_reference = None
 if not image_only_generation:
  video_reference = load_edit_video_reference(job, request, edit, MiniMaxH3VideoReference)
 # 참조 영상은 출력 크기와 독립적으로 Diffusers가 종횡비에 맞춰 정규화한다.
 # Profile the boundaries independently; progress used to say inference even during reference encoding.
 import faulthandler,time
 import shutil
 from workflow.generators.minimax_h3_ref2va.attention_trace import install_attention_trace
 shutil.copyfile(Path(__file__).with_name('attention_trace.py'),attempt/'attention-trace-source.py')
 print('REF2VA_ATTENTION_TRACE',install_attention_trace(attempt,torch),flush=True)
 from workflow.generators.minimax_h3_ref2va.contiguous_attention import install_contiguous_attention
 shutil.copyfile(Path(__file__).with_name('contiguous_attention.py'),attempt/'contiguous-attention-source.py')
 print('REF2VA_CONTIGUOUS_ATTENTION',install_contiguous_attention(attempt,torch,backend),flush=True)
 from diffusers.modular_pipelines.minimax_h3 import encoders as h3_encoders
 def wrap_stage(cls,label):
  original=cls.__call__
  def profiled(self,*args,**kwargs):
   nonlocal encoder
   print(f'REF2VA_STAGE_START {label}',flush=True);metrics.update_generation_stage(label);started=time.monotonic()
   try:
    result=original(self,*args,**kwargs)
    torch.cuda.synchronize()
    print(f'REF2VA_STAGE_DONE {label} seconds={time.monotonic()-started:.2f}',flush=True)
    if label==REFERENCE_TEXT_STAGE and request.get('text_encoder_offload',False):
     import weakref
     from workflow.generators.minimax_h3_ref2va.encoder_release import release_text_encoder
     encoder_reference=weakref.ref(encoder)
     encoder=None
     release_text_encoder(pipe,encoder_reference,torch.cuda)
    return result
   except BaseException:
    print(f'REF2VA_STAGE_FAILED {label} seconds={time.monotonic()-started:.2f}',flush=True);raise
  cls.__call__=profiled
 wrap_stage(h3_encoders.MiniMaxH3Ref2VATextEncoderStep,REFERENCE_TEXT_STAGE)
 wrap_stage(h3_encoders.MiniMaxH3Ref2VAReferenceEncoderStep,'reference_vae_encode')
 from workflow.generators.minimax_h3_ref2va import finite_probe
 if request.get("history_tag")==finite_probe.TAG:
  shutil.copyfile(finite_probe.__file__,attempt/"finite-probe-source.py")
  finite_probe.install(attempt,torch,encoder,vae,model)
 vae_encode_clip=vae._encode_clip
 clip_number=[0]
 def profiled_clip(x):
  clip_number[0]+=1; started=time.monotonic(); print(f'REF2VA_VAE_CLIP_START {clip_number[0]} shape={tuple(x.shape)}',flush=True)
  y=vae_encode_clip(x);torch.cuda.synchronize();print(f'REF2VA_VAE_CLIP_DONE {clip_number[0]} seconds={time.monotonic()-started:.2f}',flush=True);return y
 vae._encode_clip=profiled_clip
 encoder.register_forward_pre_hook(lambda _m,args,kwargs: print('REF2VA_QWEN_FORWARD_START '+str({k:tuple(v.shape) for k,v in kwargs.items() if torch.is_tensor(v)}),flush=True),with_kwargs=True)
 encoder.register_forward_hook(lambda _m,_a,_o: print('REF2VA_QWEN_FORWARD_DONE',flush=True))
 model.register_forward_pre_hook(lambda _m,args,kwargs: (metrics.update_generation_stage('inference'), print('REF2VA_DENOISER_START '+str({k:tuple(v.shape) for k,v in kwargs.items() if torch.is_tensor(v)}),flush=True),None)[-1],with_kwargs=True)
 faulthandler.dump_traceback_later(90,repeat=True)
 metrics.update_generation_stage('reference_prepare')
 step=[0]
 def check_output(_module,_args,output):
  def check(x):
   if torch.is_tensor(x) and not torch.isfinite(x).all().item():raise ValueError('생성 모델 출력에 비유한 값')
   if isinstance(x,(tuple,list)):
    for y in x:check(y)
  check(output);step[0]+=1;metrics.record_generation_step(step[0])
 if request["frames"] in (39,56,73,90,107):
  # This worker runs one job per process. Keep the default limit for standard jobs.
  from diffusers.modular_pipelines.minimax_h3.modular_pipeline import MiniMaxH3ModularPipeline
  MiniMaxH3ModularPipeline.min_duration=property(lambda self: 39 / 24)
  print(f"{request['frames']}프레임 실험: 최소 출력 길이 검사를 완화합니다.",flush=True)
 hook=model.register_forward_hook(check_output)
 with torch.no_grad():
  references, extra = prepare_pipeline_references(
   job, request, MiniMaxH3ImageReference, video_reference, edit, MiniMaxH3VideoReference)
  result=pipe(**extra,prompt=request['prompt'],references=references,width=request['width'],height=request['height'],num_frames=request['frames'],num_inference_steps=inference_steps(request),generator=torch.Generator(device=CPU_DEVICE).manual_seed(request['seed']),output_type='np',output=['videos'])
 faulthandler.cancel_dump_traceback_later()
 hook.remove()
 videos=result['videos'];frames=np.asarray(videos[0])
 if not np.isfinite(frames).all():raise ValueError('영상에 비유한 값이 있습니다.')
 frames=(np.clip(frames,0,1)*255).round().astype(np.uint8)
 if len(frames)!=request['frames'] or step[0] != inference_steps(request) - 1:raise ValueError(f'프레임 또는 스텝 수 불일치: {len(frames)}, {step[0]}')
 if edit:
  frames=np.stack(list(merge_frames(video_reference.frames,frames,edit)))
 metrics.update_generation_stage('saving');hashes=save_video_outputs(attempt,frames,24)
 return {'attempt':attempt.name,'frames':len(frames),'fps':24,'video':'preview.mp4','output_sha256':hashes,'video_sha256':hashlib.sha256((attempt/'preview.mp4').read_bytes()).hexdigest(),'model_id':'MiniMax H3 Ref2VA Diffusers FP8' + (' + Turbo' if request.get('turbo',True) else ''),'turbo':request.get('turbo',True),'steps':request['steps'],'quality_status':'사용자 검수 대기'}
if __name__=='__main__':run_reference_video_worker(JOB_STORAGE,Path(__file__),validate,execute,assets_validator_takes_request=True,use_attempt_temp=True)
