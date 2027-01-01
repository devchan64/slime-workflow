"""분리 이륜의 목표 곡면을 만든 뒤 원본 면적과 법선 제약으로 다시 맞춘다."""

import numpy as np
import scipy.sparse as sp

from scripts import ear_surface_fair as fairing
from scripts import stage_ear_placement as stage
from scripts.ear_rear_contours import smooth
from workflow.domains.modeling_studio import surface

SOURCE = "ear-oblique-fit-r27.145"
DIGEST = "fb72d24fcc754f396dc950c5223cdc5b40919905ae5ff83600aa2b46510ece2b"
NAME = "ear-helix-flow"
FLAG = "--helix-flow"
PARAMS = {"gain": 0.36}


def normals(v, f):
    a, b, c = v[f].transpose(1, 0, 2)
    return np.cross(b - a, c - a)


def target_surface(p, f, k=175, amp=2, stretch=7):
    """참조 곡면에만 반복을 적용한다. 이 좌표를 직접 저장하면 면적이 과하게 변한다."""
    y = p[:, 1] * 1000
    back = -p[:, 2] * 1000
    e = surface.edge_table(f)[0]
    W = sp.csr_matrix((np.ones(len(e)), e.T), shape=(len(p), len(p)))
    W = W + W.T
    L = sp.diags(1 / np.array(W.sum(1)).flatten()) @ W - sp.eye(len(p))
    w = (
        smooth((stage.cKDTree(stage.rim(p, f)).query(p)[0] * 1000 - 0.3) / 6)
        * smooth((back - 17) / 13)
        * smooth((y - 783) / 14)
    )
    q = p.copy()
    for _iteration in range(k):
        step = 0.42 * w[:, None] * (L @ q)
        u, v, h = q.T * 1000
        radius = np.sqrt(((-h - 19) / 25) ** 2 + ((v - 815) / 30) ** 2)
        weight = w * smooth((u - 73) / 10)
        step[:, 0] += (
            weight
            * amp
            / k
            * 0.001
            * (
                np.exp(-(((radius - 0.92) / 0.22) ** 2))
                - 0.45 * np.exp(-(((radius - 0.59) / 0.14) ** 2))
            )
        )
        step[:, 2] -= (
            weight
            * stretch
            / k
            * 0.001
            * smooth((-h - 19) / 9)
            * (1 - 0.85 * smooth((-h - 32) / 12))
            * smooth((v - 790) / 17)
            * smooth((847 - v) / 15)
        )
        step[:, 0] -= (
            weight
            * 0.003
            / k
            * smooth((-h - 30) / 8)
            * (smooth((v - 825) / 10) + smooth((813 - v) / 10))
        )
        step[:, 1] += (
            weight * 2 / k * 0.001 * smooth((v - 829) / 11) * smooth((42 + h) / 10)
        )
        step[:, 2] -= (
            w
            * 0.001
            / k
            * (
                10.9
                - 5.5 * np.exp(-(((v - 831) / 8) ** 2))
                - 1.3 * np.exp(-(((v - 815) / 6) ** 2))
            )
            * smooth((-h - 32) / 10)
        )
        step[:, 2] += w * 0.0107 / k * smooth((88 - u) / 9) * smooth((-h - 26) / 9)
        step[:, 0] += w * 0.004 / k * smooth((u - 78) / 10) * smooth((39 + h) / 9)
        step[:, 1] += weight * 0.004 / k * smooth((v - 831) / 9) * smooth((45 + h) / 11)
        step[:, 1] -= weight * 0.002 / k * smooth((809 - v) / 9) * smooth((-h - 25) / 8)
        before = normals(q, f)
        area = (before**2).sum(1)
        for _ in range(16):
            n = normals(q + step, f)
            ratio = (n * n).sum(1) / area
            bad = (ratio < 0.12) | (ratio > 12) | ((before * n).sum(1) < 0.15 * area)
            if not bad.any():
                break
            ids = np.unique(f[bad])
            step[ids] *= 0.5
        else:
            raise ValueError("목표 곡면의 삼각형 이동량을 확인하세요.")
        q += step
    return q


def restore(p, f, gain):
    if not 0 < gain <= 1:
        raise ValueError("이륜 변형 강도를 확인하세요.")
    d = (target_surface(p, f) - p) * 1000
    ids = np.flatnonzero(np.linalg.norm(d, axis=1) > 0.001)
    patch = f[np.isin(f, ids).any(1)]
    q = p.copy()
    q[ids] += (
        fairing.solve(
            p * 1000,
            patch,
            ids,
            d[ids] * gain,
            np.linalg.norm(d[ids], axis=1) * gain + 0.3,
            16,
        )
        * 0.001
    )
    q[ids] += (
        fairing.solve(
            q * 1000, patch, ids, np.zeros((len(ids), 3)), np.full(len(ids), 0.48), 5
        )
        * 0.001
    )
    return q
