"""가람 정면 두상 격자에 후면을 맞춘다. 화면은 후면 시점이므로 좌우 반전은 비교 격자에서만 한다."""
import base64
import hashlib
import json
from functools import lru_cache
from io import BytesIO

import cv2
import numpy as np
from PIL import Image

from . import body_registration, ear_registration

# r27.1 전처리 마스크의 두개골 최대 폭(100~199행), 정수리~절단면, 중심선.
FRONT = (18, 63, 428, 581)
BACK = (460, 63, 404, 576)
FRONT_CENTER = 214.5
BACK_CENTER = 200.5
SCALE_X = 366 / 356
SCALE_Y = 580 / 575
CENTER = 220.5
SIZE = (440, 584)
REAR_CENTER = SIZE[0] - 1 - CENTER
IMAGE_FIELD = "registeredRear"
MATRIX = np.array([[SCALE_X, 0, CENTER - SCALE_X * BACK_CENTER], [0, SCALE_Y, 3.]])
FRONT_MATRIX = np.array([[1., 0, CENTER - FRONT_CENTER], [0, 1., 3.]])


def warp(data, matrix, interpolation, border=0):
    return cv2.warpAffine(data, matrix, SIZE, flags=interpolation, borderValue=border)


def aligned_depth(depth, matrix):
    valid = np.isfinite(depth)
    mask = warp(valid.astype(np.uint8), matrix, cv2.INTER_NEAREST).astype(bool)
    weights = warp(valid.astype(np.float32), matrix, cv2.INTER_LINEAR)
    values = warp(np.where(valid, depth, 0), matrix, cv2.INTER_LINEAR)
    return np.divide(values, weights, out=np.full_like(values, np.nan), where=mask & (weights > 0))


@lru_cache(maxsize=1)
def images(content):
    """호출부에서 시트 해시를 확인한다. 동일 원본의 PNG를 화면과 측정에 공유한다."""
    with Image.open(BytesIO(content)) as image:
        sheet = np.asarray(image.convert("RGB"))
    def encode(rect, matrix):
        x, y, w, h = rect
        rgb = warp(sheet[y:y+h, x:x+w], matrix, cv2.INTER_LINEAR, (255, 255, 255))
        output = BytesIO()
        Image.fromarray(rgb).save(output, format="PNG")
        return output.getvalue()
    return encode(FRONT, FRONT_MATRIX), encode(BACK, MATRIX)



CACHE = "registered-sheets-r27.7"
MANIFEST = "registration.json"
FIELD = "sheetRegistration"
FILES = dict(registeredFront="front.png", registeredRear="rear.png",
             bodyFront="body-front.png", bodyRear="body-rear.png")
BODY_SIZE = (448, 702)
BODY_FRONT = (59, 12, 444, 702)
BODY_BACK = (521, 12, 442, 701)
BODY_MATRIX = np.array([[1., 0., 1.], [0., 1., 0.]])
BODY_ORIGIN = np.array([[1., 0., 2.], [0., 1., 0.]])
IDENTITY = np.eye(2, 3)


# 측면은 기존 전신 정합 좌표를 보존한다. 사선은 높이만 맞추고 각도는 추정하지 않는다.
EXTRA = dict(sideFace=(870, 60, 430, 575), sideBody=(1000, 0, 170, 724),
             frontQuarterFace=(1739, 60, 392, 583), rearQuarterFace=(1312, 61, 389, 576),
             frontQuarterBody=(1724, 12, 403, 704), rearQuarterBody=(1267, 13, 394, 703))
FACE_KEYS = frozenset(("sideFace", "frontQuarterFace", "rearQuarterFace"))
SIDE_KEYS = frozenset(("sideFace", "sideBody"))
FILES.update({key: key + ".png" for key in EXTRA})


def extra_matrix(key):
    if key in SIDE_KEYS:
        return IDENTITY
    _, _, w, h = EXTRA[key]
    target, offset = (581, 3) if key in FACE_KEYS else (702, 0)
    scale = (target - 1) / (h - 1)
    return np.array([[scale, 0., (w - 1) * (1 - scale) / 2], [0., scale, offset]])


@lru_cache(maxsize=1)
def registered_head(head):
    front, original = images(head)
    rear, local = ear_registration.register(decode(front), decode(original))
    stream = BytesIO()
    Image.fromarray(rear).save(stream, format="PNG")
    return front, stream.getvalue(), local


