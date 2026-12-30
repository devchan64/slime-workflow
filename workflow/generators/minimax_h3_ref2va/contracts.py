"""MiniMax H3 Ref2VA 영상 편집 입력과 저장 사본 계약."""
from workflow.generators.minimax_h3_ref2va.attention_backend import BACKEND_FIELD, backend_name
from workflow.generators.minimax_h3_ref2va.vanish import VANISH_FIELD
from generators.minimax_h3.video_contract import DIFFUSERS_STEPS, EDIT_VIDEO_FILENAME
from workflow.common.management_commands import GENERATION_COMMAND_NAME
from workflow.common.generation_storage import resolve_generation_paths
from workflow.generators.minimax_h3_ref2va import masked
from workflow.common.video_masks import FPS, MASK_FIELD, save_snapshot
import base64
import binascii
import hashlib
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
JOB_STORAGE = resolve_generation_paths(ROOT, 'minimax-h3-ref2va')[0]
from generators.common.setup_rocm import ROCM_PYTHON_EXECUTABLE as PYTHON
MAX_VIDEO_BYTES = 27 * 1024 * 1024
SOURCE_RESOLUTIONS = {(512, 512), (768, 512), (512, 768), (768, 768), (1024, 1024), (1344, 768)}
OUTPUT_RESOLUTIONS = SOURCE_RESOLUTIONS | {(1920, 1088)}


def decode_video_attachment(value):
    if not isinstance(value, str) or len(value) > ((MAX_VIDEO_BYTES + 2) // 3) * 4:
        raise ValueError('입력 영상은 27MiB 이하 MP4여야 합니다.')
    try:
        data = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError('입력 영상의 인코딩이 올바르지 않습니다.') from error
    if len(data) > MAX_VIDEO_BYTES or len(data) < 12 or data[4:8] != b'ftyp':
        raise ValueError('입력 영상은 27MiB 이하 MP4여야 합니다.')
    return data


def validate_source_fps(fps):
    if fps is None or not any(abs(fps - rate) <= .01 for rate in (12, 24)):
        raise ValueError('입력 영상은 12fps 또는 24fps여야 합니다.')


def validate_video_content(data, *, fixed_timeline=False):
    # 영상 디코더의 결과를 검사하며 컨테이너 헤더만으로 입력을 승인하지 않는다.
    import cv2
    validation_root = ROOT / '.tmp' / 'minimax-h3-ref2va-validation'
    validation_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=validation_root, suffix='.mp4') as temporary:
        temporary.write(data)
        temporary.flush()
        capture = cv2.VideoCapture(temporary.name)
        try:
            if not capture.isOpened():
                raise ValueError('입력 영상을 열 수 없습니다.')
            width, height = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)), int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
            if (width, height) not in SOURCE_RESOLUTIONS:
                raise ValueError('입력 영상은 512×512, 768×512, 512×768, 768×768, 1024×1024 또는 1344×768이어야 합니다.')
            validate_source_fps(capture.get(cv2.CAP_PROP_FPS))
            count = 0
            while count <= 345:
                ok, frame = capture.read()
                if not ok:
                    break
                if frame is None or frame.shape[:2] != (height, width):
                    raise ValueError('입력 영상 프레임이 올바르지 않습니다.')
                if fixed_timeline and abs(capture.get(cv2.CAP_PROP_POS_MSEC) - count * 1000 / FPS) > 1:
                    raise ValueError('마스크 편집에는 0초에서 시작하는 고정 24fps 영상이 필요합니다.')
                count += 1
            if not 22 <= count <= 345:
                raise ValueError('입력 영상은 22~345프레임이어야 합니다.')
            return width, height, count, capture.get(cv2.CAP_PROP_FPS)
        finally:
            capture.release()


def validate_request(request):
    fields = {'action', 'prompt', 'images', 'edit_video', 'width', 'height', 'frames', 'steps', 'seed'}
    if not isinstance(request, dict) or not fields <= set(request) or set(request)-fields-{MASK_FIELD,BACKEND_FIELD,VANISH_FIELD,'motion_repair_weight','turbo','step_convention','text_encoder_offload','history_tag'} or request.get('action') != GENERATION_COMMAND_NAME:
        raise ValueError('Ref2VA 요청 필드가 올바르지 않습니다.')
    backend_name(request)
    if type(request.get('text_encoder_offload',False)) is not bool:
        raise ValueError('텍스트 인코더 해제 설정을 확인하세요.')
    if VANISH_FIELD in request:
        strength = request[VANISH_FIELD]
        if type(strength) not in (int, float) or not 0 < strength <= 2:
            raise ValueError("Vanish 강도는 0 초과 2 이하로 입력하세요.")
    weight=request.get('motion_repair_weight',0)
    if type(weight) not in (int,float) or not 0 <= weight <= 1:
        raise ValueError('Motion Repair 강도는 0~1이어야 합니다.')
    if not isinstance(request['prompt'], str) or not 1 <= len(request['prompt'].strip()) <= 8000:
        raise ValueError('편집 프롬프트를 1~8000자로 입력하세요.')
    from workflow.domains.image.three_reference_generation import decode_reference_image
    if not isinstance(request['images'], list) or len(request['images']) > 9:
        raise ValueError('참조 이미지는 0~9장이어야 합니다.')
    for image in request['images']:
        decode_reference_image(image)
    if any(type(request[k]) is not int for k in ('width','height')) or (request['width'],request['height']) not in OUTPUT_RESOLUTIONS or type(request['frames']) is not int or request['frames'] not in range(39,346,17):
        raise ValueError('출력은 512×512, 768×512, 512×768, 768×768, 1024×1024, 1344×768 또는 1920×1088 및 39~345프레임(17프레임 간격)을 사용하세요.')
    turbo=request.get('turbo',True)
    if type(turbo) is not bool or type(request['steps']) is not int or not 2 <= request['steps'] <= 51 or (turbo and request['steps'] not in (4,5,7,8,9)):
        raise ValueError('Turbo 사용 시 4, 5, 7, 8 또는 9스텝, 미사용 시 2~51스텝을 사용하세요.')
    if type(request['seed']) is not int or not 0 <= request['seed'] <= 2147483647:
        raise ValueError('시드는 0~2147483647의 정수여야 합니다.')
    data = decode_video_attachment(request['edit_video'])
    if MASK_FIELD in request:
        geometry = validate_video_content(data, fixed_timeline=True)
        masked.validate_mask_request(request, geometry, hashlib.sha256(data).hexdigest())
    else:
        validate_video_content(data)
    if request.get('step_convention',DIFFUSERS_STEPS) != DIFFUSERS_STEPS: raise ValueError('스텝 기준 오류')
    from workflow.common.history_summaries import validate_history_tag
    history_tag={'history_tag':validate_history_tag(request['history_tag'])} if 'history_tag' in request else {}
    return {**request, **history_tag, 'prompt': request['prompt'].strip(), 'step_convention':DIFFUSERS_STEPS, 'tag': 'minimax-h3-ref2va'}


def save_video_input(job_root, request):
    saved = dict(request)
    data = decode_video_attachment(saved.pop('edit_video'))
    (Path(job_root) / EDIT_VIDEO_FILENAME).write_bytes(data)
    saved['edit_video_file'] = EDIT_VIDEO_FILENAME
    saved['edit_video_sha256'] = hashlib.sha256(data).hexdigest()
    save_snapshot(job_root, saved)
    return saved
