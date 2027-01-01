"""r27.1 두상 측면에서 이륜의 외곽과 안쪽 골 사이를 추적한다."""

import numpy as np
from scipy.ndimage import gaussian_filter1d, map_coordinates, median_filter

from scripts import head_mapped_ear as ear

ANGLES = np.arange(-60, 161)
RADII = np.arange(10, 52, 0.25)
CENTER = (160, 210)
ASPECT = 1.23
SLOT = ear.review.SIDE


def coordinates(radii):
    theta = np.radians(ANGLES[:, None])
    return CENTER[0] - np.cos(theta) * radii, CENTER[1] - ASPECT * np.sin(theta) * radii


def trace(field, mask):
    """바깥쪽 하강 경계, 능선 최고점, 안쪽 상승 경계를 타원 반경 순으로 찾는다."""
    x, y = coordinates(RADII)
    if not map_coordinates(mask.astype(float), [y, x], order=1).min() > 0.999:
        raise ValueError("이륜 단면에 유효 깊이가 부족합니다.")
    profiles = map_coordinates(field, [y, x], order=1)
    lines = gaussian_filter1d(profiles, 4, axis=1)
    slope = np.gradient(lines, axis=1)
    edge = np.argmin(np.where((RADII > 24) & (RADII < 40), slope, np.inf), axis=1)
    peak = np.argmax(
        np.where(
            (RADII >= RADII[edge, None] - 10) & (RADII <= RADII[edge, None]),
            lines,
            -np.inf,
        ),
        axis=1,
    )
    inside = np.argmax(
        np.where(
            (RADII > RADII[edge, None] - 16) & (RADII < RADII[peak, None]),
            slope,
            -np.inf,
        ),
        axis=1,
    )
    if not np.isfinite(lines).all() or np.any(np.ptp(lines, axis=1) < 1e-8):
        raise ValueError("이륜 단면의 깊이 변화가 부족합니다.")
    return RADII[np.stack([edge, peak, inside], 1)]


def compare(reference, model):
    """타원 반경을 원래 화면의 픽셀 거리로 복원한다."""
    scale = np.hypot(np.cos(np.radians(ANGLES)), ASPECT * np.sin(np.radians(ANGLES)))
    diff = (model - reference) * scale[:, None]
    return {
        "edgePeakInnerMaePx": np.abs(diff).mean(0).tolist(),
        "widthMaePx": float(abs(diff[:, 0] - diff[:, 2]).mean()),
        "centerWidthPx": float((model[:, 0] - model[:, 2])[ANGLES == 0].item()),
    }


def fit(part, aligned, reference, mask):
    points, faces = part
    origin, axes = ear.review.camera(SLOT, aligned)
    depth, visible = ear.render(points, faces, aligned, SLOT)
    target = trace(reference, mask)
    actual = trace(depth, visible)
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    x, y, z = (mirror * 1000 @ axes.T + origin).T
    radial = np.hypot(CENTER[0] - x, (CENTER[1] - y) / ASPECT)
    angle = np.degrees(np.arctan2((CENTER[1] - y) / ASPECT, CENTER[0] - x))

    def interpolate(values):
        return np.interp(
            angle, ANGLES, gaussian_filter1d(median_filter(values, 31), 10)
        )

    smooth = ear.fresh.head.smooth
    edge = interpolate(actual[:, 0])
    inside = interpolate(actual[:, 2])
    weight = smooth((radial - inside) / (edge - inside))
    delta = interpolate(target[:, 0] - actual[:, 0]) * weight + interpolate(
        target[:, 2] - actual[:, 2]
    ) * (1 - weight)
    delta *= (
        0.85
        * smooth((radial - 9) / 12)
        * smooth((46 - radial) / 9)
        * smooth((angle + 76) / 22)
        * smooth((165 - angle) / 28)
        * smooth((z - 65) / 15)
    )
    result = points.copy()
    result[:, 2] -= delta * np.cos(np.radians(angle)) * 0.001 / axes[0, 2]
    result[:, 1] -= (
        smooth((y - 180) / 12)
        * smooth((232 - y) / 14)
        * delta
        * np.sin(np.radians(angle))
        * ASPECT
        * 0.001
        / axes[1, 1]
    )
    groove = (
        np.exp(-0.5 * ((radial + delta - interpolate(target[:, 2]) + 1) / 2.6) ** 2)
        * smooth((angle + 65) / 25)
        * smooth((160 - angle) / 30)
        * smooth((z - 75) / 13)
    )
    result[:, 0] -= np.sign(points[:, 0]) * 0.0016 * groove
    return result, faces