def decode(content):
    with Image.open(BytesIO(content)) as image:
        return np.asarray(image.convert("RGB"))


@lru_cache(maxsize=1)
def registered_body(body):
    sheet = decode(body)

    def tile(rect, matrix):
        x, y, w, h = rect
        return cv2.warpAffine(sheet[y:y+h, x:x+w], matrix, BODY_SIZE, borderValue=(255, 255, 255))

    front = tile(BODY_FRONT, BODY_ORIGIN)
    original = tile(BODY_BACK, BODY_MATRIX)
    rear, stats = body_registration.register(front, original)
    return front, original, rear, stats


def png(rgb):
    stream = BytesIO()
    Image.fromarray(rgb).save(stream, format="PNG")
    return stream.getvalue()


# 정면 화면의 오른쪽과 후면 화면의 왼쪽이 모델의 +X에 해당한다.
AXES = dict(registeredFront=(CENTER, 1), registeredRear=(REAR_CENTER, -1),
            bodyFront=(BODY_SIZE[0] / 2, 1), bodyRear=(BODY_SIZE[0] / 2 - 1, -1))


def symmetric(data, axis, direction):
    """원화와 상대 깊이에 같은 픽셀 대응을 적용한다. 격자 밖은 배경으로 유지한다."""
    cols = np.arange(data.shape[1])
    source = np.rint(axis + direction * abs(cols - axis)).astype(int)
    valid = (source >= 0) & (source < len(cols))
    result = np.full_like(data, np.nan if data.ndim == 2 else 255)
    result[:, valid] = data[:, source[valid]]
    return result


def axis_errors(files):
    errors = {}
    for key, (axis, direction) in AXES.items():
        rgb = decode(files[key])
        mask = rgb.min(axis=2) < ear_registration.WHITE
        rows = mask[mask.any(axis=1)]
        if not len(rows):
            raise ValueError("대칭 검수용 윤곽이 없습니다.")
        centers = (rows.argmax(1) + rows.shape[1] - 1 - rows[:, ::-1].argmax(1)) / 2
        errors[key] = dict(axisPx=axis, maxPx=float(abs(centers-axis).max()),
                           mismatchPixels=int(np.any(rgb != symmetric(rgb, axis, direction), axis=2).sum()))
    return errors


@lru_cache(maxsize=1)
def expected(head, body):
    front, rear, _ = registered_head(head)
    full, _, back, _ = registered_body(body)
    sheet = decode(body)
    files = dict(registeredFront=front, registeredRear=rear, bodyFront=png(full), bodyRear=png(back))
    for key, mapping in AXES.items():
        files[key] = png(symmetric(decode(files[key]), *mapping))
    with Image.open(BytesIO(head)) as image:
        face = np.asarray(image.convert("RGB"))
    for key, (x, y, w, h) in EXTRA.items():
        source = face if key in FACE_KEYS else sheet
        height = h if key in SIDE_KEYS else (584 if key in FACE_KEYS else 702)
        rgb = cv2.warpAffine(source[y:y+h, x:x+w], extra_matrix(key), (w, height), borderValue=(255, 255, 255))
        stream = BytesIO()
        Image.fromarray(rgb).save(stream, format="PNG")
        files[key] = stream.getvalue()
    return files


def digest(content):
    return hashlib.sha256(content).hexdigest()


def metadata(head, body, files):
    matrices = (FRONT_MATRIX, MATRIX, BODY_ORIGIN, BODY_MATRIX, *(extra_matrix(key) for key in EXTRA))
    return dict(axes={key: list(value) for key, value in AXES.items()}, localBody=registered_body(body)[3], localRear=registered_head(head)[2], headHash=digest(head), bodyHash=digest(body), interpolation="bilinear",
                crops=[list(rect) for rect in (FRONT, BACK, BODY_FRONT, BODY_BACK, *EXTRA.values())],
                transforms=[matrix.tolist() for matrix in matrices],
                inverse=[cv2.invertAffineTransform(matrix).tolist() for matrix in matrices],
                hashes={key: digest(data) for key, data in files.items()})


