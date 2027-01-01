"""기준본과 후보에서 실제 등고선 표본을 가리는 삼각형을 고정한다."""

import numpy as np
from scipy.spatial import cKDTree

from scripts import ear_outline_guard as guard
from scripts import ear_surface_fair as fair
from scripts.ear_helix_flow import DIGEST
from scripts.ear_rear_contours import smooth
from scripts.map_ear_pairs import OFFSET, dc, surface


def sample_mask(shape, rows):
    selected = np.zeros(shape, bool)
    for row in rows:
        if not row["pairs"]:
            continue
        x = row["x"][2]
        y = row["y"] + OFFSET
        stop = x + int(np.ceil(max(pair["offsetPx"][2] for pair in row["pairs"])))
        if not 0 < x <= stop < shape[1] or not 0 <= y < shape[0]:
            raise ValueError("단면 표본 범위를 확인하세요.")
        selected[y, x - 1 : stop + 1] = True
    return selected


def pins(p, q, f, report):
    if report["sourceHash"] != DIGEST:
        raise ValueError("기준본 확인이 필요합니다.")
    active = []
    for view in report["reports"]:
        slot = view["slot"]
        if slot not in (1, 2):
            continue
        for mesh in (p, q):
            _, mask, corners, _ = dc.rasterize(
                mesh * surface.REFLECTION, f, slot, report["views"][slot]
            )
            selection = sample_mask(mask.shape, view["rows"])
            active.append(corners[selection[mask]].ravel())
    if not active or not any(len(v) for v in active):
        raise ValueError("고정할 등고선이 없습니다.")
    return np.unique(np.concatenate(active))


def attenuate(p, q, indices, radius):
    if not np.isfinite(radius) or radius <= 0:
        raise ValueError("보호 반경을 확인하세요.")
    distance = cKDTree(p[indices]).query(p)[0] * 1000
    return p + (q - p) * smooth(distance / radius)[:, None]


def refine(p, f, q, indices, report, radius):
    result = attenuate(p, q, indices, radius)
    ids = np.flatnonzero((result != p).any(axis=1))
    patch = f[np.isin(f, ids).any(axis=1)]
    result[ids] += (
        fair.solve(
            result * 1000,
            patch,
            ids,
            np.zeros((len(ids), 3)),
            np.full(len(ids), 0.03),
            0.3,
        )
        * 0.001
    )
    return guard.guard(p, result, f, ids, report)


def restore(p, f, mesh, report, radius):
    q, g = mesh
    if p.shape != q.shape or not np.array_equal(f, g):
        raise ValueError("기준 귀와 동일한 면 연결이 필요합니다.")
    edges, counts, _ = surface.edge_table(f)
    rim = np.unique(edges[counts == 1])
    if not np.array_equal(p[rim], q[rim]):
        raise ValueError("절개선이 다른 후보입니다.")
    refined = refine(p, f, q, pins(p, q, f, report), report, radius)
    return p + 0.9 * (refined - p)
