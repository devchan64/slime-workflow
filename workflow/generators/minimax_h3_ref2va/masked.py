"""검토한 로컬 코드와 LoRA만 사용하고 원본 배열은 합성 때까지 유지한다."""
import hashlib
from pathlib import Path
from types import ModuleType

from workflow.common.video_masks import FPS, MASK_FIELD, regions, validate_edit
from workflow.generators.minimax_h3_ref2va.vanish import VANISH_FIELD

ROOT = Path(__file__).resolve().parents[3]
INPAINT = 'inpaint'
PERSON = 'person'
GREEN = (0, 255, 0)
PERSON_PATH = ROOT / '.model/minimax-h3-motion-loras/H3-Person-Remover-V1.safetensors'
BLOCK_PATH = ROOT / '.local/minimax-h3-ref2va/inpaint.py'
ASSETS = {
    PERSON: (PERSON_PATH, 155110584, 'b01dc9fe888c2f4e455a8eb3b4878dfd4038ee0e2320a7b186c7935e65c93ba5'),
    INPAINT: (BLOCK_PATH, 51097, 'ec4afd643b0e505dc3aa03b48a926a6a9d135db05db16b2f4149946070803bdc'),
}


def mask_status():
    return {method: path.is_file() and not path.is_symlink() and path.stat().st_size == size
            for method, (path, size, _) in ASSETS.items()}


def check_asset(method):
    if not isinstance(method, str) or not mask_status().get(method):
        raise ValueError('마스크 처리 방식과 로컬 설치 파일을 확인하세요.')
    path, _, digest = ASSETS[method]
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
            raise ValueError('마스크 처리 파일의 해시가 다릅니다.')


def inpaint_pipeline(base):
    # 검증한 바이트만 실행한다. 캐시된 pyc와 원격 모듈 로딩을 사용하지 않는다.
    source = BLOCK_PATH.read_bytes()
    if hashlib.sha256(source).hexdigest() != ASSETS[INPAINT][2]:
        raise ValueError('인페인팅 블록 검증 실패')
    module = ModuleType(BLOCK_PATH.stem)
    exec(compile(source, str(BLOCK_PATH), 'exec'), module.__dict__)
    return module.MiniMaxH3Ref2VAInpaintBlocks().init_pipeline(str(base))


def validate_mask_request(request, geometry, digest):
    edit = request[MASK_FIELD]
    width, height, count, fps = geometry
    if (width, height, count) != (request['width'], request['height'], request['frames']) or abs(fps - FPS) > .001:
        raise ValueError('마스크 편집은 24fps 원본과 같은 크기와 프레임 수가 필요합니다.')
    validate_edit(edit, (width, height), count, digest)
    if edit['method'] not in (INPAINT, PERSON) or request.get('turbo', True) or request.get('motion_repair_weight') or VANISH_FIELD in request:
        raise ValueError('마스크 편집은 Inpainting 또는 Person Remover 하나만 사용하세요.')
    if edit['method'] == PERSON and len(request['images']) > 1:
        raise ValueError('Person Remover에는 깨끗한 첫 프레임 한 장만 지정하세요.')
    active = [regions(frame, (width, height), 0)[0].any() for frame in edit['layers']]
    if not any(active):
        raise ValueError('보호 영역 밖에 편집 대상을 그리세요.')
    if active[0] and not request['images']:
        raise ValueError('첫 프레임을 편집할 때는 깨끗한 참조 PNG가 필요합니다.')
    if request['images'] and edit['method'] == PERSON:
        import base64
        import io
        from PIL import Image
        with Image.open(io.BytesIO(base64.b64decode(request['images'][0]))) as image:
            if image.size != (width, height):
                raise ValueError('깨끗한 첫 프레임은 원본 영상과 크기가 같아야 합니다.')


def prepare_inputs(video, references, edit, image_type, video_type):
    import numpy as np
    source = np.asarray(video.frames)
    if abs(video.fps - FPS) > .001 or len(source) != len(edit['layers']):
        raise ValueError('디코딩된 시간축이 마스크와 일치하지 않습니다.')
    masks = np.stack([regions(frame, source.shape[2:0:-1], edit['expand'])[1] for frame in edit['layers']])
    images = references or [image_type(image=source[0].copy())]
    if edit['method'] == INPAINT:
        return images, dict(source_video=source, source_fps=FPS, mask=masks)
    if edit['method'] != PERSON:
        raise ValueError('마스크 처리 방식 오류')
    guide = source.copy()
    guide[masks.astype(bool)] = GREEN
    return [*images, video_type(frames=guide, fps=FPS)], {}
