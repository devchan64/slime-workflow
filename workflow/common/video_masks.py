"""24fps 원본 좌표계로 고정한 레이어 사본과 무손실 합성."""
import base64
import hashlib
import io
import json
import os
import stat
from pathlib import Path

MASK_FIELD = 'mask_edit'
MASK_HASH = 'mask_sha256'
MASK_FILE = 'mask-edit.json'
MAX_MASK_BYTES = 6 * 1024 * 1024
PROTECT = 'protect'
TARGETS = ('person', 'weapon', 'shadow', 'effect')
LAYERS = (*TARGETS, PROTECT)
FPS = 24


def encode_snapshot(edit):
    payload = json.dumps(edit, separators=(',', ':'), sort_keys=True).encode()
    if len(payload) > MAX_MASK_BYTES:
        raise ValueError('마스크 사본은 6MiB 이하여야 합니다.')
    return payload


def save_snapshot(directory, saved):
    if MASK_FIELD not in saved:
        return
    edit = saved.pop(MASK_FIELD)
    payload = encode_snapshot(edit)
    with (Path(directory) / MASK_FILE).open('xb') as stream:
        stream.write(payload)
    saved[MASK_HASH] = hashlib.sha256(payload).hexdigest()
    saved['mask_method'] = edit['method']


def read_snapshot(directory, saved):
    if MASK_HASH not in saved and 'mask_method' not in saved:
        return None
    path = Path(directory) / MASK_FILE
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as error:
        raise ValueError('마스크 사본을 열 수 없습니다.') from error
    with os.fdopen(descriptor, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise ValueError('일반 마스크 파일이 필요합니다.')
        payload = stream.read(MAX_MASK_BYTES + 1)
    if len(payload) > MAX_MASK_BYTES:
        raise ValueError('마스크 사본을 확인하세요.')
    if hashlib.sha256(payload).hexdigest() != saved.get(MASK_HASH):
        raise ValueError('마스크 사본이 변경됐습니다.')
    edit = json.loads(payload)
    if edit['method'] != saved.get('mask_method') or edit['source'] != saved['edit_video_sha256']:
        raise ValueError('마스크와 원본 또는 처리 방식이 일치하지 않습니다.')
    return edit


def decode_layer(encoded, size):
    import numpy as np
    from PIL import Image
    try:
        raw = base64.b64decode(encoded, validate=True)
        with Image.open(io.BytesIO(raw), formats=['PNG']) as image:
            if image.size != size or image.is_animated or image.mode != 'L':
                raise ValueError
            return np.asarray(image) >= 128
    except (TypeError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ValueError('원본과 같은 크기의 단일 PNG 마스크가 필요합니다.') from exc


def validate_edit(edit, size, count, digest):
    fields = {'method', 'source', 'layers', 'expand', 'feather'}
    if not isinstance(edit, dict) or set(edit) != fields or edit['source'] != digest:
        raise ValueError('마스크의 원본 또는 설정을 확인하세요.')
    encode_snapshot(edit)
    for key, limit in (('expand', 32), ('feather', 16)):
        if type(edit[key]) is not int or not 0 <= edit[key] <= limit:
            raise ValueError('모델 확장은 0~32px, 안쪽 경계는 0~16px입니다.')
    layers = edit['layers']
    if not isinstance(layers, list) or len(layers) != count:
        raise ValueError('빈 프레임도 포함해 마스크를 원본 길이에 맞추세요.')
    for frame in layers:
        if not isinstance(frame, dict) or set(frame).difference(LAYERS):
            raise ValueError('마스크 레이어를 확인하세요.')
        for encoded in frame.values():
            decode_layer(encoded, size)


def regions(frame, size, expand):
    """확장은 추론에만 적용한다. 보호 영역은 확장한 뒤 한 번 더 제외한다."""
    import cv2
    import numpy as np
    target = np.zeros(size[::-1], dtype=np.uint8)
    for name in TARGETS:
        if name in frame:
            target |= decode_layer(frame[name], size)
    protected = decode_layer(frame[PROTECT], size) if PROTECT in frame else False
    target[protected] = 0
    model = cv2.dilate(target, np.ones((2 * expand + 1,) * 2, np.uint8)) if expand else target.copy()
    model[protected] = 0
    return target, model


def blend_linear(original, candidate, alpha):
    import numpy as np

    def linear(rgb):
        values = rgb.astype(np.float32) / 255
        return np.where(values <= .04045, values / 12.92, ((values + .055) / 1.055) ** 2.4)

    mixed = linear(original) * (1 - alpha) + linear(candidate) * alpha
    srgb = np.where(mixed <= .0031308, 12.92 * mixed, 1.055 * mixed ** (1 / 2.4) - .055)
    return np.rint(srgb * 255).clip(0, 255).astype(np.uint8)


def composite(original, candidate, target, feather):
    import cv2
    import numpy as np
    if original.shape != candidate.shape or original.shape[:2] != target.shape or original.dtype != np.uint8 or candidate.dtype != np.uint8:
        raise ValueError('합성 입력의 크기와 8비트 형식을 확인하세요.')
    output = original.copy()
    inside = target.astype(bool)
    if feather and inside.any() and not inside.all():
        distance = cv2.distanceTransform(target, cv2.DIST_L2, 5)
        edge = inside & (distance < feather)
        output[inside] = candidate[inside]
        output[edge] = blend_linear(original[edge], candidate[edge], distance[edge, None] / feather)
    else:
        output[inside] = candidate[inside]
    if np.any(np.any(output != original, axis=2) & ~inside):
        raise ValueError('합성 범위 밖의 원본이 변경됐습니다.')
    return output


def merge_frames(originals, candidates, edit):
    for original, candidate, frame in zip(originals, candidates, edit['layers'], strict=True):
        target, _ = regions(frame, original.shape[1::-1], 0)
        yield composite(original, candidate, target, edit['feather'])
