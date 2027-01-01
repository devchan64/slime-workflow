"""r27.144의 절개선을 고정하고 사선에서 튀어나온 상하단을 조정한다."""

import numpy as np

from scripts import ear_surface_fair as fairing
from scripts.ear_rear_arc import weights
from scripts.ear_rear_contours import smooth

SOURCE = "ear-rear-arc-r27.144"
DIGEST = "1f6c63b62a582c8b2001757f224e7bae78561ee32ef7439b44fdff9785c2009b"
NAME = "ear-oblique-fit"
FLAG = "--oblique-fit"
PARAMS = {"factor": 0.72, "gain": 0.15}


def restore(p, f, factor, gain):
    """높이별 이동 목표를 정한 뒤 면적 제약을 적용해 인접 정점을 조절한다."""
    x, y, h = p.T * 1000
    back = -h
    w = weights(p, f)
    ids = np.flatnonzero(w > 0.01)
    patch = f[(w[f] > 0.01).any(1)]
    delta = np.zeros_like(p)
    delta[:, 0] = -factor * w * smooth((x - 72) / 9) * (
        gain * smooth((y - 828) / 10) + smooth((816 - y) / 12)
    ) * smooth((back - 30) / 9) + 0.14 * w * smooth((y - 809) / 9) * smooth(
        (835 - y) / 8
    ) * smooth((back - 35) / 8)
    delta[:, 2] = (
        -w * 0.48 * np.exp(-(((y - 807) / 3.6) ** 2)) * smooth((back - 31) / 6)
    )
    delta[:, 2] += (
        w
        * smooth((x - 66) / 6)
        * smooth((81 - x) / 6)
        * smooth((back - 29) / 6)
        * 2.8
        * smooth((y - 810) / 7)
        * smooth((833 - y) / 7)
    )
    delta[:, 2] -= (
        w * 0.12 * np.exp(-(((y - 814) / 2.6) ** 2)) * smooth((back - 31) / 6)
    )
    q = p.copy()
    q[ids] += fairing.solve(p * 1000, patch, ids, delta[ids], w[ids] * 4, 4) * 0.001
    return q
