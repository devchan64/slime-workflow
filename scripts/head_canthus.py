"""정면 내안각의 끝점과 5px 구간의 접합각을 맞춘다."""

import numpy as np

from scripts import head_eye_balance as balance
from workflow.domains.modeling_studio import eye_opening as eye


def measure(mask, index):
    """양 눈 모두 코 쪽을 오른쪽으로 정규화하고 영상 아래쪽을 양수로 쓴다."""
    if index % 2:
        mask = mask[:, ::-1]
    columns = np.flatnonzero(mask.any(axis=0))
    if not columns.size or columns[-1] < 5 * eye.ZOOM:
        raise ValueError("내안각이 보이는 눈 마스크가 필요합니다.")
    x = columns[-1]
    y = np.where(mask[:, x])[0].mean()
    distance = 5 * eye.ZOOM
    rows = np.flatnonzero(mask[:, x - distance])
    if not rows.size:
        raise ValueError("눈앞머리 단면이 비었습니다.")
    angle = np.arctan2(y - rows[0], distance) + np.arctan2(rows[-1] - y, distance)
    return np.array([x / eye.ZOOM, y / eye.ZOOM, np.degrees(angle)])


def deform(p, c):
    x, y, z = p.T * 1000
    h = abs(x)
    drop, reach, slope, spread, width = c
    u = y - 825
    w = np.exp(-(((h - 19.8) / width) ** 2) - (u / 4) ** 2) * balance.fit.smooth(
        (z - 50) / 10
    )
    w *= (
        balance.fit.smooth((32 - h) / 4)
        * balance.fit.smooth((h - 10) / 4)
        * balance.fit.smooth((13 - abs(u)) / 4)
    )
    w *= balance.fit.smooth((1.4 - u) / 2.0)
    q = p.copy()
    q[:, 1] -= w * (drop + spread * u) * 0.001
    q[:, 0] += (
        np.sign(x)
        * w
        * (-reach + slope * u - 0.35 * np.exp(-(((u + 0.4) / 1.1) ** 2)))
        * 0.001
    )
    q[:, 1] += (
        0.00055
        * np.exp(-(((h - 23.1) / 2.3) ** 2) - ((y - 822) / 2.4) ** 2)
        * balance.fit.smooth((z - 50) / 10)
        * balance.fit.smooth((825 - y) / 2)
    )
    return q


def indentation(mask, index):
    """끝점 위 4px에서 코 쪽 윤곽이 안쪽으로 들어갔다 나오는 최대 폭을 잰다."""
    if index % 2:
        mask = mask[:, ::-1]
    tip = int(measure(mask, 0)[1] * eye.ZOOM)
    rows = mask[max(0, tip - 4 * eye.ZOOM) : tip + 1]
    if not rows.any(axis=1).all():
        raise ValueError("눈앞머리 위쪽 경계가 끊겼습니다.")
    x = rows.shape[1] - 1 - np.argmax(rows[:, ::-1], axis=1)
    return float(np.max(np.maximum.accumulate(x) - x) / eye.ZOOM)


def inspect(blob, views):
    from scripts.head_corner_review import face_motion_review, geometry

    model = geometry.parse_binary_model(blob, readonly=True)
    posed, _ = face_motion_review.pose(model, np.zeros(8))
    parts = [posed[i] for i in eye.PARTS]
    rows = []
    for i in range(2):
        mask = eye.exposure(parts, i, views)
        ref = eye.reference(i)
        rows.append(
            {
                "target": measure(ref, i).tolist(),
                "actual": measure(mask, i).tolist(),
                "indentPx": indentation(mask, i),
                "cornerIoU": eye.inner_corner_iou(mask, ref, i),
            }
        )
    return rows


SOURCE_HASH = "c0cb873a3b2cfa2e62f0e2607d7b99f82a21136a635a6d576dc06089c6c3f90a"


def build(data, drop_mm):
    """r27.261의 내안각 피부만 대칭 이동하고 폐안 종점은 고정한다."""
    from hashlib import sha256

    from scripts.head_lower_arc import apply_lid_edit

    if sha256(data).hexdigest() != SOURCE_HASH or not 0.5 <= drop_mm <= 1.5:
        raise ValueError("r27.261 원본과 내안각 하강량을 확인하세요.")
    return apply_lid_edit(data, lambda p: deform(p, (drop_mm, 0.42, 0.05, 0.25, 2.0)))
