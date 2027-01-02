"""측면 원화의 이주 안쪽 경계를 따라 이개강 하단을 전방으로 확장한다."""

from hashlib import sha256

import numpy as np
from scipy.spatial import cKDTree
from threadpoolctl import threadpool_limits

from scripts.head_ear_posterior import guard_spacing
from scripts.head_helix_roll import fit, helix

SOURCE_HASH = "b4c3d168c4f43104554223c2c46bcb8735d17efbf77ad7ff92cf0a078110d653"
MIRROR = np.array([-1.0, 1.0, 1.0])


def relief(points, depth_mm):
    """이개강이 아래로 갈수록 얼굴 쪽으로 굽어지는 경로를 따라 바닥과 이주의 높이 차를 만든다."""
    if not 0 < depth_mm <= 5:
        raise ValueError("이개강 깊이는 0 초과 5 mm 이하입니다.")
    x, y, z = points.T * 1000
    smooth = fit.smooth
    span = (
        smooth((abs(x) - 62) / 5)
        * smooth((83 - abs(x)) / 6)
        * smooth((y - 799) / 5)
        * smooth((823 - y) / 7)
        * smooth((z + 29) / 7)
        * smooth((-z - 2) / 5)
    )
    edge = -12 + 3 * smooth((811 - y) / 8)
    floor = np.exp(-(((z - edge + 3.4) / 4.6) ** 2))
    lip = np.exp(-(((z - edge - 1.8) / 3.4) ** 2) - ((y - 812) / 8) ** 2)
    base = np.exp(-(((y - 801) / 2.7) ** 2) - ((z + 18) / 6) ** 2)
    target = points.copy()
    target[:, 0] += np.sign(x) * 0.001 * depth_mm * span * (0.5 * lip - floor + base)
    return target


def build(data, depth_mm):
    if sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("이개강 하단은 r27.250 전체 두상에서 조형합니다.")
    model, part, _ = helix.prepare(data, 0)
    points, faces = part[2:4]
    with threadpool_limits(limits=1, user_api="blas"):
        result = guard_spacing(points, relief(points, depth_mm), faces)
    pair = cKDTree(points).query(points * MIRROR)[1]
    result = (result + result[pair] * MIRROR) / 2
    fit.region_transfer.verify(points, result, faces, [])
    return helix.encode(model, part, result, 0)


def landmarks(data):
    """고정 좌표 검사와 별도로 측면에서 보이는 바닥 최저점과 이주 최고점을 추적한다."""
    from scripts.head_ear_fork import section

    _, part, _ = helix.prepare(data, 0)
    samples = np.arange(-25, -4, 0.25)
    rows = []
    for height in (808, 810):
        profile = section(*part[2:4], height, samples)
        split = np.searchsorted(samples, -14)
        floor = int(np.argmin(profile[:split]))
        peak = int(np.argmax(profile[split:])) + split
        rows.append(
            {
                "yMm": height,
                "floorZMm": float(samples[floor]),
                "tragusZMm": float(samples[peak]),
                "differenceMm": float(profile[peak] - profile[floor]),
                "boundary": floor in (0, split - 1)
                or peak in (split, len(samples) - 1),
            }
        )
    return rows
