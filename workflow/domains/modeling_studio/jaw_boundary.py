"""가람 중립 자세에서 양쪽 볼이 목으로 좁아지는 깊이 변화선을 측정한다."""

import numpy as np
from .appearance import visible_triangle_samples

# 가람 월드 좌표(mm). 귀와 턱끝 외곽을 피해 턱각부터 턱밑까지 독립적으로 탐색한다.
Z_MM = np.arange(0, 39, 2)
TOP_MM = 1492
BOTTOM_MM = 1428
HALF_WINDOW = 3
MIN_DROP = 0.5
MIN_PROMINENCE = 0.2
MAX_STEP_MM = 6
# 두상 측면 칸 안에서 수동으로 짚은 볼 아래 음영 진입부. 모델 추출에는 사용하지 않는다.
REFERENCE = np.array([[200, 391], [205, 397], [210, 411], [215, 414], [220, 421],
                      [225, 422], [230, 432], [235, 435], [240, 438], [245, 440],
                      [250, 442], [255, 446], [260, 449], [265, 451], [270, 453]])
MEAN_LIMIT_MM = 2
PEAK_LIMIT_MM = 4
SYMMETRY_LIMIT_MM = 2


def transition(depth):
    """상하 6mm 구간의 깊이 감소율이 가장 큰 높이. 가림·평탄면·경쟁하는 봉우리는 보류한다."""
    span = HALF_WINDOW * 2
    if not np.isfinite(depth).all():
        return None
    slope = (depth[:-span] - depth[span:]) / span
    peak = int(np.argmax(slope))
    if peak == 0 or peak == len(slope) - 1 or slope[peak] < MIN_DROP:
        return None
    other = slope[np.abs(np.arange(len(slope)) - peak) > span]
    if slope[peak] - other.max() < MIN_PROMINENCE:
        return None
    return TOP_MM - peak - HALF_WINDOW


def extract(vertices, triangles, side):
    """고정 월드 좌표에서 가장 가까운 삼각형의 깊이를 읽는다. 텍스처와 원화는 입력하지 않는다."""
    x, y, z = vertices.T
    projected = np.column_stack((z * 1000, TOP_MM - y * 1000, side * x))
    depths = []
    ids, weights = visible_triangle_samples(projected, triangles, depth_view_list=depths)
    columns = depths[0][:TOP_MM - BOTTOM_MM + 1, Z_MM].T * 1000
    line = [transition(column) for column in columns]
    anchors = []
    for col, height in zip(Z_MM, line):
        if height is None:
            anchors.append(None)
            continue
        row = TOP_MM - height
        face = int(ids[row, col])
        barycentric = weights[row, col]
        point = barycentric @ vertices[triangles[face]]
        anchors.append(dict(triangle=face, barycentric=barycentric.tolist(), worldMm=(point * 1000).tolist()))
    return line, anchors


def continuous(line):
    return None not in line and bool(np.all(np.abs(np.diff(line)) <= MAX_STEP_MM))


def inspect(vertices, triangles, calibration):
    left, negative = extract(vertices, triangles, -1)
    right, positive = extract(vertices, triangles, 1)
    body, head = calibration["bodyFit"], calibration["headFit"]
    unit = body["metresPerPixel"] * 1000
    u = (Z_MM / unit + body["originX"] - head["left"]) / head["scale"]
    v = np.interp(u, *REFERENCE.T)
    target = body["height"] * 1000 - (head["top"] + head["scale"] * v - body["top"]) * unit
    samples = []
    for i, (z, col, row, y, a, b) in enumerate(zip(Z_MM, u, v, target, left, right)):
        samples.append(dict(zMm=int(z), u=float(col), referenceV=float(row), referenceYmm=float(y),
                            negativeXHeightMm=a, positiveXHeightMm=b,
                            negativeAnchor=negative[i], positiveAnchor=positive[i],
                            modelV=None if a is None else float(row + (y - a) / (unit * head["scale"]))))
    errors = [abs(float(y - a)) for y, a in zip(target, left) if a is not None]
    paired = [abs(a - b) for a, b in zip(left, right) if a is not None and b is not None]
    mean = float(np.mean(errors)) if errors else None
    peak = max(errors, default=None)
    symmetry = max(paired, default=None)
    complete = continuous(left) and continuous(right)
    return dict(samples=samples, measured=len(errors), paired=len(paired), continuous=complete,
                maeMm=mean, maxMm=peak, asymmetryMm=symmetry,
                limits=dict(maeMm=MEAN_LIMIT_MM, maxMm=PEAK_LIMIT_MM, asymmetryMm=SYMMETRY_LIMIT_MM),
                passed=complete and mean <= MEAN_LIMIT_MM and peak <= PEAK_LIMIT_MM
                and symmetry <= SYMMETRY_LIMIT_MM)
