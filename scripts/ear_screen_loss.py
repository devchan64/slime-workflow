"""같은 화면 위치에서 가시 삼각형의 투영 깊이가 변하는 양을 선형화한다."""

import numpy as np

MIN_PROJECTED_COSINE = 0.18


def depth_gradient(corners, displacement):
    """투영된 삼각형과 표본별 제어점 변위로 고정 픽셀의 깊이 미분을 구한다.

    모서리가 시선과 겹치는 면은 미분이 불안정해 제외한다. 가림 판정은 재렌더에서 갱신한다.
    """
    if (
        corners.ndim != 3
        or corners.shape[1:] != (3, 3)
        or displacement.ndim != 3
        or displacement.shape[0] != len(corners)
        or displacement.shape[2] != 3
    ):
        raise ValueError("가시 삼각형과 표본별 제어점의 투영 좌표를 확인하세요.")
    if not np.isfinite(corners).all() or not np.isfinite(displacement).all():
        raise ValueError("투영 좌표는 유한해야 합니다.")
    a, b, c = corners.transpose(1, 0, 2)
    normals = np.cross(b - a, c - a)
    length = np.linalg.norm(normals, axis=1)
    valid = abs(normals[:, 2]) > MIN_PROJECTED_COSINE * length
    plane = normals[valid] / normals[valid, 2, None]
    return valid, np.einsum("ijk,ik->ij", displacement[valid], plane)
