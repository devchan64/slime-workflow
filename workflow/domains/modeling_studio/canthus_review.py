"""직교 투영에서 내안각을 가리는 실제 삼각형을 판별한다."""

import numpy as np

VISIBLE = "visible"
SKIN = "skin"
GLOBE = "globe"
TOLERANCE_MM = 1e-4


def front_depth(vertices, faces, samples):
    """카메라 좌표에서 점마다 가장 가까운 면의 깊이를 반환한다. 큰 Z가 가깝다."""
    triangles = vertices[faces]
    low = triangles[:, :, :2].min(axis=1)
    high = triangles[:, :, :2].max(axis=1)
    region = (
        (high >= samples[:, :2].min(axis=0)) & (low <= samples[:, :2].max(axis=0))
    ).all(axis=1)
    triangles = triangles[region]
    depths = np.full(len(samples), -np.inf)
    if not len(triangles):
        return depths
    matrix = np.ones_like(triangles, dtype=float)
    matrix[:, :2] = triangles[:, :, :2].transpose(0, 2, 1)
    valid = abs(np.linalg.det(matrix)) > 1e-12
    inverse = np.linalg.inv(matrix[valid])
    for index, (u, v, _) in enumerate(samples):
        weights = inverse @ [u, v, 1.0]
        inside = (weights >= -1e-8).all(axis=1)
        if inside.any():
            depths[index] = np.max(
                (weights[inside] * triangles[valid][inside, :, 2]).sum(axis=1)
            )
    return depths


def review_arc(skin, globe, indices, camera_basis, *, expect_hidden):
    """미터 단위 피부와 같은 쪽 안구를 받아 지정된 모든 표본의 가림을 검사한다."""
    indices = np.asarray(indices)
    if (
        indices.ndim != 1
        or not len(indices)
        or not np.issubdtype(indices.dtype, np.integer)
        or indices.min() < 0
        or indices.max() >= len(skin[0])
        or len(np.unique(indices)) != len(indices)
    ):
        raise ValueError("내안각 표본 정점 번호를 확인하세요.")
    basis = np.asarray(camera_basis)
    if (
        basis.shape != (3, 3)
        or not np.isfinite(basis).all()
        or np.linalg.matrix_rank(basis) != 3
    ):
        raise ValueError("직교 카메라의 투영 축을 확인하세요.")
    skin_points = skin[0] * 1000 @ basis.T
    samples = skin_points[indices]
    skin_depth = front_depth(skin_points, skin[1], samples)
    globe_depth = front_depth(globe[0] * 1000 @ basis.T, globe[1], samples)
    if (
        not np.isfinite(skin_depth).all()
        or (skin_depth < samples[:, 2] - TOLERANCE_MM).any()
    ):
        raise ValueError("표본 위치에서 피부 면을 확인할 수 없습니다.")
    hidden = globe_depth > skin_depth + TOLERANCE_MM
    covered = skin_depth > samples[:, 2] + TOLERANCE_MM
    states = np.where(hidden, GLOBE, np.where(covered, SKIN, VISIBLE))
    expected = GLOBE if expect_hidden else VISIBLE
    return {
        "passed": bool((states == expected).all()),
        "expected": expected,
        "indices": indices.tolist(),
        "states": states.tolist(),
        "counts": {key: int((states == key).sum()) for key in (VISIBLE, GLOBE, SKIN)},
        "marginMm": (np.maximum(skin_depth, globe_depth) - samples[:, 2]).tolist(),
    }


def review_outer_corner(points, rim, sign, camera, target):
    """정면에서 선정한 한쪽 눈꺼풀 외측 끝 정점을 같은 시점의 수동 기준점과 비교한다."""
    indices = np.asarray(rim)
    if (
        sign not in (-1, 1)
        or indices.ndim != 1
        or not np.issubdtype(indices.dtype, np.integer)
        or np.any((indices < 0) | (indices >= len(points)))
    ):
        raise ValueError("눈꺼풀 경계와 좌우 방향을 확인하세요.")
    side = indices[points[indices, 0] * sign > 0]
    if not len(side) or np.shape(target) != (2,) or not np.isfinite(target).all():
        raise ValueError("해당 눈의 경계와 관측 가능한 외안각 기준점이 필요합니다.")
    index = side[np.argmax(sign * points[side, 0])]
    origin, basis = camera
    projection = (origin + basis @ (points[index] * 1000))[:2]
    delta = projection - target
    if not np.isfinite(delta).all():
        raise ValueError("외안각 투영 좌표를 확인하세요.")
    return {
        "vertex": int(index),
        "targetPx": list(target),
        "projectedPx": projection.tolist(),
        "deltaPx": delta.tolist(),
        "errorPx": float(np.linalg.norm(delta)),
    }


def globe_exposure(skin, globe, camera_basis, center_mm, *, zoom):
    """속눈썹을 제외한 피부와 한쪽 안구의 가시 픽셀 수를 같은 정사각 창에서 비교한다."""
    from . import appearance

    basis = np.asarray(camera_basis, dtype=float)
    center = np.asarray(center_mm, dtype=float)
    if (
        basis.shape != (3, 3)
        or center.shape != (3,)
        or not np.isfinite(basis).all()
        or not np.isfinite(center).all()
        or np.linalg.matrix_rank(basis) != 3
        or not np.isfinite(zoom)
        or zoom <= 0
    ):
        raise ValueError("안구 검수 카메라와 확대 배율을 확인하세요.")
    for vertices, triangles in (skin, globe):
        if (
            vertices.ndim != 2
            or vertices.shape[1] != 3
            or not np.isfinite(vertices).all()
            or triangles.ndim != 2
            or triangles.shape[1] != 3
            or not len(triangles)
            or not np.issubdtype(triangles.dtype, np.integer)
            or triangles.min() < 0
            or triangles.max() >= len(vertices)
        ):
            raise ValueError("피부와 안구의 정점 및 삼각형을 확인하세요.")
    size = min(appearance.FRAME_IMAGE_SHAPE)
    points = np.vstack((skin[0], globe[0]))
    projected = (points * 1000 - center) @ basis.T
    projected[:, :2] = projected[:, :2] * zoom + size / 2
    eye_xy = projected[len(skin[0]) :, :2]
    if not len(eye_xy) or eye_xy.min() < 0 or eye_xy.max() >= size:
        raise ValueError("검수 창에 안구 전체가 들어오도록 배율과 중심을 조정하세요.")
    faces = np.vstack((skin[1], globe[1] + len(skin[0])))
    indices, _ = appearance.visible_triangle_samples(projected, faces)
    return int(np.count_nonzero(indices[:size, :size] >= len(skin[1])))
