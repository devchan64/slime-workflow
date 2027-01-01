"""r27.98 후면 깊이를 참조하되 r27.142 절개선과 측면 돌출부를 보호한다."""

import hashlib

import numpy as np
from scipy.ndimage import (
    distance_transform_edt,
    gaussian_filter,
    map_coordinates,
    maximum_filter1d,
)

from scripts import ear_rear_contours as rear
from scripts import ear_surface_fair as fairing
from scripts.review_ear_landmarks import CROP_TOP, SIDE_POSTERIOR, SIDE_SLOT
from workflow.domains.modeling_studio import surface
from workflow.domains.modeling_studio import trial_review as trial

SOURCE = "ear-fair-r27.142"
DIGEST = "7f172e218b53d07b6095fa67e0cacc6a05fe30ee0ad3c7d01f7bf8a8e9c44800"
DONOR = "reviews/r27.98/head-eyes-r27.98.glb"
DONOR_HASH = "adff63b710800ca51edd9a8428729dede2b21132e4a33d215d3dcd742416254f"
NAME = "ear-donor-profile"
FLAG = "--donor-profile"
PARAMS = {"shift_mm": 0.6, "gain": 0.18, "stiffness": 1.5}
# 이 기준본에서 최적화 후 측면 10개 표식의 부호 있는 픽셀 잔차
SIDE_RESIDUAL = np.array([3, -1, 0, 0, 0, 1, 0, 1, 1, 2])


def reference(root, views):
    blob = (root / DONOR).read_bytes()
    if hashlib.sha256(blob).hexdigest() != DONOR_HASH:
        raise ValueError("후면 참조본 해시가 다릅니다.")
    depth = rear.render(*trial.assembled(blob)[:2], views)
    nearest = distance_transform_edt(
        ~np.isfinite(depth), return_distances=False, return_indices=True
    )
    return gaussian_filter(depth[tuple(nearest)], 2)


def restore(p, f, views, donor, shift_mm, gain, stiffness):
    smooth = rear.smooth
    w = fairing.weights(p, f)
    ids = np.flatnonzero(w > 0.01)
    patch = f[(w[f] > 0.01).any(1)]
    xy = rear.pixels(p * 1000, rear.REAR, views[rear.REAR])
    target = map_coordinates(donor, xy[:, 1::-1].T, order=1)
    y = p[:, 1] * 1000
    back = -p[:, 2] * 1000
    bins = np.rint(y * 2).astype(int)
    bins -= bins.min()
    peak = np.zeros(bins.max() + 1)
    np.maximum.at(peak, bins, back)
    gap = maximum_filter1d(peak, 3)[bins] - back
    delta = np.zeros_like(p)
    delta[:, 0] = shift_mm * w * smooth((back - 30) / 13)
    delta[:, 2] = gain * w * np.clip(back - target, 0, 9) * smooth((gap - 0.1) / 4)
    delta[:, 2] -= (
        w
        * 0.65
        * (np.exp(-(((y - 841.7) / 2.5) ** 2)) + np.exp(-(((y - 800) / 2.8) ** 2)))
        * smooth((back - 32) / 5)
    )
    q = p.copy()
    q[ids] += (
        fairing.solve(p * 1000, patch, ids, delta[ids], w[ids] * 3, stiffness) * 0.001
    )
    sy = rear.pixels(p * surface.REFLECTION * 1000, SIDE_SLOT, views[SIDE_SLOT])[:, 1]
    rows = np.array(SIDE_POSTERIOR)[:, 0] + CROP_TOP
    q[:, 2] -= (
        0.00036
        * w
        * smooth((back - 30) / 5)
        * (np.exp(-(((sy[:, None] - rows - 0.5) / 3.4) ** 2)) @ SIDE_RESIDUAL)
    )
    return q
