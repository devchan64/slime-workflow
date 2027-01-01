"""r27.1 원화와 스킨 적용 후 안구의 가시 영역을 같은 좌표계에서 비교한다."""

import cv2
import numpy as np
from . import appearance, depth_contours, head_sheet

PARTS = (0, 1, 2, 8, 9)
ZOOM = 4
WIDTH = 96
HEIGHT = 60
TOP = 165
# r27.1 원화에서 눈꺼풀 안쪽을 따라 직접 표시한 점. 단위는 잘라낸 원화의 px이다.
CROPS = [(0, 150), (0, 264), (1, 214), (1, 333), (7, 80), (7, 194)]
MARKS = [
    [
        (22, 25),
        (27, 20),
        (36, 16),
        (49, 14),
        (60, 15),
        (67, 20),
        (73, 28),
        (76, 37),
        (64, 40),
        (52, 42),
        (39, 41),
        (30, 38),
        (25, 33),
    ],
    [
        (22, 37),
        (25, 28),
        (31, 20),
        (39, 15),
        (51, 14),
        (63, 17),
        (71, 21),
        (75, 25),
        (72, 32),
        (66, 37),
        (56, 41),
        (45, 42),
        (32, 40),
    ],
    [
        (22, 23),
        (29, 18),
        (41, 14),
        (53, 12),
        (64, 13),
        (71, 17),
        (77, 25),
        (79, 35),
        (67, 39),
        (54, 41),
        (42, 40),
        (31, 36),
        (25, 30),
    ],
    [
        (10, 36),
        (12, 28),
        (17, 20),
        (24, 15),
        (32, 13),
        (39, 15),
        (43, 19),
        (44, 25),
        (41, 34),
        (35, 40),
        (27, 41),
        (18, 39),
    ],
    [
        (39, 25),
        (40, 20),
        (45, 17),
        (50, 16),
        (58, 18),
        (65, 23),
        (71, 30),
        (74, 38),
        (65, 41),
        (54, 43),
        (46, 42),
        (42, 38),
    ],
    [
        (12, 37),
        (15, 29),
        (21, 21),
        (31, 14),
        (42, 13),
        (55, 16),
        (65, 20),
        (70, 23),
        (67, 29),
        (60, 35),
        (50, 40),
        (38, 43),
        (25, 41),
    ],
]


def reference(index):
    result = np.zeros((HEIGHT * ZOOM, WIDTH * ZOOM), np.uint8)
    cv2.fillPoly(result, [np.array(MARKS[index], np.int32) * ZOOM], 1)
    return result.astype(bool)


def exposure(parts, index, views):
    """피부·안구·속눈썹의 가림 순서를 계산한다. 재질과 정점색은 판정에 사용하지 않는다."""
    slot, x = CROPS[index]
    coords = []
    faces = []
    labels = []
    count = 0
    start = (appearance.FRAME_IMAGE_SHAPE[0] - head_sheet.SIZE) // 2
    for part, (points, triangles) in zip(PARTS, parts):
        screen = depth_contours.project(points, slot, views[slot])
        screen[:, :2] = (
            screen[:, :2] - [x - WIDTH // 2, start + TOP] + 0.5
        ) * ZOOM - 0.5
        corners = screen[triangles, :2]
        visible = (corners.max(1) >= 0).all(1) & (
            corners.min(1) < np.array([WIDTH, HEIGHT]) * ZOOM
        ).all(1)
        coords.append(screen)
        faces.append(triangles[visible] + count)
        labels.append(np.full(visible.sum(), part))
        count += len(points)
    if not any(len(f) for f in faces):
        raise ValueError("눈 검수 영역에 삼각형이 없습니다.")
    ids = depth_contours.visible_triangle_samples(np.vstack(coords), np.vstack(faces))[
        0
    ][: HEIGHT * ZOOM, : WIDTH * ZOOM]
    return (ids >= 0) & np.isin(np.concatenate(labels)[ids], (1, 2))


def score(actual, target):
    y, x = np.where(actual)
    if not x.size:
        raise ValueError("개안 상태에서 안구가 보이지 않습니다.")
    return dict(
        iou=float((actual & target).sum() / (actual | target).sum()),
        widthPx=float(np.ptp(x) / ZOOM),
        heightPx=float(np.ptp(y) / ZOOM),
        areaPx=float(len(x) / ZOOM**2),
    )


def inner_corner_iou(actual, target, index):
    """원화 눈 폭의 코 쪽 20%만 고정해 전체 눈 윤곽 개선에 가려진 퇴행을 확인한다."""
    columns = np.flatnonzero(target.any(axis=0))
    if not columns.size or not 0 <= index < len(CROPS):
        raise ValueError("원화의 눈 윤곽과 시점 순서를 확인하세요.")
    width = np.ptp(columns)
    x = np.arange(target.shape[1])
    # CROPS는 각 시점에서 화면 왼쪽, 오른쪽 눈 순서다.
    area = (
        x >= columns[-1] - width * 0.2
        if index % 2 == 0
        else x <= columns[0] + width * 0.2
    )
    return float((actual & target & area).sum() / ((actual | target) & area).sum())


def compare_openings(blob, views):
    """정면과 앞 사선의 두 눈을 속눈썹 포함·제외로 각각 검사한다."""
    from . import face_motion_review, geometry

    model = geometry.parse_binary_model(blob, readonly=True)
    posed, _ = face_motion_review.pose(model, np.zeros(8))
    parts = [posed[index] for index in PARTS]
    rows = []
    for index, (slot, center) in enumerate(CROPS):
        target = reference(index)
        actual = exposure(parts, index, views)
        uncovered = exposure(parts[:3], index, views)
        rows.append(
            dict(
                slot=slot,
                centerX=center,
                iou=score(actual, target)["iou"],
                cornerIoU=inner_corner_iou(actual, target, index),
                noLashesIoU=score(uncovered, target)["iou"],
            )
        )
    return rows
