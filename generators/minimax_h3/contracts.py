"""MiniMax H3 I2V의 입력 및 준비 상태 계약."""
from generators.minimax_h3.runtime_contract import LOADER_REVISION
from generators.minimax_h3.video_contract import (
    DIFFUSERS_STEPS,
    FIRST_FRAME,
    MOTION_REPAIR_V2_LORA,
    NO_MOTION_LORA,
    ART_REFERENCE_MODE, ART_REFERENCE_FRAMES, valid_video_reference_count,
    WEAPON_COMBAT_LORA,
)
from workflow.common.management_commands import GENERATION_COMMAND_NAME
from workflow.common.generation_storage import resolve_generation_paths
from pathlib import Path
import io
from PIL import Image
from workflow.domains.image.three_reference_generation import REFERENCE_IMAGE_LIMIT, decode_reference_image
from generators.minimax_h3.assets import FILES, current_files
from workflow.common.model_storage_layout import resolve_minimax_snapshot

ROOT = Path(__file__).resolve().parents[2]
JOB_STORAGE = resolve_generation_paths(ROOT, 'minimax-h3-i2v')[0]
from generators.common.setup_rocm import ROCM_PYTHON_EXECUTABLE as PYTHON
RUNTIME = ROOT / '.local/minimax-h3-diffusers'
REVISION = LOADER_REVISION
MOTION_LORAS = {
    WEAPON_COMBAT_LORA: ('Bunny_weapon_combatV1.safetensors', 155110272, 'd49de2902f3ea5e6889d9489c031ed64694de93d6a77c111d164f83c0dc359df'),
    'combat_base_v2': ('H3_Combat_V2.safetensors', 155110280, '5b3edb09e9d6029439badf9bc9db4ba4a355ae679b0810888de82c4793c0bac8'),
    MOTION_REPAIR_V2_LORA: ('Motion_Repair_V2.safetensors', 155110272, 'edfa0e2858caeba7be9108883f61da8525d3c58af998c94ac7a449d9603d7574'),
}

def selected_motion_lora(request):
    if 'weapon_combat_weight' in request and ('motion_lora' in request or 'motion_lora_weight' in request):
        raise ValueError('구형 및 신규 LoRA 설정을 함께 사용할 수 없습니다.')
    name=request.get('motion_lora', WEAPON_COMBAT_LORA if request.get('weapon_combat_weight', 0) else NO_MOTION_LORA)
    weight=request.get('motion_lora_weight', request.get('weapon_combat_weight', 0))
    if (
        not isinstance(name, str)
        or name not in (NO_MOTION_LORA, *MOTION_LORAS)
        or type(weight) not in (int, float)
        or not 0 <= weight <= 1
        or (name == NO_MOTION_LORA and weight != 0)
        or (name != NO_MOTION_LORA and weight == 0)
    ):
        raise ValueError('동작 LoRA와 0 초과 1 이하의 강도를 확인하세요.')
    return name, weight


def inspect_runtime():
    missing=[]
    try:
        records = current_files(FILES)
    except ValueError as error:
        return {'ready': False, 'missing': [str(error)], 'message': '준비 필요: '+str(error)}
    for path,size,_ in records:
        if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
            missing.append(path.name)
    for path in (PYTHON,RUNTIME/'deps/diffusers/__init__.py',RUNTIME/'deps/accelerate/__init__.py',
                 RUNTIME/'deps/torchao/__init__.py',RUNTIME/'backend/core/inference/video_minimax_h3_te.py',
                 RUNTIME/'backend/core/inference/diffusion_comfy_quant.py',
                 ROOT/'.model/minimax-h3-diffusers/vae/config.json',
                 ROOT/'.model/minimax-h3-diffusers/vae/diffusion_pytorch_model.safetensors.index.json',
                 ROOT/'.model/minimax-h3-diffusers/audio_vae/config.json'):
        if not path.is_file(): missing.append(path.name)
    try:
        if (RUNTIME/'UNSLOTH_REVISION').read_text().strip()!=REVISION: missing.append('변환 로더 리비전')
    except OSError:
        missing.append('변환 로더 리비전')
    snapshot=resolve_minimax_snapshot(ROOT / '.model')
    for relative in ('modular_model_index.json','transformer/config.json','text_encoder/config.json','processor/preprocessor_config.json','tokenizer/tokenizer.json','scheduler/scheduler_config.json','audio_scheduler/scheduler_config.json'):
        if not (snapshot/relative).is_file(): missing.append(relative)
    return {'ready':not missing,'missing':missing,'message':'Diffusers I2V 파일 준비 완료 · 실행 시 SHA-256 검증' if not missing else '준비 필요: '+', '.join(missing)}


SUPPORTED_VIDEO_RESOLUTIONS = frozenset({(1920,1088),(1280,1280),(1280,1024),(1024,1024),(1024,768),(1344,768),(768,1344),(768,1024),(512,768),(768,768)})

