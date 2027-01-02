"""r27.1 정면 원화 좌표를 잠그고 귀 외곽에 대응하는 메시만 이동한다."""

import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates
from scipy.sparse import coo_matrix
from scipy.spatial import cKDTree

from scripts import head_ear_depth_cache as cache

FRONT = cache.ear.review.FRONT
SCALES = (3, 2, 1.5)


def check_front(data, rgb, mask, depth):
    """원본의 유효 표본과 좌표를 모두 확인한다. 화면 배경색도 보존한다."""
    if not (
        np.array_equal(data["coords0"], np.indices(mask.shape))
        and np.array_equal(data["rgb0"], rgb)
        and np.array_equal(data["mask0"], mask)
        and np.array_equal(data["depth0"][mask], depth[mask])
    ):
        raise ValueError("정면 기준 원화와 정합 캐시가 다릅니다.")


def signed_distance(mask):
    return distance_transform_edt(mask) - distance_transform_edt(~mask)


def fit(root, source, folder, views):
    data = cache.load(root, source, folder)
    trial = cache.trial
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        check_front(
            data,
            archive[trial.RGB][FRONT, :, :, :3],
            archive[trial.MASK][FRONT].astype(bool),
            archive[trial.head_sheet.DEPTHS][FRONT],
        )
    points, faces = cache.warp.rim.read_skin(source)
    distance, mirror = cKDTree(points).query(points * [-1, 1, 1])
    if distance.max() > 1e-7 or not np.array_equal(
        mirror[mirror], np.arange(len(points))
    ):
        raise ValueError("대칭 정점 대응이 불완전합니다.")
    edges = (faces.ravel(), np.roll(faces, 1, axis=1).ravel())
    graph = coo_matrix((np.ones(faces.size), edges), shape=(len(points),) * 2).tocsr()
    active = np.flatnonzero((abs(points[:, 0]) > 0.055) & (points[:, 2] < 0.005))
    adj = graph[active]
    degree = adj.sum(1).A
    target = signed_distance(data["mask0"])
    current = data["visible0"]
    origin, axes = cache.ear.review.camera(FRONT, views)
    for sigma in SCALES:
        delta = outline_shift(points, mirror, origin, axes, target, current, sigma)
        for _ in range(18):
            delta[active] += 0.5 * (adj @ delta / degree - delta[active])
        updated = points + delta
        points = (
            ((updated + updated[mirror] * [-1, 1, 1]) / 2).astype("f").astype(float)
        )
        current = cache.ear.render(points, faces, views, FRONT)[1]
    return points, faces


def outline_shift(points, mirror, origin, axes, target, current, sigma):
    """측면 귀 띠에만 정면 거리장의 법선 변위를 주고 얼굴 앞면은 고정한다."""
    smooth = cache.ear.fresh.head.smooth
    a = gaussian_filter(target, sigma)
    b = gaussian_filter(signed_distance(current), sigma)
    x, y, _ = (points * 1000 @ axes.T + origin).T
    x = np.minimum(x, x[mirror])
    uv = [y, x]
    ny, nx = np.gradient(a + b)
    norm = np.maximum(np.hypot(nx, ny), 1)
    shift = (b - a) * 0.8
    weight = (
        smooth((-points[:, 2] * 1000 + 3) / 28)
        * smooth((y - 148) / 18)
        * smooth((284 - y) / 16)
        * smooth((118 - x) / 22)
        * smooth((14 - abs(map_coordinates(b, uv, order=1))) / 12)
    )
    delta = np.zeros_like(points)
    for i, g in enumerate((nx, ny)):
        delta[:, i] = (
            weight * map_coordinates(shift * g / norm, uv, order=1) / axes[i, i] * 0.001
        )
    delta[:, 0] *= -np.sign(points[:, 0])
    return delta
