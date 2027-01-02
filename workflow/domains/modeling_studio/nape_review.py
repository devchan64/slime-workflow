"""가람 두상 시트의 후면·측면에 고정한 후두부와 목의 관찰값. 골격 치수나 합격 판정은 아니다."""

from io import BytesIO

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter1d

from . import appearance, head_silhouette, head_registration, rear_depth

FIELD = "napeReview"
JOIN = slice(380, 440)
INNER = slice(402, 427)
NECK = slice(440, 527)
VISIBLE = slice(494, 527)
MINIMUM = slice(445, 515)
BANDS = (380, 400, 420, 440, 460, 480, 500, 520)
RADII = np.arange(36, 62)
DEPTH_TOP_MM = 1580
DEPTH_CENTER = 200
WHITE = 245
NECK_EDGE_START = 447
NECK_EDGE_END = 540
TRACK_RADIUS = 3


def outline(mask):
    if not mask[JOIN.start:NECK.stop].any(axis=1).all():
        raise ValueError("목까지 이어지는 외곽선이 없습니다.")
    return np.column_stack((mask.argmax(axis=1), mask.shape[1] - 1 - mask[:, ::-1].argmax(axis=1)))


def width(edges):
    return edges[:, 1] - edges[:, 0]


def compare(target, actual, rows, unit):
    expected = target[rows] * unit
    measured = actual[rows] * unit
    error = abs(measured - expected)
    return dict(rows=[rows.start, rows.stop - 1], referenceMm=float(expected.mean()),
                modelMm=float(measured.mean()), maeMm=float(error.mean()),
                maxMm=float(error.max()), peakRow=int(rows.start + error.argmax()))


def minimum(values, unit, top):
    # 픽셀 양자화로 같은 폭이 반복되면 최솟값이 처음 나타나는 높이를 기록한다.
    row = int(MINIMUM.start + values[MINIMUM].argmin())
    return dict(row=row, widthMm=float(values[row] * unit), heightMm=float(top - row * unit))


def contraction(values, start, end):
    initial = values[start:start + 5].mean()
    final = values[end:end + 5].mean()
    return float(100 * (initial - final) / initial)


def reference_edges(rear):
    blue = rear[INNER, :, 2]
    left = 115 + blue[:, 115:145].argmin(axis=1)
    right = 298 + blue[:, 298:327].argmin(axis=1)
    return left, right


def contour_guides(rear, back, depth):
    """원화의 목 경계에서 시작하는 등깊이선을 표시한다. 이 표시용 경로는 검수 오차에 포함하지 않는다."""
    contours = []
    for side, edge in enumerate(reference_edges(rear)):
        # 외곽이 안쪽 선보다 어두워지는 합류부에서 다른 선으로 건너뛰지 않도록 추적 폭을 제한한다.
        samples = edge.tolist()
        for row in range(INNER.stop, NECK_EDGE_START):
            start = samples[-1] - TRACK_RADIUS
            strip = rear[row, start:start + 2 * TRACK_RADIUS + 1, 2]
            samples.append(start + int(strip.argmin()))
        samples.extend(back[NECK_EDGE_START:NECK_EDGE_END + 1, side].tolist())
        smooth = gaussian_filter1d(np.asarray(samples, dtype=float), 1.4)
        x, y = int(edge[0]), INNER.start
        extension = rear_depth.trace(depth, x, y, head_registration.REAR_CENTER)
        smooth[0] = x
        observed = [[round(float(x), 2), INNER.start + i] for i, x in enumerate(smooth)]
        contours.append(dict(observed=observed, extension=extension,
                             depthLevel=float(depth[y, x]) if extension else None))
    return contours


def inner_boundary(vertices, triangles, rear, center, unit, top):
    """원화 안쪽 선과 후면 깊이 급변점의 간격을 비교한다. 표본 누락은 수치로 대체하지 않는다."""
    left, right = reference_edges(rear)
    rows = np.arange(INNER.start, INNER.stop)
    points = vertices * 1000
    projected = np.column_stack((DEPTH_CENTER - points[:, 0], DEPTH_TOP_MM - points[:, 1], -points[:, 2]))
    indices, weights = appearance.visible_triangle_samples(projected, triangles)
    distances = []
    for sign in (-1, 1):
        samples = np.ix_(np.rint(DEPTH_TOP_MM - top + rows * unit).astype(int), DEPTH_CENTER + sign * RADII)
        faces = indices[samples]
        if (faces < 0).any():
            return None
        depth = (projected[triangles[faces], 2] * weights[samples]).sum(axis=2)
        gradient = -np.diff(gaussian_filter1d(depth, 1, axis=1), axis=1)
        peak = gradient.argmax(axis=1)
        if ((peak == 0) | (peak == gradient.shape[1] - 1) | (gradient.max(axis=1) <= 0)).any():
            return None
        distances.append(RADII[peak] + .5)
    target = (right - left) * unit
    actual = distances[0] + distances[1]
    result = compare(target, actual, slice(0, len(rows)), 1)
    result.update(rows=[INNER.start, INNER.stop - 1], peakRow=result["peakRow"] + INNER.start,
                  referenceLines=[left.tolist(), right.tolist()],
                  modelLines=[(center - distances[0] / unit).tolist(), (center + distances[1] / unit).tolist()])
    return result


def inspect(vertices, triangles, content, calibration, registered_rear, depth=None):
    with Image.open(BytesIO(content)) as image:
        sheet = np.asarray(image.convert("RGB"))
    body, head = calibration["bodyFit"], calibration["headFit"]
    unit = body["metresPerPixel"] * head["scale"] * 1000
    top = body["height"] * 1000 + (body["top"] - head["top"]) * body["metresPerPixel"] * 1000
    origin = (body["originX"] - head["left"]) / head["scale"]

    def tile(crop):
        x, y, w, h = crop
        return sheet[y:y+h, x:x+w]

    def projected(points, shape):
        mask = head_silhouette.project_mask(points, triangles, shape, calibration)
        pad = head_silhouette.PADDING
        return outline(mask[pad:-pad]) - pad

    with Image.open(BytesIO(registered_rear)) as registered:
        rear = np.asarray(registered)
    try:
        back = outline(rear.min(axis=2) < WHITE)
        side_tile = tile(calibration["crop"])
        side = outline(side_tile.min(axis=2) < WHITE)
        turned = vertices.copy()
        turned[:, 2] = -vertices[:, 0]
        model = projected(turned, rear.shape[:2])
        profile = projected(vertices, side_tile.shape[:2])
    except ValueError as error:
        return dict(unavailable=str(error))
    center = head_registration.REAR_CENTER
    target, actual = width(back), width(model)
    bands = [dict(rows=[a, b], referencePct=contraction(target, a, b), modelPct=contraction(actual, a, b))
             for a, b in zip(BANDS, BANDS[1:])]
    return dict(center=center, contours=contour_guides(rear, back, depth), rearOutline=compare(target, actual, JOIN, unit),
                innerBoundary=inner_boundary(vertices, triangles, rear, center, unit, top),
                minimum=dict(reference=minimum(target, unit, top), model=minimum(actual, unit, top)),
                nape=compare(origin - side[:, 0], origin - profile[:, 0], NECK, unit),
                thickness=compare(width(side), width(profile), VISIBLE, unit), contraction=bands)
