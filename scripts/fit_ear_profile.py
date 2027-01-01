"""한쪽 세 시점에서 귀 단면 제어점을 다시 적합한다. 결과를 자동 채택하지 않는다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import binary_erosion, gaussian_filter
from scipy.optimize import minimize

from scripts.review_auricle_fold import MIN_PIXELS, visible
from scripts.review_ear_landmarks import ONE_SIDE_SLOTS
from scripts.review_modeling_iris import fixed_views
from workflow.domains.modeling_studio import (
    depth_contours,
    ear_balance,
    facial_detail,
    geometry,
    head_sequence,
    head_sheet,
    silhouette_guard,
    surface,
    trial_review,
    work_review,
)

REGIONS = ("tragus", "antihelix", "concha")
GRID = (len(ear_balance.DEPTHS), len(ear_balance.HEIGHTS))
COUNT = GRID[0] * GRID[1]


def basis(points, faces, views):
    """외곽 보호 계수는 변위에 선형이므로 한 번 계산해 모든 제어점에 적용한다."""

    x, y, d, weight = ear_balance.control_domain(points)
    total = points.copy()
    total[:, 0] += 0.001 * np.sign(x) * weight
    locked = silhouette_guard.protect(
        points, total, faces, views, margin_px=2, fade_px=5
    )
    shift = (locked[:, 0] - points[:, 0]) * 1000
    return np.stack(
        [
            shift * ear_balance.kernel(d, y, u, h)
            for u in ear_balance.DEPTHS
            for h in ear_balance.HEIGHTS
        ],
        axis=1,
    )


def linearize(points, faces, views, masks, depth, *, spatial=False):
    """이동한 표면과 고정 픽셀 두 방식의 깊이 오차를 각각 선형 근사한다."""
    fields = basis(points, faces, views)
    for slot in ONE_SIDE_SLOTS:
        view = views[slot]
        actual, mask, xyz, ids, weights = visible(
            points, faces, slot, view, anchors=True
        )
        valid = binary_erosion(mask & masks[slot], iterations=2)
        scale, bias = depth_contours.fit_relative_depth(
            depth[slot], actual, valid & (xyz[:, :, 0] < 55)
        )
        ref = depth[slot] * scale + bias
        probe = depth_contours.project(
            np.array([[0.0, 0, 0], [0.001, 0, 0], [0, 0, 0.001]]), slot, view
        )
        dx, dy, dz = probe[1] - probe[0]
        ux, uy, uz = probe[2] - probe[0]
        slopes = []
        for image in (ref, actual):
            gy, gx = np.gradient(gaussian_filter(image, 1))
            slopes.append(
                (
                    (dz - dx * gx - dy * gy).clip(-3, 3),
                    (uz - ux * gx - uy * gy).clip(-3, 3),
                )
            )
        for key in REGIONS:
            center, radius = facial_detail.PATCHES[key]
            use = valid & (np.sum(((xyz - center) / radius) ** 2, axis=2) < 1)
            if use.sum() < MIN_PIXELS:
                continue
            matrix = (fields[ids[use]] * weights[use, :, None]).sum(1)
            error = (actual - ref)[use]
            error -= np.median(error)
            for slope, forward in slopes:
                derivative = matrix * slope[use, None]
                if spatial:
                    depth_field = (abs(fields[ids[use]]) * weights[use, :, None]).sum(1)
                    derivative = np.hstack(
                        [derivative, depth_field * forward[use, None]]
                    )
                yield error, derivative


def objective(values, groups):
    """제어점 크기를 제한하고 오차가 늘어나는 시점에 추가 비용을 부여한다."""
    cost = 0.018 * values @ values
    gradient = 0.036 * values
    for error, matrix in groups:
        residual = error + matrix @ values
        magnitude = np.sqrt(residual * residual + 0.001)
        change = magnitude.mean() - np.sqrt(error * error + 0.001).mean()
        penalty = max(change + 0.04, 0)
        cost += change + 100 * penalty**2
        gradient += (
            (1 + 200 * penalty) * (residual / magnitude) @ matrix / len(residual)
        )
    return cost, gradient


def target_objective(values, groups, prior, target):
    """목표 이하에서는 추가 오차 감소를 요구하지 않으며 기존 해보다 악화되면 비용을 부과한다."""
    step = values - prior
    cost = 0.02 * (step @ step)
    gradient = 0.04 * step
    for error, matrix in groups:
        residual = error + matrix @ values
        magnitude = np.sqrt(residual * residual + 0.001)
        baseline = np.sqrt((error + matrix @ prior) ** 2 + 0.001).mean()
        gap = max(magnitude.mean() - target, 0)
        regression = max(magnitude.mean() - baseline, 0)
        cost += gap**2 + 40 * regression**2
        gradient += (
            (2 * gap + 80 * regression)
            * (residual / magnitude)
            @ matrix
            / len(residual)
        )
    return cost, gradient


def fit(root, *, target=None):
    if target is not None and (not np.isfinite(target) or target <= 0):
        raise ValueError("깊이 목표는 유한한 양수여야 합니다.")
    item = work_review.entries(root)[ear_balance.SOURCE]
    views = fixed_views(root, item)
    blob = work_review.read_asset(root, item, work_review.MODEL)
    archive = root / trial_review.INPUTS / trial_review.DEPTH / head_sheet.ARCHIVE
    if (
        hashlib.sha256(blob).hexdigest() != ear_balance.DIGEST
        or hashlib.sha256(archive.read_bytes()).hexdigest() != head_sequence.DEPTH_HASH
    ):
        raise ValueError("기준 두상과 깊이맵을 확인하세요.")
    points, faces = surface.read_part(
        geometry.parse_binary_model(blob, readonly=True), 0
    )[2:4]
    with np.load(archive) as data:
        groups = list(
            linearize(
                points,
                faces,
                views,
                data[trial_review.MASK],
                data[trial_review.DEPTH],
                spatial=target is not None,
            )
        )
    if not groups:
        raise ValueError("귀의 공통 표본이 부족합니다.")
    seed = (
        np.zeros(COUNT)
        if target is None
        else np.r_[np.array(ear_balance.PROFILE_OFFSETS).ravel(), np.zeros(COUNT)]
    )
    result = minimize(
        objective if target is None else target_objective,
        seed,
        args=(groups,) if target is None else (groups, seed, target),
        jac=True,
        bounds=[(-4, 4)] * COUNT if target is None else [(-5, 5)] * len(seed),
        method="L-BFGS-B",
    )
    if not result.success:
        raise ValueError(result.message)
    return result.x.round(3).reshape(-1, GRID[1])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument(
        "--target",
        type=float,
        nargs="?",
        const=ear_balance.DEPTH_TARGET,
        help="상대 깊이 오차 목표. 지정하면 좌우와 앞뒤 변위를 함께 계산한다.",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            fit(args.project.resolve(), target=args.target).tolist(), allow_nan=False
        )
    )