def validate_request(request, *, allow_legacy=False):
    if (
        not isinstance(request, dict)
        or (not {'action', 'prompt', 'images', 'width', 'height', 'frames', 'steps', 'seed'} <= set(request) or set(request) - {'action', 'prompt', 'images', 'width', 'height', 'frames', 'steps', 'seed', 'mode', 'turbo', 'weapon_combat_weight', 'motion_lora', 'motion_lora_weight', 'step_convention', 'history_tag'})
        or request.get('action') != GENERATION_COMMAND_NAME
    ):
        raise ValueError('MiniMax H3 요청 필드가 올바르지 않습니다.')
    mode = request.get('mode', FIRST_FRAME)
    if mode == ART_REFERENCE_MODE:
        # 이 모드는 구형 FL2VA 입력의 해상도와 스텝 예외를 적용하지 않는다.
        allow_legacy = False
        if request.keys() & {'weapon_combat_weight', 'motion_lora', 'motion_lora_weight'}:
            raise ValueError('Ref2VA 원화 참조에서는 동작 LoRA를 사용할 수 없습니다.')
        if type(request['frames']) is not int or request['frames'] not in ART_REFERENCE_FRAMES:
            raise ValueError('원화 참조 영상은 39~345프레임을 17프레임 간격으로 선택하세요.')
    name,_=selected_motion_lora(request)
    if name == WEAPON_COMBAT_LORA and not allow_legacy:
        raise ValueError('Weapon Combat LoRA는 실험 결과에 따라 폐기되어 새 작업에 사용할 수 없습니다. 기존 이력은 조회할 수 있습니다.')
    if name == MOTION_REPAIR_V2_LORA and not allow_legacy:
        raise ValueError('Motion Repair는 Ref2VA 영상 편집기에서 사용하세요.')
    if not isinstance(request['prompt'],str) or not request['prompt'].strip() or len(request['prompt'])>8000:
        raise ValueError('동작 프롬프트를 1~8000자로 입력하세요.')
    if (type(request['width']) is not int or type(request['height']) is not int
            or (request['width'],request['height']) not in (SUPPORTED_VIDEO_RESOLUTIONS | ({(1216,1216),(1024,1024),(1216,1024),(832,480),(768,448),(1280,736),(1280,720),(512,512)} if allow_legacy else set()))
            or type(request['frames']) is not int or (request['frames'] not in range(124, 346, 17) and request['frames'] not in (22, 39, 56, 73, 90, 107) and not (allow_legacy and request['frames'] in (39,48,56,90)))
            or type(request['steps']) is not int or not 2 <= request['steps'] <= 51):
        raise ValueError('1920×1088·1280×1280·1280×1024·1024×1024·1024×768·1344×768·768×1344·768×1024·512×768·768×768, 22·39·56·90프레임(실험), 73·107프레임 또는 124~345프레임(17프레임 간격) · 2~51스텝 설정을 사용하세요.')
    if type(request.get('turbo', True)) is not bool:
        raise ValueError('Turbo 사용 여부는 참 또는 거짓이어야 합니다.')
    if request.get('turbo', True) and request['steps'] not in (4, 5, 7, 8, 9) and not allow_legacy:
        raise ValueError('Turbo 사용 시 스텝은 4, 5, 7, 8 또는 9여야 합니다.')
    if type(request['seed']) is not int or not 0<=request['seed']<=2147483647:
        raise ValueError('시드는 0~2147483647의 정수여야 합니다.')
    if allow_legacy and request['frames'] in (39,48) and mode!=FIRST_FRAME:
        raise ValueError('과거 짧은 영상은 첫 프레임 모드만 지원했습니다.')
    if not isinstance(request['images'], list) or not valid_video_reference_count(mode, len(request['images'])):
        raise ValueError('생성 모드에 맞는 참조 이미지 수를 확인하세요.')
    for encoded in request['images']:
        original = decode_reference_image(encoded)
        with Image.open(io.BytesIO(original)) as image:
            if mode == ART_REFERENCE_MODE:
                if len(original) > REFERENCE_IMAGE_LIMIT or max(image.size) > 4 * min(image.size):
                    raise ValueError('참조 원화는 장당 3 MB 이하, 종횡비 1:4~4:1의 PNG로 준비하세요.')
                continue
            if image.size!=((832,480) if (request['width'],request['height'])==(768,448) else (request['width'],request['height'])): raise ValueError('참조 이미지 크기가 생성 해상도와 일치해야 합니다.')
    prompt=request['prompt'].strip()
    if len(prompt)>8000:
        raise ValueError('트리거를 포함한 동작 프롬프트는 8000자 이하여야 합니다.')
    if request.get('step_convention', DIFFUSERS_STEPS) != DIFFUSERS_STEPS: raise ValueError('스텝 기준 오류')
    from workflow.common.history_summaries import validate_history_tag
    history_tag={'history_tag':validate_history_tag(request['history_tag'])} if 'history_tag' in request else {}
    return {**request,**history_tag,'prompt':prompt,'step_convention':DIFFUSERS_STEPS,'tag':'minimax-h3-i2v'}
