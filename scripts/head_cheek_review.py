"""정합된 측면 광대의 실제 표면을 정면에 재투영해 두 깊이 추정의 부호를 비교한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import map_coordinates

from scripts import head_profile_fit as fit
from scripts.head_profile_fit import ear, geometry, surface

REPORT = "cheek.json"
BANDS = {"posterior": (263, 278), "middle": (278, 293), "anterior": (293, 308)}
ROWS = slice(211, 248)
VISIBILITY_TOLERANCE = 1.5


def project(side_pixels, aligned):
    """측면 카메라가 보는 왼쪽 볼을 대칭면 너머 정면 오른쪽 화면으로 옮긴다."""
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    world = (side_pixels - origin) @ np.linalg.inv(axes.T)
    world[..., 0] *= -1
    origin, axes = ear.review.camera(ear.review.FRONT, aligned)
    return world @ axes.T + origin


CONTROL_BANDS = {"forehead": slice(100, 145), "cheek": slice(211, 248)}
CONTROL_COLUMNS = slice(255, 296)


def cycle_error(front, side, aligned, region):
    """정면에서 얻은 전후 위치로 측면을 조회하고 대칭 정면의 가로 좌표로 돌아온다."""
    origin, axes = ear.review.camera(ear.review.FRONT, aligned)
    side_origin, side_axes = ear.review.camera(ear.review.SIDE, aligned)
    y, x = np.indices(front.shape, dtype=float)[:, region, CONTROL_COLUMNS]
    screen = np.stack([x, y, front[region, CONTROL_COLUMNS]], axis=-1)
    world = (screen - origin) @ np.linalg.inv(axes.T)
    world[..., 0] *= -1
    u, v, _ = (world @ side_axes.T + side_origin).transpose(2, 0, 1)
    depth = map_coordinates(side, [v, u], order=1, mode="constant", cval=np.nan)
    returned = project(np.stack([u, v, depth], axis=-1), aligned)
    delta = returned[..., 0] - x
    if not np.isfinite(delta).all():
        raise ValueError("왕복 검수에 필요한 깊이가 누락됐습니다.")
    return float(np.abs(delta).mean())


def control(points, faces, aligned, front, side):
    """기준 메시의 행별 절대 위치를 공유하고 원화 두 방향의 상대 깊이만 대입한다."""
    fd, _ = ear.render(points, faces, aligned, ear.review.FRONT)
    sd, _ = ear.render(points, faces, aligned, ear.review.SIDE)

    def anchored(ref, actual, anchor):
        return actual[:, anchor].mean(1, keepdims=True) + fit.DEPTH_SCALE * (
            ref - ref[:, anchor].mean(1, keepdims=True)
        )

    a = anchored(front, fd, fit.FRONT_ANCHOR)
    b = anchored(side, sd, fit.TEMPLE)
    return {
        name: {
            "meshPx": cycle_error(fd, sd, aligned, region),
            "estimatedPx": cycle_error(a, b, aligned, region),
        }
        for name, region in CONTROL_BANDS.items()
    }


def measure(path, aligned, front, side, mask):
    model = geometry.parse_binary_model(
        (path / ear.stage.MODEL).read_bytes(), readonly=True
    )
    (points, faces), *eyes = [surface.read_part(model, i)[2:4] for i in range(3)]
    _, lateral, valid, coords, _ = fit.prominence(
        points, faces, aligned, side, mask, eyes
    )
    depth, visible = ear.render(points, faces, aligned, ear.review.SIDE)
    registered, support = fit.warp.pull(depth, visible, coords)
    pixels = np.stack([coords[1], coords[0], registered], axis=-1)
    u, v, z = project(pixels, aligned).transpose(2, 0, 1)
    depth, visible = ear.render(points, faces, aligned, ear.review.FRONT)
    residual = fit.front_residual(front, depth, visible)
    actual, seen = fit.warp.pull(depth, visible, [v, u])
    forward = map_coordinates(residual, [v, u], order=1)
    common = (
        valid
        & support
        & seen
        & (abs(actual - z) < VISIBILITY_TOLERANCE)
        & np.isfinite(forward)
    )
    rows, cols = fit.FRONT_CHEEK
    # 뒤쪽 광대가 정면의 기존 평가 창을 넘으므로 재투영 검수에서만 관자놀이까지 확장한다.
    cols = slice(cols.start, 311)
    common &= (u >= cols.start) & (u < cols.stop) & (v >= rows.start) & (v < rows.stop)
    return common, lateral, forward


def compare(samples):
    common = np.logical_and.reduce([s[0] for s in samples])
    report = {}
    for name, (left, right) in BANDS.items():
        region = np.zeros_like(common)
        region[ROWS, left:right] = True
        shared = common & region
        records = []
        for _, side, front in samples:
            if not shared.any():
                break
            records.append(
                {
                    "sideSigned": float(side[shared].mean()),
                    "frontSigned": float(front[shared].mean()),
                    "opposedFraction": float((side[shared] * front[shared] < 0).mean()),
                }
            )
        report[name] = {
            "common": int(shared.sum()),
            "total": int(region.sum()),
            "samples": records,
        }
    return report


def run(root, source, before, after, out):
    views, archive, _ = ear.inputs(root, source)
    aligned = ear.cut.aligned_views(views)
    with np.load(archive) as data:
        args = (
            aligned,
            data[f"{ear.DEPTH_KEY}{ear.review.FRONT}"],
            data[f"{ear.DEPTH_KEY}{ear.review.SIDE}"],
            data[f"{ear.cut.MASK_KEY}{ear.review.SIDE}"],
        )
        report = compare([measure(path, *args) for path in (before, after)])
        points, faces = fit.warp.rim.read_skin(before)
        diagnostic = control(points, faces, aligned, args[1], args[2])
    result = {"models": [before.name, after.name], "bands": report, "cycle": diagnostic}
    out.mkdir(exist_ok=False)
    (out / REPORT).write_text(json.dumps(result, indent=2, allow_nan=False))
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "source", "before", "after", "out"):
        parser.add_argument(arg, type=Path)
    run(**vars(parser.parse_args()))
