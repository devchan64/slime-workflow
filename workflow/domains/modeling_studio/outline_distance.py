"""검수 영역의 닫힌 외곽선을 같은 픽셀 좌표계에서 양방향으로 비교한다."""

import numpy as np
from scipy.spatial import cKDTree


def sample_outline(vertices, spacing: float = 0.25) -> np.ndarray:
    """점 밀도가 결과에 영향을 주지 않도록 둘레를 등간격으로 표본화한다."""
    points = np.asarray(vertices, dtype=float)
    if (
        points.ndim != 2
        or points.shape[1] != 2
        or len(points) < 3
        or not np.isfinite(points).all()
    ):
        raise ValueError("유한한 2차원 외곽점이 3개 이상 필요합니다.")
    if not np.isfinite(spacing) or spacing <= 0:
        raise ValueError("표본 간격은 양수여야 합니다.")
    closed = np.vstack((points, points[0]))
    arc = np.r_[0, np.linalg.norm(np.diff(closed, axis=0), axis=1).cumsum()]
    count = np.ceil(arc[-1] / spacing)
    if not 0 < count <= 100000 or np.linalg.matrix_rank(points - points[0]) < 2:
        raise ValueError("외곽선의 면적과 표본 수를 확인하세요.")
    distances = np.linspace(0, arc[-1], max(3, int(count)), endpoint=False)
    return np.column_stack([np.interp(distances, arc, column) for column in closed.T])


def compare_outlines(reference, candidate) -> dict:
    """가장 먼 점의 좌표는 해당 방향의 출발점과 상대 윤곽 위의 대응점 순이다."""
    source = sample_outline(reference)
    target = sample_outline(candidate)

    def directed(a, b):
        distance, index = cKDTree(b).query(a)
        worst = int(distance.argmax())
        return dict(
            meanPx=float(distance.mean()),
            p95Px=float(np.percentile(distance, 95)),
            maxPx=float(distance[worst]),
            point=a[worst].tolist(),
            nearest=b[index[worst]].tolist(),
        )

    missing = directed(source, target)
    extra = directed(target, source)
    return dict(
        referenceToMesh=missing,
        meshToReference=extra,
        meanPx=(missing["meanPx"] + extra["meanPx"]) / 2,
    )


def visible_outline(face_buffer, region_faces, scale: float = 1.0) -> np.ndarray:
    """전체 장면의 깊이 판정 후 보이는 부위만 추출한다. 배경은 -1이다."""
    import cv2

    faces = np.asarray(face_buffer)
    selected = np.asarray(region_faces)
    if (
        faces.ndim != 2
        or faces.dtype.kind != "i"
        or selected.ndim != 1
        or selected.dtype != bool
    ):
        raise ValueError("삼각형 번호 영상과 부위 선택 배열을 확인하세요.")
    if (
        not np.isfinite(scale)
        or scale <= 0
        or np.any(faces < -1)
        or np.any(faces >= len(selected))
    ):
        raise ValueError("확대 배율 또는 삼각형 번호가 범위를 벗어났습니다.")
    mask = np.zeros(faces.shape, np.uint8)
    valid = faces >= 0
    mask[valid] = selected[faces[valid]]
    if mask.size == 0 or not mask.any():
        raise ValueError("해당 부위가 보이지 않습니다.")
    if mask[[0, -1]].any() or mask[:, [0, -1]].any():
        raise ValueError("부위가 잘렸습니다. 검수 영역을 넓혀 주세요.")
    curves, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if len(curves) != 1 or cv2.contourArea(curves[0]) <= 0:
        raise ValueError("외곽선이 분리되었거나 면적이 없습니다.")
    return curves[0][:, 0] / scale
