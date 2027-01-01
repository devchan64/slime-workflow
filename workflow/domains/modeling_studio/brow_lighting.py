"""정면과 양 사선에서 기준 피부의 같은 화소에 좌우 조명을 비춘다."""

import io
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter1d
from . import depth_contours, surface

CROPS = ((0, 207), (1, 285), (7, 114))
LIGHT_ANGLES = (-31, 31)
DARK_LEVEL = 85
SHEET_NAME = "brow-lighting.png"
REPORT = "browLighting"


def sample_skin(points, faces, normals, slot, center, view):
    screen = depth_contours.project(points, slot, view)
    screen[:, :2] = (screen[:, :2] - [center, 276]) * 2.65 + [207, 145]
    indices, weights = depth_contours.visible_triangle_samples(screen, faces)
    indices, weights = indices[:290], weights[:290]
    mask = indices >= 0
    triangles = faces[indices[mask]]

    def interpolate(values):
        result = np.zeros((*mask.shape, 3))
        result[mask] = (values[triangles] * weights[mask, :, None]).sum(axis=1)
        return result

    return interpolate(points) * 1000, interpolate(normals), mask


def shade(normals, mask, area, angle):
    phi = np.radians(angle)
    light = np.array([np.sin(phi) * 0.8, 0.6, np.cos(phi) * 0.8])
    grey = np.where(mask, np.clip(116 + 125 * (normals @ light), 15, 245), 255)
    values = grey[area]
    if not values.size:
        raise ValueError("두 모델에 공통으로 보이는 눈두덩 피부가 없습니다.")
    return grey.astype(np.uint8), dict(
        p10=float(np.percentile(values, 10)),
        mean=float(values.mean()),
        dark=float((values < DARK_LEVEL).mean()),
    )


def stripe_contrast(image, area):
    """고정 확대율에서 가로 6px 평활 영상과의 밝기 차이 95백분위다."""
    grey = image.astype(float)
    residual = grey - gaussian_filter1d(grey, 6, axis=1)
    return float(np.percentile(abs(residual[area]), 95))


def compare(before, after, faces, views, *, central=False, ripple=False):
    """면 인덱스와 고정 카메라를 공유하는 두 외피에만 적용한다."""
    if before.shape != after.shape:
        raise ValueError("같은 정점 구성의 두상이 필요합니다.")
    meshes = [(p, surface.calculate_vertex_normals(p, faces)) for p in (before, after)]
    rows = []
    report = []
    for slot, center in CROPS:
        view = views[slot]
        old, new = [sample_skin(p, faces, n, slot, center, view) for p, n in meshes]
        x, y, z = old[0].transpose(2, 0, 1)
        area = (
            ((abs(x) <= 6) if central else (abs(x) > 10))
            & (abs(x) < 24)
            & (y > 830)
            & (y < 850)
            & (z > 70)
            & old[2]
            & new[2]
        )
        cells = []
        for angle in LIGHT_ANGLES:
            left, baseline = shade(old[1], old[2], area, angle - view["yaw"])
            right, candidate = shade(new[1], new[2], area, angle - view["yaw"])
            if ripple:
                strip = (
                    (abs(x) < 7) & (y > 830) & (y < 852) & (z > 72) & old[2] & new[2]
                )
                if not strip.any():
                    raise ValueError("미간 음영을 측정할 피부가 없습니다.")
                baseline.update(stripeP95=stripe_contrast(left, strip))
                candidate.update(stripeP95=stripe_contrast(right, strip))
            cells.extend((left, right))
            report.append(
                dict(
                    slot=slot,
                    angle=angle,
                    pixels=int(area.sum()),
                    before=baseline,
                    after=candidate,
                )
            )
        rows.append(np.hstack(cells))
    stream = io.BytesIO()
    Image.fromarray(np.vstack(rows)).save(stream, format="PNG")
    return report, stream.getvalue()
