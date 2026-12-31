"""r27.1 두상의 고정 카메라에서 양방향 광류를 대칭 3D 변위로 변환한다."""

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates

from . import appearance, modeling
from .mannequin_head import dc, world


def view_equations(q, colors, faces, views, rgb):
    """각 시점에서 보이는 면만 사용하고 역방향 대응 오차가 큰 표본의 가중치를 낮춘다."""
    if views is None or len(views) != 8 or rgb is None or rgb.shape != (8, 414, 414, 3):
        raise ValueError("정합된 두상 원화와 카메라 8개가 필요합니다.")
    points = world(q)
    normals = modeling.calculate_vertex_normals(points, faces)
    normal_eq = np.zeros((len(q), 3, 4))
    for i, view in enumerate(views):
        pix = dc.project(points, i, view)
        hit, bary = appearance.visible_triangle_samples(pix, faces)
        hit = hit[103:517]
        bary = bary[103:517]
        valid = hit >= 0
        ids = faces[hit[valid]]
        weights = bary[valid]
        axes = dc.project(np.eye(3), i, view) - dc.project(np.zeros((3, 3)), i, view)
        basis = axes / np.linalg.norm(axes, axis=0)
        n = (normals[ids] * weights[:, :, None]).sum(1) @ basis
        shade = np.clip(0.89 + 0.15 * (n @ [-0.32, -0.5, 0.8]), 0.58, 1.04)
        painted = (colors[ids] * weights[:, :, None]).sum(1) * shade[:, None]
        frame = np.full_like(rgb[i], 255, dtype=np.uint8)
        frame[valid] = painted.clip(0, 255)

        def contrast(im):
            light = cv2.cvtColor(im, cv2.COLOR_RGB2GRAY)
            return cv2.addWeighted(
                light, 1.8, cv2.GaussianBlur(light, (0, 0), 6), -0.8, 0
            )

        src = contrast(frame)
        dst = contrast(rgb[i])

        def motion(a, b):
            return cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 4, 19, 4, 7, 1.5, 0)

        flow = motion(src, dst)
        yy, xx = np.indices(hit.shape, dtype=np.float32)
        reverse = cv2.remap(
            motion(dst, src), xx + flow[:, :, 0], yy + flow[:, :, 1], cv2.INTER_LINEAR
        )
        error = np.linalg.norm(flow + reverse, axis=2)
        confidence = (1 / (1 + (error[valid] / 2) ** 2)) * (
            0.35 + 0.65 * np.maximum(n[:, 2], 0)
        )
        jac = axes[:, :2] * np.array([1, -1, 1])[:, None] / 1550
        normal = jac @ jac.T
        rhs = flow[valid].clip(-9, 9) @ jac.T
        for k in range(3):
            w = confidence * weights[:, k]
            idx = ids[:, k]
            normal_eq[:, :, :3] += (
                np.bincount(idx, w, minlength=len(q))[:, None, None] * normal
            )
            for axis in range(3):
                normal_eq[:, axis, 3] += np.bincount(
                    idx, w * rhs[:, axis], minlength=len(q)
                )
    return normal_eq


def displacement(m):
    m = m[1:-1].reshape(328, 480, 3, 4)
    reflect = (
        m[:, (-np.arange(480)) % 480]
        * np.array([-1, 1, 1])[:, None]
        * np.array([-1, 1, 1, 1])
    )
    m = m + reflect
    A = m[:, :, :, :3]
    reg = 0.22 + 0.1 * np.trace(A, axis1=2, axis2=3)
    return np.linalg.solve(A + reg[:, :, None, None] * np.eye(3), m[:, :, :, 3:])[
        ..., 0
    ]


def spatial_displacement(base, m, step=4, sigma=7):
    """얇은 귀 앞뒤의 변위가 급격히 갈리지 않도록 공간 격자에서 정규 방정식을 평균한다."""
    grid = base / step
    grid -= grid.min(0)
    which = grid.round().astype(int)
    shape = tuple(which.max(0) + 1)
    ix = np.ravel_multi_index(which.T, shape)
    out = np.empty_like(m)
    for j in range(3):
        for k in range(4):
            values = np.bincount(ix, m[:, j, k], minlength=np.prod(shape)).reshape(
                shape
            )
            values = gaussian_filter(values, sigma / step)
            out[:, j, k] = map_coordinates(values, grid.T, order=1)
    return displacement(out)