def prepare(root, head, body):
    """정합 시점에만 새 캐시를 만든다. 기존 캐시와 검수 중인 파일은 덮어쓰지 않는다."""
    directory = root / CACHE
    files = expected(head, body)
    report = check_landmarks(head, files)
    if not report["passed"]:
        raise ValueError("두상 기준점 허용 오차를 초과했습니다.")
    directory.mkdir()
    for key, name in FILES.items():
        (directory / name).write_bytes(files[key])
    (directory / MANIFEST).write_text(json.dumps(metadata(head, body, files), indent=2))


def check_landmarks(head, files):
    return ear_registration.audit(decode(files["registeredFront"]), decode(images(head)[1]),
                                  decode(files[IMAGE_FIELD]))


def audit(root, head, body):
    directory = root / CACHE
    try:
        if directory.is_symlink() or any((directory / name).is_symlink() for name in (*FILES.values(), MANIFEST)):
            raise ValueError("보정 캐시에 링크가 있습니다.")
        manifest = json.loads((directory / MANIFEST).read_text())
        if manifest != metadata(head, body, expected(head, body)):
            raise ValueError("원본 또는 보정 설정이 캐시와 다릅니다.")
        files = {}
        for key, name in FILES.items():
            data = (directory / name).read_bytes()
            if digest(data) != manifest["hashes"][key]:
                raise ValueError(f"보정 시트 해시 불일치 · {name}")
            files[key] = data
        centers = axis_errors(files)
        if any(row["maxPx"] or row["mismatchPixels"] for row in centers.values()):
            raise ValueError("원화 중심축 또는 좌우 대응 불일치")
        landmarks = check_landmarks(head, files)
        if not landmarks["passed"]:
            return dict(verified=False, reason="두상 기준점 오차 초과", landmarks=landmarks), {}
    except (OSError, UnicodeError, json.JSONDecodeError):
        return dict(verified=False, reason="보정 캐시 누락 또는 읽기 오류"), {}
    except ValueError as error:
        return dict(verified=False, reason=str(error)), {}
    def overlap(front, rear):
        def mask(data):
            with Image.open(BytesIO(data)) as image:
                return np.asarray(image).min(axis=2) < 245
        a, b = mask(front), mask(rear)[:, ::-1]
        return float((a & b).sum() / (a | b).sum())
    return dict(verified=True, cache=CACHE, centers=centers, landmarks=landmarks, headIoU=overlap(files["registeredFront"], files[IMAGE_FIELD]),
                bodyIoU=overlap(files["bodyFront"], files["bodyRear"]), **manifest), files


def difference_preview(front, original, corrected):
    """같은 정면을 기준으로 기존 정합본과 국소 보정본의 불일치 픽셀을 표시한다."""
    front = front.min(axis=2) < ear_registration.WHITE
    panels = []
    for image in (original, corrected):
        rear = image[:, ::-1].min(axis=2) < ear_registration.WHITE
        rgb = np.full((*front.shape, 3), 255, np.uint8)
        rgb[front & rear] = (46, 58, 69)
        rgb[front & ~rear] = (241, 85, 38)
        rgb[rear & ~front] = (0, 170, 218)
        panels.append(rgb)
    output = BytesIO()
    Image.fromarray(np.hstack(panels)).save(output, format="PNG")
    return base64.b64encode(output.getvalue()).decode()


def attach(result, root, head, body, vertices, triangles, calibration, preview=False):
    from . import guide_angles, nape_review, rear_depth
    status, files = audit(root, head, body)
    result[FIELD] = status
    if not status["verified"]:
        result[nape_review.FIELD] = dict(unavailable=status["reason"])
        return
    if preview:
        status["differencePreview"] = difference_preview(decode(files["registeredFront"]), decode(images(head)[1]), decode(files[IMAGE_FIELD]))
        status["bodyPreview"] = difference_preview(decode(files["bodyFront"]), registered_body(body)[1], decode(files["bodyRear"]))
        result["registeredSheets"] = {key: base64.b64encode(data).decode() for key, data in files.items()}
    depth = rear_depth.load(root, status)
    status["rearDepthVerified"] = depth is not None
    if preview and depth is not None:
        status["depthPreview"] = base64.b64encode(rear_depth.preview(depth)).decode()
    result[nape_review.FIELD] = nape_review.inspect(vertices, triangles, head, calibration, files[IMAGE_FIELD], depth)
    try:
        result[guide_angles.FIELD] = guide_angles.inspect(vertices, triangles, files, calibration)
    except ValueError as error:
        result[guide_angles.FIELD] = dict(unavailable=str(error))
