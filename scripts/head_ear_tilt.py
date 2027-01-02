"""r27.243의 정면 XY를 고정하고 이륜의 측면 기울기를 조정한다."""

from hashlib import sha256

import numpy as np

from scripts.head_helix_roll import diffuse, fit, helix

SOURCE_HASH = "92f257f7bb0ff67984692217066f101f521e21903ce3e3ceaa0ac4deb213f9f6"
# r27.1 측면에서 외곽의 어두운 선이 밝은 이륜으로 바뀌는 열. 안쪽 경계와 혼동되는 행은 제외한다.
LANDMARKS = (
    (174, 138),
    (177, 136),
    (180, 134),
    (183, 133),
    (186, 131),
    (189, 130),
    (204, 128),
    (207, 129),
    (210, 129),
    (213, 130),
    (216, 130),
    (219, 131),
    (222, 132),
    (225, 134),
    (228, 135),
    (231, 137),
    (234, 138),
    (237, 141),
    (240, 143),
    (243, 146),
    (246, 149),
    (249, 152),
    (252, 156),
    (255, 160),
)


def tilt(points, faces, amount_mm):
    if not 0 < amount_mm <= 6:
        raise ValueError("이륜 기울기 보정량은 0 초과 6 mm 이하로 지정하세요.")
    x, y, z = points.T * 1000
    smooth = fit.smooth
    span = (
        smooth((abs(x) - 69) / 12)
        * smooth((y - 773) / 13)
        * smooth((852 - y) / 10)
        * smooth((-z - 7) / 22)
        * smooth((z + 55) / 10)
    )
    rear = smooth((y - 786) / 31)
    result = points.copy()
    result[:, 2] += amount_mm * 0.001 * span * (0.43 - 1.43 * rear)
    result[:, 2] = diffuse(result, faces, span, 0.24)[:, 2]
    fit.region_transfer.verify(points, result, faces, [])
    return result


def build(data, amount_mm):
    if sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("r27.243 전체 두상 원본을 확인하세요.")
    model, part, _ = helix.prepare(data, 0)
    return helix.encode(model, part, tilt(*part[2:4], amount_mm), 0)


def posterior_edge(projected, faces, rows):
    """투영된 귀 삼각형의 변과 각 가로선의 교점 중 가장 왼쪽을 선택한다."""
    a = projected[faces.ravel(), :2]
    b = projected[np.roll(faces, 1, axis=1).ravel(), :2]
    result = []
    for y in rows:
        hit = (a[:, 1] <= y) != (b[:, 1] <= y)
        if not hit.any():
            raise ValueError("이륜 외곽 교점이 누락됐습니다.")
        start, end = a[hit], b[hit]
        t = (y - start[:, 1]) / (end[:, 1] - start[:, 1])
        result.append(float(np.min(start[:, 0] + t * (end[:, 0] - start[:, 0]))))
    return np.array(result)


def compare(before, after, views):
    from scripts.head_material_review import blink

    origin, axes = blink.ear.review.camera(2, views)
    rows, target = np.array(LANDMARKS).T

    def measure(data):
        _, part, _ = helix.prepare(data, 0)
        points, faces = part[2:4]
        region = faces[(points[faces, 0] < -0.076).all(1)]
        edge = posterior_edge(points * 1000 @ axes.T + origin, region, rows)
        return {"edgePx": edge.tolist(), "maePx": float(abs(edge - target).mean())}

    return {
        "rows": rows.tolist(),
        "referencePx": target.tolist(),
        "before": measure(before),
        "after": measure(after),
    }
