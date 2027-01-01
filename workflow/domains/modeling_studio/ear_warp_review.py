"""두상 원화의 반대편 귀 깊이맵을 정면 외곽 기준으로 읽는다. 파일을 쓰지 않는다."""

import hashlib
import json

import numpy as np

from . import contour_warp as warp
from . import depth_contours as dc
from . import trial_review as trial

FRONT = 0
BACK = 4
SEARCH = (155, 285)
WIDTH = "widthPx"
WINDOW = "searchRows"
DEFAULT_WIDTH = 18
PROJECT = "project"
INCLUDE = "includeGrid"


def projection(slot, views):
    xy = dc.project(np.array([[0.0, 0.0, 0.0], [0.001, 0.0, 0.0]]), slot, views[slot])
    return xy[0, :2], abs(xy[1, 0] - xy[0, 0])


def calculate(masks, depth, views, window, width):
    front = warp.exposed_outline(masks[FRONT], *window)
    back = warp.exposed_outline(masks[BACK, :, ::-1], *window)
    a, fa = projection(FRONT, views)
    b, fb = projection(BACK, views)
    scale = fb / fa
    grid, jac = warp.inverse_strip(front, back, width, scale)
    rear = np.where(masks[BACK], depth[BACK], np.nan)[:, ::-1]
    values = warp.sample_depth(rear, grid)
    max_x = rear.shape[1] - 1
    grid[:, :, 0] = max_x - grid[:, :, 0]
    baseline_y = (front[:, 1] - a[1]) * scale + b[1]
    baseline_x = (front[:, 0] - a[0]) * (-scale) + b[0]
    valid = (baseline_y >= back[0, 1]) & (baseline_y <= back[-1, 1])
    raw = (
        abs(max_x - np.interp(baseline_y, back[:, 1], back[:, 0]) - baseline_x) / scale
    )
    test, residual = warp.held_out(front, back, scale)
    valid &= test
    if not valid.any():
        raise ValueError("겹치는 검증 행이 없습니다.")
    holdout = residual[valid]
    summary = {
        "frontRows": front[[0, -1], 1].astype(int).tolist(),
        "rearRows": back[[0, -1], 1].astype(int).tolist(),
        "cameraOnlyMaePx": float(raw[valid].mean()),
        "cameraRows": int(valid.sum()),
        "heldOutMaePx": float(holdout.mean()),
        "heldOutMaxPx": float(holdout.max()),
        "heldOutRows": len(holdout),
        "minJacobian": float(jac.min()),
        "maxJacobian": float(jac.max()),
        "validSamples": int(np.isfinite(values).sum()),
        "samples": int(values.size),
        "scale": float(scale),
    }
    return summary, front, grid, values


def run(root, request):
    width = request.get(WIDTH, DEFAULT_WIDTH)
    window = request.get(WINDOW, list(SEARCH))
    include = request.get(INCLUDE, False)
    if (
        type(include) is not bool
        or not isinstance(window, list)
        or len(window) != 2
        or any(type(v) is not int for v in window)
    ):
        raise ValueError("탐색 행과 좌표 반환 옵션을 확인하세요.")
    paths = [root / trial.INPUTS]
    paths.append(paths[0] / trial.DEPTH)
    archive = paths[1] / trial.head_sheet.ARCHIVE
    cameras = paths[0] / trial.VIEWS
    if (
        any(p.is_symlink() for p in [*paths, archive, cameras])
        or not archive.is_file()
        or not cameras.is_file()
    ):
        raise ValueError("프로젝트 내부 두상 깊이맵과 시점이 필요합니다.")
    views = json.loads(cameras.read_text())
    with np.load(archive, allow_pickle=False) as data:
        masks = data[trial.MASK].astype(bool)
        depth = data[trial.DEPTH]
    if (
        masks.shape != depth.shape
        or masks.ndim != 3
        or len(masks) != 8
        or [v[trial.SLOT] for v in views] != list(range(8))
    ):
        raise ValueError("8방향 깊이맵을 확인하세요.")
    summary, front, grid, _ = calculate(masks, depth, views, window, width)
    result = {
        "project": request[PROJECT],
        "depthHash": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "summary": summary,
    }
    if include:
        result.update(frontXY=front.tolist(), rearXY=grid.tolist())
    return result
