"""귀의 원래 표면 표본을 같은 삼각형의 같은 무게중심 좌표로 추적한다."""

import numpy as np
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree

DEPTH_EPS_MM = 1e-4
BARY_EPS = 1e-8


def occluded(samples, projected, faces):
    """픽셀 반올림 없이 이동한 점보다 앞에 다른 면이 있는지 직교 투영에서 검사한다."""
    hidden = np.zeros(len(samples), dtype=bool)
    if not len(samples):
        return hidden
    xy = samples[:, :2]
    triangles = projected[faces]
    lo = triangles[:, :, :2].min(axis=1)
    hi = triangles[:, :, :2].max(axis=1)
    near = ((hi >= xy.min(axis=0)) & (lo <= xy.max(axis=0))).all(axis=1)
    if not near.any():
        return hidden
    center = (lo[near] + hi[near]) / 2
    radius = (hi[near] - lo[near]).max(axis=1) / 2 + BARY_EPS
    groups = cKDTree(xy).query_ball_point(center, radius, p=np.inf)
    ids = np.concatenate(groups).astype(int)
    if not len(ids):
        return hidden
    rows = np.repeat(np.flatnonzero(near), [len(g) for g in groups])
    a, b, c = triangles[rows].transpose(1, 0, 2)
    ab, ac, ap = b - a, c - a, samples[ids] - a

    def cross(u, v):
        return u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]

    det = cross(ab, ac)
    det[abs(det) < 1e-12] = np.nan
    u, v = cross(ap, ac) / det, cross(ab, ap) / det
    inside = (u >= -BARY_EPS) & (v >= -BARY_EPS) & (u + v <= 1 + BARY_EPS)
    nearer = u * ab[:, 2] + v * ac[:, 2] - ap[:, 2] > DEPTH_EPS_MM
    hidden[ids[inside & nearer]] = True
    return hidden


def sample_target(samples, projected, faces, ref, valid):
    hidden = occluded(samples, projected, faces)
    coords = samples[:, 1::-1].T
    supported = (
        map_coordinates(valid.astype(float), coords, order=1, mode="constant", cval=0)
        >= 1 - 1e-9
    )
    target = map_coordinates(
        ref.astype(float), coords, order=1, mode="constant", cval=np.nan
    )
    usable = supported & ~hidden & np.isfinite(target)
    return hidden, usable, samples[:, 2] - target


def track(
    frame, points, projected, faces, ref, valid, patches, minimum, *, previous=None
):
    """기준 가시점마다 이동 후 가림, 원화 범위 이탈, 고정 영역 이탈을 분리한다."""
    depth, _, xyz, corners, weights = frame
    regions = {
        key: valid & (np.sum(((xyz - center) / radius) ** 2, axis=2) < 1)
        for key, (center, radius) in patches.items()
    }
    union = np.logical_or.reduce(list(regions.values()))
    samples = (projected[corners[union]] * weights[union, :, None]).sum(axis=1)
    moved = (points[corners[union]] * weights[union, :, None]).sum(axis=1) * 1000
    moved[:, 0] = abs(moved[:, 0])
    hidden, usable, residual = sample_target(samples, projected, faces, ref, valid)
    if previous is not None:
        old_samples = (previous[corners[union]] * weights[union, :, None]).sum(axis=1)
        _, old_usable, old_residual = sample_target(
            old_samples, previous, faces, ref, valid
        )
    result = {}
    for key, mask in regions.items():
        selected = mask[union]
        center, radius = patches[key]
        outside = np.sum(((moved - center) / radius) ** 2, axis=1) >= 1
        keep = selected & usable
        count = int(keep.sum())
        row = {
            "source": int(selected.sum()),
            "occluded": int((selected & hidden).sum()),
            "unsupported": int((selected & ~hidden & ~usable).sum()),
            "count": count,
            "outsideAmongTracked": int((keep & outside).sum()),
            "before": None,
            "after": None,
        }
        if count >= minimum:
            baseline = (depth[union][keep] - ref[union][keep]).astype(float)
            bias = np.median(baseline)
            row["before"] = float(abs(baseline - bias).mean())
            row["after"] = float(abs(residual[keep] - bias).mean())
        if previous is not None:
            common = keep & old_usable
            pair = {
                "count": int(common.sum()),
                "previousCount": int((selected & old_usable).sum()),
                "before": None,
                "after": None,
            }
            if pair["count"] >= minimum:
                shared_bias = np.median(
                    (depth[union][common] - ref[union][common]).astype(float)
                )
                pair["before"] = float(abs(old_residual[common] - shared_bias).mean())
                pair["after"] = float(abs(residual[common] - shared_bias).mean())
            row["paired"] = pair
        result[key] = row
    return result
