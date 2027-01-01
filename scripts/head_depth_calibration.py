"""r27.1의 두개골로 깊이 척도를 추정하고 제외한 이마와 광대의 왕복 오차를 기록한다."""

import argparse
import json
from pathlib import Path

import numpy as np

from scripts import head_cheek_review as check
from scripts import head_profile_fit as fit
from scripts.head_profile_fit import ear

REPORT = "depth-calibration.json"
CROWN = slice(75, 100)
FOREHEAD = slice(100, 145)
COMBINED = slice(75, 145)
FIT_ROWS = {"crown": CROWN, "forehead": FOREHEAD, "combined": COMBINED}
PROBES = {"crown": CROWN, **check.CONTROL_BANDS}
BROW_COLUMNS = slice(262, 307)
PEAK_COLUMNS = slice(170, 251)
SILHOUETTE_ROWS = slice(40, 100)


def relative_fit(ref, actual, anchor, columns, rows):
    """기준 메시의 행별 위치를 고정한 상태로 방향별 배율만 추정한다."""
    center = actual[:, anchor].mean(1, keepdims=True)
    relative = ref - ref[:, anchor].mean(1, keepdims=True)
    a = relative[rows, columns]
    b = (actual - center)[rows, columns]
    energy = float((a * a).sum())
    if not np.isfinite(energy) or energy < 1e-10:
        raise ValueError("척도를 정할 깊이 변화가 부족합니다.")
    gain = float((a * b).sum() / energy)
    if not np.isfinite(gain) or gain <= 0:
        raise ValueError("깊이 방향 또는 유효 영역을 확인하세요.")
    return center + gain * relative, gain


def outline_fit(ref, mask, origin, scale):
    """귀와 코가 없는 두개골 상단의 최대 깊이를 직교 원화의 외곽과 대응한다."""
    patch = ref[SILHOUETTE_ROWS, PEAK_COLUMNS]
    silhouettes = mask[SILHOUETTE_ROWS]
    if not silhouettes.any(1).all() or not np.isfinite(patch).any(1).all():
        raise ValueError("두개골 상단 원화가 누락됐습니다.")
    peak = np.nanmax(patch, axis=1)
    if np.ptp(peak) < 1e-6 or scale <= 0:
        raise ValueError("두개골 깊이 또는 배율을 확인하세요.")
    edge = silhouettes.shape[1] - 1 - silhouettes[:, ::-1].argmax(1)
    gain, offset = np.polyfit(peak, (edge - origin) / scale, 1)
    if gain <= 0:
        raise ValueError("실루엣과 깊이 방향을 확인하세요.")
    return ref * gain + offset, [float(gain), float(offset)]


def evaluate(front, side, aligned):
    return {
        name: check.cycle_error(front, side, aligned, rows)
        for name, rows in PROBES.items()
    }


def benchmark(points, faces, aligned, front, side, front_mask, side_mask):
    fd, _ = ear.render(points, faces, aligned, ear.review.FRONT)
    sd, _ = ear.render(points, faces, aligned, ear.review.SIDE)
    result = {"meshPx": evaluate(fd, sd, aligned)}
    for name, rows in FIT_ROWS.items():
        a, f = relative_fit(front, fd, fit.FRONT_ANCHOR, check.CONTROL_COLUMNS, rows)
        b, s = relative_fit(side, sd, fit.TEMPLE, BROW_COLUMNS, rows)
        result[name] = {"gain": [f, s], "cyclePx": evaluate(a, b, aligned)}
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    a, f = outline_fit(front, side_mask, origin[0], axes[0, 2])
    origin, axes = ear.review.camera(ear.review.FRONT, aligned)
    b, s = outline_fit(side, front_mask, origin[0], axes[0, 0])
    result["outline"] = {"affine": [f, s], "cyclePx": evaluate(a, b, aligned)}
    return result


def run(root, source, candidate, out):
    views, archive, _ = ear.inputs(root, source)
    slots = (ear.review.FRONT, ear.review.SIDE)
    with np.load(archive) as data:
        fields = [
            data[f"{key}{slot}"]
            for key in (ear.DEPTH_KEY, ear.cut.MASK_KEY)
            for slot in slots
        ]
        result = benchmark(
            *fit.warp.rim.read_skin(candidate), ear.cut.aligned_views(views), *fields
        )
    payload = json.dumps(result, indent=2, allow_nan=False)
    out.mkdir(exist_ok=False)
    (out / REPORT).write_text(payload)
    print(payload)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "source", "candidate", "out"):
        parser.add_argument(arg, type=Path)
    run(**vars(parser.parse_args()))
