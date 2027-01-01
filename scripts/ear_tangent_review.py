"""수평 절단선에서 투영 방향이 바뀌는 모서리를 찾고 실제 가림을 검사한다."""

import numpy as np

from scripts.ear_section_trace import REAR_RIM_MARKS, REAR_SLOT, rising_edge
from scripts.ear_surface_tracks import occluded
from scripts.ear_view_limits import AXIS_EPSILON, projection_matrix
from scripts.review_ear_landmarks import (
    CENTERS,
    CROP_HALF,
    CROP_TOP,
    SIDE_POSTERIOR,
    SIDE_SLOT,
)
from workflow.domains.modeling_studio import depth_contours as dc

MAX_MATCH_PX = 2
DECIMALS = 8


def left_turns(triangles, height, axis):
    """절단선 두 선분의 공통 끝이 양쪽 이웃보다 왼쪽일 때만 남긴다."""
    following = np.roll(triangles, -1, axis=1)
    cross = (triangles[:, :, 1] < height) != (following[:, :, 1] < height)
    a, b = triangles[cross], following[cross]
    points = a + (b - a) * ((height - a[:, 1]) / (b[:, 1] - a[:, 1]))[:, None]
    segments = points.reshape(-1, 2, 3)
    delta = (segments[:, 1] - segments[:, 0]) @ axis
    left = np.where((delta > 0)[:, None], segments[:, 0], segments[:, 1])[
        abs(delta) > AXIS_EPSILON
    ]
    _, ids, counts = np.unique(
        left.round(DECIMALS), axis=0, return_index=True, return_counts=True
    )
    return left[ids[counts == 2]]


def tangent_rows(points, faces, views, frames):
    """두 시점의 같은 높이에서 관측한 메시 경계에 접점을 대응한다. 원화 표식은 선택에 쓰지 않는다."""
    projections = {i: projection_matrix(i, views[i]) for i in (SIDE_SLOT, REAR_SLOT)}
    for _, matrix in projections.values():
        if (
            np.any(abs(matrix[1, [0, 2]]) > AXIS_EPSILON)
            or abs(matrix[1, 1]) < AXIS_EPSILON
        ):
            raise ValueError("수평 카메라가 필요합니다.")
    origin, matrix = projections[SIDE_SLOT]
    triangles = points[faces[(points[faces, 0] < -0.055).any(axis=1)]] * 1000
    rows = []
    for y, target in SIDE_POSTERIOR:
        height = (CROP_TOP + y - origin[1]) / matrix[1, 1]
        rows.append({"sideRow": y, "heightMm": float(height), "sideTarget": target})
    for slot, key in ((SIDE_SLOT, "side"), (REAR_SLOT, "rear")):
        origin, matrix = projections[slot]
        projected = dc.project(points, slot, views[slot])
        center = CENTERS[slot] - CROP_HALF
        depth, mask = frames[slot][:2]
        groups = []
        for row in rows:
            height = row["heightMm"]
            line = round(origin[1] + matrix[1, 1] * height)
            band = np.s_[line, center : center + 2 * CROP_HALF]
            edge = rising_edge(depth[band], mask[band])
            turns = left_turns(triangles, height, matrix[0])
            columns = origin[0] + turns @ matrix[0] - center
            match = (
                abs(columns - edge[0]) <= MAX_MATCH_PX
                if edge
                else np.zeros(len(turns), bool)
            )
            groups.append(turns[match])
            row[key] = None
            if slot == REAR_SLOT:
                row["rearRow"] = line - CROP_TOP
        candidates = np.vstack(groups)
        screen = dc.project(candidates * 0.001, slot, views[slot])
        hidden = occluded(screen, projected, faces)
        cursor = 0
        for row, group in zip(rows, groups, strict=True):
            indices = np.flatnonzero(~hidden[cursor : cursor + len(group)]) + cursor
            cursor += len(group)
            if len(indices) == 1:
                idx = indices[0]
                row[key] = {
                    "pointMm": candidates[idx].tolist(),
                    "column": float(screen[idx, 0] - center),
                }
    marks, starts, _ = np.asarray(REAR_RIM_MARKS).T
    for row in rows:
        if row["side"]:
            row["sideErrorPx"] = row["side"]["column"] - row["sideTarget"]
        if row["rear"] and marks[0] <= row["rearRow"] <= marks[-1]:
            row["rearErrorPx"] = float(
                row["rear"]["column"] - np.interp(row["rearRow"], marks, starts)
            )
        if row["side"] and row["rear"]:
            row["separationMm"] = float(
                np.linalg.norm(
                    np.subtract(row["side"]["pointMm"], row["rear"]["pointMm"])
                )
            )
    return rows
