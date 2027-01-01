"""r27.143 독립 귀 후면의 좁은 능선을 넓히고 뿌리 방향 경사를 완화한다."""

import numpy as np
from scipy.spatial import cKDTree

from scripts import ear_surface_fair as fairing
from scripts.ear_rear_contours import pixels, smooth
from scripts.review_ear_landmarks import CROP_TOP, SIDE_POSTERIOR, SIDE_SLOT
from scripts.stage_ear_placement import rim
from workflow.domains.modeling_studio import surface

SOURCE = "ear-donor-profile-r27.143"
DIGEST = "efbb12c904b970631cfc4ad015760dce52a364f9dfdd8c8942a13f99be454cc5"
NAME = "ear-rear-arc"
FLAG = "--rear-arc"
PARAMS = {"spread": 0.4, "shift": 3.5}
HEIGHTS = (790, 805, 815, 825, 835, 845)
CENTERS = (74, 78, 81.6, 82.5, 81, 77)
SIDE_RESIDUAL = np.array([0, 0, 1, 0, 1, 0, 1, 1, 1, 0])


def weights(p, f):
    y = p[:, 1] * 1000
    back = -p[:, 2] * 1000
    distance = cKDTree(rim(p, f)).query(p)[0] * 1000
    return (
        smooth((distance - 0.3) / 5)
        * smooth((back - 25) / 8)
        * smooth((y - 786) / 12)
        * smooth((851 - y) / 8)
    )


def restore(p, f, views, spread, shift):
    """양의 X 귀에서만 단면을 펼친 뒤 측면 표식의 잔차를 완화하고 한 번 평활화한다."""
    x, y, h = p.T * 1000
    back = -h
    w = weights(p, f)
    ids = np.flatnonzero(w > 0.01)
    patch = f[(w[f] > 0.01).any(1)]
    center = np.interp(y, HEIGHTS, CENTERS)
    delta = np.zeros_like(p)
    delta[:, 0] = (
        w * smooth((back - 29) / 10) * (shift + spread * 3 * np.tanh((x - center) / 3))
    )
    delta[:, 2] = (
        w
        * smooth((back - 29) / 6)
        * smooth((center - x + 1) / 5)
        * smooth((x - 66) / 6)
        * 4.5
    )
    delta[:, 2] -= (
        w
        * (
            1.25 * np.exp(-(((y - 841.5) / 2.1) ** 2))
            + 0.65 * np.exp(-(((y - 800) / 2.2) ** 2))
        )
        * smooth((back - 32) / 5)
    )
    q = p.copy()
    q[ids] += fairing.solve(p * 1000, patch, ids, delta[ids], w[ids] * 6, 5) * 0.001
    sy = pixels(p * surface.REFLECTION * 1000, SIDE_SLOT, views[SIDE_SLOT])[:, 1]
    rows = np.array(SIDE_POSTERIOR)[:, 0] + CROP_TOP
    q[:, 2] -= (
        0.00045
        * w
        * smooth((back - 30) / 5)
        * (np.exp(-(((sy[:, None] - rows - 0.5) / 4) ** 2)) @ SIDE_RESIDUAL)
    )
    q[ids] += (
        fairing.solve(q * 1000, patch, ids, np.zeros((len(ids), 3)), w[ids] * 0.45, 4)
        * 0.001
    )
    return q
