"""r27.355의 정합 측면에서 수동으로 지정한 두 패스의 높이만 조절한다."""

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.optimize import lsq_linear

from scripts import head_jaw_flow as flow

LOWER = (
    (187, 283),
    (194, 299),
    (210, 314),
    (231, 324),
    (249, 331),
    (269, 334),
    (289, 339),
)
UPPER = ((205, 274), (220, 286), (237, 295), (258, 303), (278, 311), (293, 318))
COORDS = "coords"


def brushes(coords):
    """정합 원화의 지정점을 메시 화면으로 옮기고 턱 주변에서만 영향력을 준다."""
    y, x = coords
    row, col = np.indices(y.shape)
    smooth = flow.match.ear.fresh.head.smooth
    mask = (
        smooth((row - 261) / 16)
        * smooth((col - 153) / 26)
        * smooth((311 - col) / 21)
        * smooth((355 - row) / 18)
    )
    for u, v in LOWER + UPPER:
        yield mask * np.exp(
            -(((col - x[v, u]) / 17) ** 2) - ((row - y[v, u]) / 16) ** 2
        )


def fit_heights(archive, depth, basis, limit):
    """패스 주변 상대 기울기를 맞추며 정면 최대 폭 위치와 제어점 이동량에 벌점을 준다."""
    valid = archive[flow.COMMON]
    mesh = archive[flow.MESH]
    field = archive[flow.REFERENCE]
    coords = archive[COORDS]
    y, x = np.indices(depth.shape)
    u, w = np.array(flow.GUIDE).T
    band = valid & (x >= u[0]) & (x < u[-1]) & (abs(y - np.interp(x, u, w)) < 11)
    weight = np.maximum(gaussian_filter(valid.astype(float), 3), 1e-9)

    def design(values):
        patch = gaussian_filter(np.where(valid, values, 0.0), 3) / weight
        return np.concatenate([g[band] for g in np.gradient(patch)])

    def scale(values):
        return np.ptp(np.percentile(values[valid], [2, 98]))

    if not 0 < limit <= 4 or not band.any() or scale(field) <= 0 or scale(mesh) <= 0:
        raise ValueError("정합 깊이와 제어점 제한을 확인하세요.")
    target = design(field) * scale(mesh) / scale(field) - design(mesh)
    matrix = np.stack(
        [design(map_coordinates(layer, coords, order=1)) for layer in basis], axis=1
    )
    rows = np.arange(267, 339)
    peak = np.argmax(depth[rows, 155:310], axis=1) + 155
    hold = basis[:, rows, peak].T
    result = lsq_linear(
        np.vstack([matrix, hold * 2, np.eye(len(basis))]),
        np.r_[target, np.zeros(len(hold) + len(basis))],
        bounds=(-limit, limit),
    )
    if not result.success:
        raise ValueError("패스 높이 계산이 수렴하지 않았습니다.")
    return result.x


def shape(points, camera, depth, archive, limit):
    basis = np.array(list(brushes(archive[COORDS])))
    heights = fit_heights(archive, depth, basis, limit)
    delta = np.einsum("i,ijk->jk", heights, basis)
    origin, axes = camera
    u, w = origin[:2, None] + axes[:2, 1:] @ points[:, 1:].T * 1000
    width = abs(points[:, 0]) * 1000
    s = flow.match.ear.fresh.head.smooth
    weight = (
        s((73 - width) / 12)
        * s((width - 10) / 20)
        * s((18 - abs(width - map_coordinates(depth, [w, u], order=1))) / 9)
    )
    result = points.copy()
    result[:, 0] += (
        0.001 * np.sign(points[:, 0]) * weight * map_coordinates(delta, [w, u], order=1)
    )
    return result
