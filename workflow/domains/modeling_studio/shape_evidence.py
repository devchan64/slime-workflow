"""원본 정점색, 메시에서 재계산한 법선의 대향 조명, 실제 가시 깊이를 독립 측정한다."""

import hashlib

import numpy as np

from . import appearance, depth_contours, geometry, modeling, surface

LIGHTS = np.asarray([[-0.78, -0.24, 0.58], [0.78, -0.24, 0.58]])
LUMA = np.asarray([0.2126, 0.7152, 0.0722])
COLOR_THRESHOLD = 12
NORMAL_ANGLE = 6
DEPTH_SLOPE_THRESHOLD_MM = 0.2


def bind_geometry(blob, part):
    model = geometry.parse_binary_model(blob, readonly=True)
    _, primitive, points, faces, _ = surface.read_part(model, part)
    key = hashlib.sha256(points.tobytes() + faces.tobytes()).hexdigest()
    colors = None
    attribute = primitive["attributes"].get(appearance.VERTEX_COLOR_FIELD)
    if attribute is not None:
        values = model.read_accessor_values(attribute)[:, :3]
        if values.dtype.kind == "u":
            values = values / np.iinfo(values.dtype).max
        colors = np.clip(values, 0, 1) ** (1 / 2.2) * 255
    return points, faces, colors, key


def project(points, faces, index, view, *, normals=None):
    """입력 색, 저장 법선, 재질과 무관하게 같은 좌표와 면에서 같은 결과를 낸다."""
    depth, mask, corners, weights = depth_contours.rasterize(points, faces, index, view)
    if normals is None:
        normals = modeling.calculate_vertex_normals(points, faces)
    visible = (normals[corners] * weights[:, :, None]).sum(axis=1)
    visible /= np.maximum(np.linalg.norm(visible, axis=1, keepdims=True), 1e-12)
    axes = depth_contours.project(np.eye(3), index, view) - depth_contours.project(
        np.zeros((3, 3)), index, view
    )
    axes /= np.linalg.norm(axes, axis=0)
    normal_image = np.zeros((*mask.shape, 3))
    normal_image[mask] = visible @ axes
    shades = np.clip(132 + 120 * (normal_image @ LIGHTS.T), 20, 250).astype(np.uint8)
    return depth, mask, normal_image, shades, corners, weights


def color_edges(colors, projection):
    """광원 없는 색 변화가 크고 국소 기울기 변화가 작은 픽셀을 재검 후보로만 표시한다."""
    depth, mask, normals, _, corners, weights = projection
    rgb = np.zeros_like(normals)
    rgb[mask] = (colors[corners] * weights[:, :, None]).sum(1)
    luma = rgb @ LUMA
    suspect = np.zeros(mask.shape, bool)
    for axis in (0, 1):

        def neighbor(values, shift):
            return np.roll(values, shift, axis=axis)

        valid = mask & neighbor(mask, 1) & neighbor(mask, -1)
        valid.swapaxes(0, axis)[[0, -1]] = False
        color = np.abs(neighbor(luma, 1) - neighbor(luma, -1))
        slope = np.abs(neighbor(depth, 1) + neighbor(depth, -1) - 2 * depth)
        alignment = (neighbor(normals, 1) * neighbor(normals, -1)).sum(2)
        suspect |= (
            valid
            & (color >= COLOR_THRESHOLD)
            & (slope <= DEPTH_SLOPE_THRESHOLD_MM)
            & (alignment >= np.cos(np.deg2rad(NORMAL_ANGLE)))
        )
    return rgb.astype(np.uint8), suspect
