"""r27.221의 눈꺼풀 바깥 면에 볼륨을 더한다."""

import argparse
import hashlib
from pathlib import Path

import numpy as np

from scripts.head_lid_seal import (
    BACK,
    LID_END,
    LID_START,
    MODEL,
    ROWS,
    WIDTH,
    clearance,
    display_glb,
    fit,
    geometry,
    surface,
    topology,
    update,
)


def shape(p, upper_mm, lower_mm, brow_mm):
    """눈꺼풀 앞 16열의 양끝을 유지하고 눈썹 아래는 넓게 완화한다."""
    if not (0 <= upper_mm <= 0.4 and 0 <= lower_mm <= 0.35 and -3 <= brow_mm <= 0):
        raise ValueError("눈꺼풀 또는 눈썹의 조정 범위를 확인하세요.")
    q = p.copy()
    x, y, z = (p * 1000).T
    s = fit.smooth
    w = (
        s((abs(x) - 6) / 13)
        * s((61 - abs(x)) / 12)
        * s((z - 46) / 17)
        * s((y - 840) / 14)
        * s((880 - y) / 20)
    )
    q[:, 2] += brow_mm * 0.001 * w
    a = q[LID_START:LID_END].reshape(2, ROWS, WIDTH, 3)[:, :BACK]
    top = a[:, -1, :, 1] > 0.830
    taper = s((abs(a[:, -1, :, 1] * 1000 - 830) - 1) / 5)
    u = np.arange(1, BACK + 1) / BACK
    a[:, :, :, 2] += (
        0.001
        * (taper * np.where(top, upper_mm, lower_mm))[:, None, :]
        * (4 * u * (1 - u))[None, :, None]
    )
    return q


SOURCE_HASH = "3cf36f387cd696cb39aa16d05e112689ff25cc4a5b0933aa6a724a6f4a00640e"


def crease(points, depth_mm):
    """r27.1 정면 주름의 아홉 표본에 맞춘 좌우 대칭 경로다. 눈꺼풀 접촉선은 고정한다."""
    if not 0 <= depth_mm <= 1.5:
        raise ValueError("주름 깊이는 0~1.5mm로 지정하세요.")
    x, y, z = (points * 1000).T
    h = abs(x)
    distance = y - (843.6 - 0.019 * (h - 38.5) ** 2)
    s = fit.smooth
    weight = (
        s((h - 19) / 9)
        * s((56 - h) / 9)
        * s((z - 54) / 12)
        * s((6 - abs(distance)) / 2)
    )
    q = points.copy()
    radius = np.sqrt((h - 34.5) ** 2 + (y - 829.8) ** 2 + (z - 49.4) ** 2)
    weight *= s((radius - 19.6) / 2.5)
    q[:, 2] -= depth_mm * 0.001 * weight * np.exp(-((distance / 1.45) ** 2))
    layers = q[LID_START:LID_END].reshape(2, ROWS, WIDTH, 3)
    original = points[LID_START:LID_END].reshape(layers.shape)
    fade = np.r_[np.linspace(1, 0, BACK), np.linspace(0, 1, ROWS - BACK)]
    layers[:] = original + (layers - original) * fade[None, :, None, None]
    return q


def build(data, upper_mm, lower_mm, brow_mm, crease_mm=0):
    if hashlib.sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("r27.221 원본이 필요합니다.")
    model = geometry.parse_binary_model(data)
    part = surface.read_part(model, 0)
    _, prim, p, f, _ = part
    q = crease(shape(p, upper_mm, lower_mm, brow_mm), crease_mm)
    fit.region_transfer.verify(p, q, f, [])
    surface.write_part(model, part, q, f)
    for i, target in enumerate(prim[display_glb.TARGETS]):
        delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        posed = q + delta
        if i < 2:
            start = LID_START + i * ROWS * WIDTH
            section = slice(start, start + ROWS * WIDTH)
            posed[section] = p[section] + delta[section]
        fit.region_transfer.verify(p + delta, posed, f, [])
        update(model, target, q, f, posed)
    blob = display_glb.compact_model(model)
    saved = geometry.parse_binary_model(blob, readonly=True)
    clearance(saved)
    if topology.self_intersections(*surface.read_part(saved, 0)[2:4])["count"]:
        raise ValueError("눈꺼풀 조형 후 자기 교차가 발생했습니다.")
    return blob


# r27.1 정면 원화의 화면 왼쪽 윗눈꺼풀 주름 중심, 단위 px.
CREASE_SAMPLES = np.array(
    [
        (128, 172),
        (133, 170),
        (138, 169),
        (143, 168),
        (148, 168),
        (153, 168),
        (158, 169),
        (163, 171),
        (168, 174),
    ]
)


def crease_report(reference, rendered):
    """동일한 정면 조명에서 주름 주변 6행의 녹색 채널만 비교한다. 형상 등급으로 쓰지 않는다."""
    x, y = CREASE_SAMPLES.T
    rows = y[:, None] + np.arange(-2, 4)

    def sample(image):
        if image.shape != (414, 414, 3):
            raise ValueError("정면 414px RGB 한 장이 필요합니다.")
        return image[rows, x[:, None], 1].astype(float)

    target = sample(reference)
    actual = sample(rendered)
    return {
        "greenMae": float(np.abs(actual - target).mean()),
        "darkestRowMaePx": float(np.abs(actual.argmin(1) - target.argmin(1)).mean()),
        "contrast": float((actual[:, 5] - actual[:, 2]).mean()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--upper", type=float, default=0.35)
    parser.add_argument("--lower", type=float, default=0.28)
    parser.add_argument("--brow", type=float, default=-1.8)
    parser.add_argument("--crease", type=float, default=0)
    args = parser.parse_args()
    blob = build(
        (args.source / MODEL).read_bytes(),
        args.upper,
        args.lower,
        args.brow,
        args.crease,
    )
    args.out.mkdir()
    (args.out / MODEL).write_bytes(blob)
