"""고정 정면·후면·측면을 먼저 검사하고 사선마다 독립적인 직교 투영 방향을 찾는다."""
import cv2
import numpy as np

from .head_registration import CENTER, REAR_CENTER
from .contract import SILHOUETTE_TARGET_IOU

FIELD = "guideAngles"
HEAD = "head"
BODY = "body"
FIELDS = {
    HEAD: ("registeredFront", "registeredRear", "sideFace", "frontQuarterFace", "rearQuarterFace"),
    BODY: ("bodyFront", "bodyRear", "sideBody", "frontQuarterBody", "rearQuarterBody"),
}
FIXED = (0, 180, 90)
HEAD_STOP = 440
PAD = 128
MAX_SHIFT = 35
NEAR_IOU = .002
COARSE = 5
FINE = .5


def scanlines(vertices, triangles, unit, top, height):
    """수평 회전에 공통인 각 삼각형과 픽셀 행의 교차 선분을 한번만 계산한다."""
    points = vertices / unit
    y = (top - points[:, 1])[triangles]
    start = np.maximum(0, np.ceil(y.min(axis=1)).astype(int))
    stop = np.minimum(height, np.ceil(y.max(axis=1)).astype(int))
    counts = np.maximum(0, stop - start)
    if counts.sum() > 3000000:
        raise ValueError("투영할 단면 표본이 너무 많습니다.")
    ids = np.repeat(np.arange(len(counts)), counts)
    rows = np.repeat(start - counts.cumsum() + counts, counts) + np.arange(len(ids))
    first = y[ids]
    last = np.roll(first, 1, axis=1)
    i, j = np.nonzero((first <= rows[:, None]) != (last <= rows[:, None]))
    ratio = (rows[i] - first[i, j]) / (last[i, j] - first[i, j])
    faces = triangles[ids[i]]
    a = points[faces[np.arange(len(i)), j]]
    b = points[faces[np.arange(len(i)), j - 1]]
    ends = a + (b - a) * ratio[:, None]
    return rows, ends[:, 0].copy(), ends[:, 2].copy()


def project(lines, angle, origin, shape):
    rows, x, z = lines
    rad = np.deg2rad(angle)
    ends = np.ceil(origin + x * np.cos(rad) + z * np.sin(rad)).astype(int).reshape(-1, 2)
    h, w = shape
    if not len(ends) or ends.min() < 0 or ends.max() >= w:
        raise ValueError("모델이 보정 시트의 투영 범위를 벗어났습니다.")
    left, right = ends.T
    base = rows * w
    delta = np.bincount(base + np.minimum(left, right), minlength=h*w)
    delta -= np.bincount(base + np.maximum(left, right), minlength=h*w)
    return delta.reshape(shape).cumsum(axis=1, dtype=np.int32) > 0


def score(mask, target, shift):
    """사선만 좌우 평행 이동을 허용한다. 배율·높이와 전후측면 원점은 고정한다."""
    if shift:
        cropped = target[:, shift:-shift]
        overlaps = cv2.matchTemplate(mask.astype(np.float32), cropped.astype(np.float32), cv2.TM_CCORR)
        offset = int(overlaps.argmax()) - shift
    else:
        offset = 0
    overlap = np.count_nonzero(mask & np.roll(target, offset, axis=1))
    union = np.count_nonzero(mask) + np.count_nonzero(target) - overlap
    return float(overlap / union) if union else 0., offset


def search(evaluate, low):
    samples = {}
    def sample(angle):
        if angle not in samples:
            samples[angle] = evaluate(angle)
    for angle in range(low, low + 91, COARSE):
        sample(float(angle))
    peak = max(samples, key=lambda a: samples[a][0])
    for angle in np.arange(max(low, peak-COARSE), min(low+90, peak+COARSE)+FINE, FINE):
        sample(float(angle))
    best = max(samples, key=lambda a: samples[a][0])
    iou, offset = samples[best]
    near = [a for a, (value, _) in samples.items() if value >= iou - NEAR_IOU]
    return dict(angle=best, iou=iou, offsetPx=offset, nearDegrees=[min(near), max(near)],
                uncertain=bool(max(near)-min(near) >= COARSE or best in (low, low+90) or abs(offset) == MAX_SHIFT))


def inspect(vertices, triangles, files, calibration):
    body, head = calibration["bodyFit"], calibration["headFit"]
    result = dict(threshold=SILHOUETTE_TARGET_IOU, stepDegrees=FINE, nearIoU=NEAR_IOU, fixed={}, estimates={}, ready={})
    projections = {}
    for group, keys in FIELDS.items():
        face = group == HEAD
        unit = body["metresPerPixel"] * (head["scale"] if face else 1)
        top = (body["height"] / body["metresPerPixel"] + body["top"] - head["top"]) / head["scale"] if face else body["height"] / unit
        height = HEAD_STOP if face else 702
        lines = scanlines(vertices, triangles, unit, top, height)
        for index, key in enumerate(keys):
            image = cv2.imdecode(np.frombuffer(files[key], np.uint8), cv2.IMREAD_COLOR)
            first = body["top"] if not face and index == 2 else 0
            mask = image[first:first+height].min(axis=2) < 245
            if not mask.any():
                raise ValueError("보정 시트에 실루엣이 없습니다.")
            target = np.pad(mask, ((0, 0), (PAD, PAD)))
            origin = mask.shape[1] / 2
            if index == 2:
                origin = (body["originX"] - head["left"]) / head["scale"] if face else body["originX"] - 1000
            elif not face and index == 1:
                # 반전된 후면의 원점은 폭-1에서 정면 원점을 뺀 위치다.
                origin = mask.shape[1] - 1 - origin
            elif face and index < 2:
                origin = CENTER if index == 0 else REAR_CENTER
            projections[key] = (lines, origin + PAD, target)
            if index < len(FIXED):
                model = project(lines, FIXED[index], origin + PAD, target.shape)
                result["fixed"][key] = score(model, target, 0)[0]
        result["ready"][group] = all(result["fixed"][k] >= SILHOUETTE_TARGET_IOU for k in keys[:3])
    for group, keys in FIELDS.items():
        for key, low in zip(keys[3:], (0, 90)):
            lines, origin, target = projections[key]
            def evaluate(angle):
                return score(project(lines, angle, origin, target.shape), target, MAX_SHIFT)
            estimate = search(evaluate, low)
            estimate.update(provisional=not result["ready"][group])
            result["estimates"][key] = estimate
    return result
