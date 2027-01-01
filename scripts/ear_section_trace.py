"""r27.1 측면에서 두피→귀 깊이 급변 후보를 찾고 뒤사선에서 같은 점의 가림을 확인한다."""

import numpy as np
from scipy.signal import find_peaks
from scripts.ear_surface_tracks import sample_target
from scripts.review_ear_landmarks import (
    CENTERS,
    SIDE_SLOT,
    CROP_TOP,
    CROP_HALF,
    SIDE_POSTERIOR,
)

REAR_SLOT = 3
MIN_STEP_MM = 3.0


def rising_edge(depth, mask):
    """인접한 두 유효 픽셀만 비교한다. 완만한 경사나 배경 경계는 누락으로 남긴다."""
    delta = np.diff(depth)
    valid = mask[:-1] & mask[1:] & np.isfinite(delta) & (delta >= MIN_STEP_MM)
    if not valid.any():
        return None
    index = int(np.argmax(np.where(valid, delta, -np.inf)))
    return index + 1, float(delta[index])


def trace(frame, projected, faces, ref, valid):
    depth, mask, _, corners, weights = frame
    left = CENTERS[SIDE_SLOT] - CROP_HALF
    band = slice(left, CENTERS[SIDE_SLOT])
    rows, samples, errors = [], [], []
    for y, target in SIDE_POSTERIOR:
        line = CROP_TOP + y
        edge = rising_edge(depth[line, band], mask[line, band])
        if edge is None:
            continue
        x, jump = edge
        pixel = line, left + x
        samples.append(weights[pixel] @ projected[corners[pixel]])
        errors.append(abs(x - target))
        rows.append(dict(row=y, reference=target, actual=x, jumpMm=jump))
    if rows:
        hidden, usable, residual = sample_target(
            np.array(samples), projected, faces, ref, valid
        )
        for i, row in enumerate(rows):
            row.update(
                rearHidden=bool(hidden[i]),
                rearResidualMm=float(residual[i]) if usable[i] else None,
            )
    return dict(
        rows=rows,
        missing=len(SIDE_POSTERIOR) - len(rows),
        maePx=float(np.mean(errors)) if errors else None,
    )


# r27.1 뒤사선 귀 확대 원화에서 읽은 바깥쪽 시작선과 이륜 안쪽 음영 경계.
# 피부 명암을 사용한 근사 표식이며 직접적인 3D 변위 목표로 사용하지 않는다.
REAR_RIM_MARKS = (
    (55, 92, 116),
    (65, 83, 110),
    (75, 80, 107),
    (85, 77, 105),
    (95, 77, 105),
    (105, 78, 108),
    (115, 82, 108),
)
REAR_START = 50
REAR_STOP = 134


def rear_band(depth, mask):
    """두피와 이륜 사이의 상승과 그 뒤 하강을 순서대로 찾는다. 끊긴 행은 제외한다."""
    start = rising_edge(depth, mask)
    if start is None:
        return None
    left = start[0]
    end = rising_edge(-np.asarray(depth[left:], float), mask[left:])
    if end is None:
        return None
    right = left + end[0]
    if (
        not np.all(mask[left : right + 1])
        or not np.isfinite(depth[left : right + 1]).all()
    ):
        return None
    return left, right


def drop_evidence(frame, line, start, stop):
    """최대 낙차 앞에 다른 면이 끝나는 경우 그 위치와 양쪽의 절대 X·Y·Z 표본을 남긴다."""
    depth, mask = frame[:2]
    band = np.s_[line, start : stop + 1]
    values = np.asarray(depth[band], float)
    valid = mask[band] & np.isfinite(values)
    edges = np.flatnonzero(valid[:-1] & valid[1:] & (np.diff(values) <= -MIN_STEP_MM))
    evidence = []
    for index in edges:
        col = start + int(index)
        points = None
        if len(frame) >= 3:
            points = frame[2][line, col : col + 2].tolist()
        evidence.append(
            dict(
                column=col + 1 - (CENTERS[REAR_SLOT] - CROP_HALF),
                dropMm=float(values[index] - values[index + 1]),
                absXyzMm=points,
            )
        )
    return evidence


# r27.1 뒤사선 원화의 중간 음영선. 실제 홈 깊이나 채택 기준으로 쓰지 않는다.
FOLD_MARKS = {55: 96, 65: 93, 75: 91, 85: 90, 95: 90, 105: 91, 115: 93}
MIN_PROMINENCE_MM = 0.4
MIN_WIDTH_PX = 2


def inner_fold(profile, start, reference):
    """첫 가림 경계 안에서 양쪽이 높아지는 홈을 찾는다. 원화 위치는 검출 후에만 사용한다."""
    values = np.asarray(profile, float)
    if not np.isfinite(values).all() or np.any(np.abs(np.diff(values)) >= MIN_STEP_MM):
        return None
    peaks, info = find_peaks(-values, prominence=MIN_PROMINENCE_MM, width=MIN_WIDTH_PX)
    if not len(peaks):
        return None
    index = int(np.argmax(info["prominences"]))
    column = start + int(peaks[index])
    return dict(
        column=column,
        offsetPx=column - reference,
        prominenceMm=float(info["prominences"][index]),
        candidates=len(peaks),
    )


def rear_width(frame):
    """고정 뒤사선 화면에서 위치와 폭을 분리한다. 양쪽 경계가 같이 이동하면 폭 오차만으로 검출되지 않는다."""
    depth, mask = frame[:2]
    left = CENTERS[REAR_SLOT] - CROP_HALF + REAR_START
    rows = []
    for y, start, stop in REAR_RIM_MARKS:
        crop = np.s_[CROP_TOP + y, left : left + REAR_STOP - REAR_START]
        pair = rear_band(depth[crop], mask[crop])
        if pair is None:
            continue
        a, b = (pos + REAR_START for pos in pair)
        origin = left - REAR_START
        drops = drop_evidence(frame, CROP_TOP + y, origin + a, origin + b)
        limit = drops[0]["column"] if drops else b
        profile = depth[CROP_TOP + y, origin + a : origin + limit]
        rows.append(
            dict(
                row=y,
                foldReference=FOLD_MARKS[y],
                innerFold=inner_fold(profile, a, FOLD_MARKS[y]),
                reference=[start, stop],
                dropsThroughSelected=drops,
                firstDropPx=drops[0]["column"] if drops else None,
                startErrorPx=a - start,
                stopErrorPx=b - stop,
                actual=[a, b],
                widthErrorPx=(b - a) - (stop - start),
                centerErrorPx=((b + a) - (stop + start)) / 2,
            )
        )
    offsets = [
        abs(row["innerFold"]["offsetPx"])
        for row in rows
        if row["innerFold"] is not None
    ]
    return dict(
        rows=rows,
        foldMatched=len(offsets),
        foldMissing=len(FOLD_MARKS) - len(offsets),
        foldMaePx=float(np.mean(offsets)) if offsets else None,
        earlierDropRows=[
            r["row"]
            for r in rows
            if r["firstDropPx"] is not None and r["firstDropPx"] != r["actual"][1]
        ],
        matched=len(rows),
        missing=len(REAR_RIM_MARKS) - len(rows),
        widthMaePx=float(np.mean([abs(row["widthErrorPx"]) for row in rows]))
        if rows
        else None,
        centerMaePx=float(np.mean([abs(row["centerErrorPx"]) for row in rows]))
        if rows
        else None,
    )
