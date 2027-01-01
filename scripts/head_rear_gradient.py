"""r27.174 전체 두상 후면의 기울기 방향으로 외측 이륜 변위를 추정한다."""

import numpy as np
from scipy.ndimage import binary_erosion, gaussian_filter, map_coordinates
from scipy.optimize import minimize

from scripts import head_mapped_ear as ear

WINDOW = np.s_[159:269, 44:105]
METHOD = "L-BFGS-B"
PENALTY = 0.03


def slope_loss(delta, depth, mask, support, zone, aim):
    """방향 코사인의 음수와 변위 비용, 마스크 정규화 평활화를 역전파한 기울기를 반환한다."""
    delta = delta.reshape(mask.shape)
    smoothed = gaussian_filter(mask * (depth + delta), 1.5) / support
    dx = (np.roll(smoothed, -1, 1) - np.roll(smoothed, 1, 1)) / 2
    dy = (np.roll(smoothed, -1, 0) - np.roll(smoothed, 1, 0)) / 2
    norm = np.sqrt(dx * dx + dy * dy + 0.001)
    dot = (dx * aim[:, :, 1] + dy * aim[:, :, 0]) / norm
    gx = zone * (dot * dx / norm - aim[:, :, 1]) / norm
    gy = zone * (dot * dy / norm - aim[:, :, 0]) / norm
    adjoint = (
        np.roll(gx, 1, 1) - np.roll(gx, -1, 1) + np.roll(gy, 1, 0) - np.roll(gy, -1, 0)
    ) / 2
    cost = -(dot * zone).sum() + PENALTY * (delta**2).sum()
    gradient = gaussian_filter(adjoint / support, 1.5) * mask + 2 * PENALTY * delta
    return cost, gradient.ravel()


def rear_field(reference, depth, common):
    """전체 후면에서 방향을 구하고 측정창 주변에만 변위를 허용한다."""
    y, x = np.indices(common.shape)
    zone = (
        binary_erosion(common, iterations=3)
        & (y >= 176)
        & (y <= 250)
        & (x > 60)
        & (x < 80)
    )
    if not zone.any() or not np.isfinite(reference[common]).all():
        raise ValueError("후면 방향 정합에 필요한 표본이 없습니다.")
    support = np.maximum(gaussian_filter(common.astype(float), 1.5), 1e-9)
    smooth = gaussian_filter(np.where(common, reference, 0.0), 1.5) / support
    aim = np.stack(np.gradient(smooth), axis=-1)
    length = np.linalg.norm(aim, axis=-1, keepdims=True)
    if length[zone].max() <= 1e-12:
        raise ValueError("후면 원화의 경사 방향이 없습니다.")
    aim /= np.maximum(length, 1e-12)
    mask = common[WINDOW]
    args = (
        depth[WINDOW],
        mask,
        np.maximum(gaussian_filter(mask.astype(float), 1.5), 1e-9),
        zone[WINDOW],
        aim[WINDOW],
    )
    initial = np.zeros(mask.size)
    # 제한된 반복 횟수에서 비용을 실제로 낮춘 유한한 후보만 후속 메시 검사에 넘긴다.
    result = minimize(
        slope_loss, initial, args=args, jac=True, method=METHOD, options={"maxiter": 50}
    )
    if (
        not np.isfinite(result.x).all()
        or not result.fun < slope_loss(initial, *args)[0]
    ):
        raise ValueError("후면 방향 오차가 감소하지 않았습니다.")
    field = np.zeros_like(depth, dtype=float)
    field[WINDOW] = result.x.reshape(mask.shape)
    return field


def fit(original, shaped, faces, aligned, archive):
    rear = ear.review.REAR
    depth, mask = ear.render(shaped, faces, aligned, rear)
    with np.load(archive) as data:
        field = rear_field(
            data[f"{ear.DEPTH_KEY}{rear}"],
            depth,
            mask & data[f"{ear.cut.MASK_KEY}{rear}"],
        )

    def project(vertices, slot):
        origin, axes = ear.review.camera(slot, aligned)
        mirror = vertices.copy()
        mirror[:, 0] = -abs(vertices[:, 0])
        return (mirror * 1000 @ axes.T + origin).T

    x, y, z = project(original, ear.review.SIDE)
    u, v, w = project(shaped, rear)
    coordinates = [v, depth.shape[1] - 1 - u]
    delta = map_coordinates(field, coordinates, order=1)
    gap = map_coordinates(depth, coordinates, order=1) - w
    smooth = ear.fresh.head.smooth
    weight = (
        smooth((141 + 16 * smooth((y - 236) / 7) - x) / 4)
        * smooth((5 - gap) / 4)
        * smooth((z - 81) / 4)
    )
    result = shaped.copy()
    result[:, 2] -= 0.001 * delta * weight
    return result


def rear_ripple_delta(depth, mask):
    """메시 자체의 세로 잔굴곡을 완화하고 가림 경계의 배경 변위는 0으로 고정한다."""
    if not mask.any() or not np.isfinite(depth[mask]).all():
        raise ValueError("후면 깊이를 확인하세요.")
    sigma = (5, 1.5)
    support = gaussian_filter(mask.astype(float), sigma)
    filtered = gaussian_filter(np.where(mask, depth, 0.0).astype(float), sigma)
    return np.where(mask, filtered / np.maximum(support, 1e-9) - depth, 0.0)


def relax_rear(part, aligned):
    """좌우 대응 정점에 동일한 후면 변위를 주고 측면에서 보이는 이륜은 보호한다."""
    points, faces = part
    rear = ear.review.REAR
    side = ear.review.SIDE
    depth, mask = ear.render(points, faces, aligned, rear)
    lateral, _ = ear.render(points, faces, aligned, side)
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    origin, axes = ear.review.camera(rear, aligned)
    u, v, r = (mirror * 1000 @ axes.T + origin).T
    u = mask.shape[1] - 1 - u
    center, camera = ear.review.camera(side, aligned)
    x, y, z = (mirror * 1000 @ camera.T + center).T
    side_gap = map_coordinates(lateral, [y, x], order=1) - z
    rear_gap = map_coordinates(depth, [v, u], order=1) - r
    smooth = ear.fresh.head.smooth
    weight = (
        smooth((y - 165) / 20)
        * smooth((264 - y) / 19)
        * smooth((106 - u) / 12)
        * smooth((u - 59) / 8)
        * smooth((5 - rear_gap) / 4)
        * smooth((side_gap - 0.5) / 4)
    )
    step = map_coordinates(rear_ripple_delta(depth, mask), [v, u], order=1)
    result = points.copy()
    result[:, 2] -= 0.001 * step * weight
    return result, faces
