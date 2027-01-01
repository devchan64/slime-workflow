"""정합을 고정한 두상 검수. 형상 측정과 육안 판정은 별도로 기록한다."""
from copy import deepcopy

import numpy as np
from scipy.ndimage import binary_erosion
from scipy.spatial import cKDTree

from . import depth_contours, geometry, surface, local_depth

INTERVALS_MM = (1, 2, 4)
VIEW_COUNT = 8
MIN_INTERIOR = 64
WHOLE = "whole"


def distances(points, target, height):
    """각 점의 가장 가까운 상대 윤곽까지 거리. 상대 윤곽이 없으면 미측정이다."""
    if not len(points) or not len(target):
        return None
    return cKDTree(target).query(points)[0] * (100 / height)


def distribution(values):
    if not len(values):
        return None
    return dict(meanPct=float(np.mean(values)), p95Pct=float(np.percentile(values, 95)),
                maxPct=float(np.max(values)))


def boundary_metrics(left, right, region, height):
    # 영역을 먼저 자르면 사각형 경계가 가짜 윤곽으로 측정된다.
    a, b = [np.argwhere(region & mask & ~binary_erosion(mask)) for mask in (left, right)]
    forward = distances(a, b, height)
    return dict(referenceSamples=len(a), meshSamples=len(b),
                error=None if forward is None else distribution(
                    np.concatenate([forward, distances(b, a, height)])))


def contour_metrics(reference, mesh, valid, height, interval):
    """평행한 다른 높이의 선에 잘못 대응하지 않도록 각 등위면을 따로 비교한다."""
    low, high = np.percentile(reference[valid], [2, 98])
    first = int(np.ceil(low / interval))
    last = int(np.floor(high / interval))
    if last - first > 512:
        raise ValueError("깊이 단위가 mm인지 확인하세요.")
    samples = []
    missing = extra = matched = 0
    for level in range(first, last + 1):
        lines = []
        for depth in (reference, mesh):
            above = depth >= level * interval
            lines.append(np.argwhere(depth_contours.contour_lines(above, valid, 1)))
        left, right = lines
        if not len(left) or not len(right):
            missing += int(bool(len(left)))
            extra += int(bool(len(right)))
            continue
        matched += 1
        samples.extend([distances(left, right, height), distances(right, left, height)])
    return dict(intervalMm=interval, matched=matched, missing=missing, extra=extra,
                missingRatio=missing / (matched + missing) if matched + missing else None,
                error=distribution(np.concatenate(samples)) if samples else None)


def measure_view(reference, mesh, height, regions, *, calibrated=None, actual=None, landmarks=None, _baseline=None):
    """배경을 제외한 동일 좌표계의 마스크와 기준본에서 환산한 깊이(mm)를 받는다."""
    left, right = [np.asarray(mask, bool) for mask in (reference, mesh)]
    if left.ndim != 2 or left.shape != right.shape or not left.any() or not np.isfinite(height) or height <= 0:
        raise ValueError("원화 마스크, 투영 크기와 정수리부터 턱끝까지 높이를 확인하세요.")
    if (calibrated is None) != (actual is None):
        raise ValueError("깊이 비교에는 원화와 메시 깊이가 모두 필요합니다.")
    interior = binary_erosion(left & right, iterations=2)
    if calibrated is not None:
        for depth in (calibrated, actual):
            if depth.shape != left.shape or not np.isfinite(depth[interior]).all():
                raise ValueError("깊이맵 크기와 유효 영역을 확인하세요.")
    # 전체 가시 마스크가 같아야 경계 침식과 영역별 표본도 동일하다.
    reuse = _baseline is not None and np.array_equal(right, _baseline[0])
    metrics = {}
    for name, region in {**regions, WHOLE: np.ones_like(left)}.items():
        region = np.asarray(region, bool)
        if region.shape != left.shape or not (region & left).any():
            raise ValueError(f"{name} 원화 영역을 확인하세요.")
        valid = region & interior
        if reuse and (actual is None or np.array_equal(actual[valid], _baseline[1][valid])):
            metrics[name] = deepcopy(_baseline[2][name])
            continue
        record = dict(coverage=float(valid.sum() / (region & left).sum()),
                      boundary=boundary_metrics(left, right, region, height), depth=None)
        if calibrated is not None and valid.sum() >= MIN_INTERIOR:
            rows, cols = np.nonzero(valid)
            box = np.s_[rows.min():rows.max()+1, cols.min():cols.max()+1]
            residual = actual[valid] - calibrated[valid]
            record.update(depth=dict(biasMm=float(residual.mean()), maeMm=float(abs(residual).mean()),
                contours=[contour_metrics(calibrated[box], actual[box], valid[box], height, step)
                          for step in INTERVALS_MM]))
        metrics[name] = record
    points = {}
    for name, pair in (landmarks or {}).items():
        values = np.asarray(pair, float)
        if values.shape != (2, 2) or not np.isfinite(values).all():
            raise ValueError(f"{name} 원화와 투영 기준점이 필요합니다.")
        points[name] = float(np.linalg.norm(values[0] - values[1]) * 100 / height)
    return dict(
        iou=float((left & right).sum() / (left | right).sum()),
        regions=metrics,
        landmarkErrorPct=points or None,
    )


def review_mesh(glb, part, views, references):
    """단일 두상 파트의 원본 또는 surface.preview 결과를 고정된 8개 카메라로 평가한다."""
    if len(views) != VIEW_COUNT or len(references) != VIEW_COUNT:
        raise ValueError("여덟 방향 모두 필요합니다.")
    vertices, faces = surface.read_part(geometry.parse_binary_model(glb), part)[2:4]
    return review_batch([vertices], faces, views, references)[0]


def review_batch(candidates, faces, views, references):
    """동일 토폴로지의 월드 좌표(m)를 시점별로 평가한다. 한 시점의 버퍼만 보관한다."""
    if not len(candidates) or len(views) != VIEW_COUNT or len(references) != VIEW_COUNT:
        raise ValueError("후보와 여덟 방향이 모두 필요합니다.")
    points = [np.asarray(item, dtype=float) for item in candidates]
    base = points[0]
    if (
        base.ndim != 2
        or base.shape[1] != 3
        or any(
            item.shape != base.shape or not np.isfinite(item).all() for item in points
        )
    ):
        raise ValueError("모든 후보의 유한한 정점 좌표와 개수를 확인하세요.")
    editable = np.zeros(len(base), dtype=bool)
    for item in points[1:]:
        editable |= (base != item).any(1)
    reusable = editable.any() and not editable[faces].any(1).all()
    results = [[] for _ in points]
    for index, (view, reference) in enumerate(zip(views, references)):
        if view["slot"] != index:
            raise ValueError("시점 순서를 확인하세요.")
        cache = (
            local_depth.LocalDepth(base, faces, editable, index, view)
            if reusable
            else None
        )
        baseline = None
        for vertices, records in zip(points, results):
            if cache is None:
                depth, mask, _, _ = depth_contours.rasterize(
                    vertices, faces, index, view
                )
            else:
                depth, mask, _, _ = cache.rasterize(vertices)
            record = _measure_projection(
                vertices, depth, mask, index, view, reference, baseline
            )
            records.append(record)
            if cache is not None and baseline is None:
                baseline = (mask, depth, record["regions"])
    return [_summarize_review(records) for records in results]


def _measure_projection(vertices, depth, mask, index, view, reference, baseline):
    projected = depth_contours.project(vertices, index, view)
    landmarks = {}
    for name, (point, vertex) in reference.get("anchors", {}).items():
        if not isinstance(vertex, int) or not 0 <= vertex < len(vertices):
            raise ValueError(f"{name} 정점 인덱스를 확인하세요.")
        landmarks[name] = (point, projected[vertex, :2])
    calibrated = reference.get("calibrated")
    return measure_view(
        reference["mask"],
        mask,
        reference["height"],
        reference["regions"],
        actual=depth if calibrated is not None else None,
        calibrated=calibrated,
        landmarks=landmarks,
        _baseline=baseline,
    )


def _summarize_review(results):
    for record in results:
        record["flags"] = review_flags(record)
    scores = [record["iou"] for record in results]
    return dict(meanIoU=float(np.mean(scores)), worstSlot=int(np.argmin(scores)), views=results)


# 육안 대조를 시작할 때 쓰는 잠정 경보값이다. 채택 판정에는 사용하지 않는다.
IOU_FLOOR = .95
BOUNDARY_P95_PCT = 2.
LANDMARK_PCT = 1.5
MIN_COVERAGE = .65
MAX_MISSING = .2


def review_flags(record):
    """측정 불가와 큰 편차를 분리해 재검할 시점·영역을 찾는다."""
    flags = []
    if record["iou"] < IOU_FLOOR:
        flags.append("실루엣 확인")
    if not record["landmarkErrorPct"]:
        flags.append("기준점 미측정")
    for name, error in (record["landmarkErrorPct"] or {}).items():
        if error > LANDMARK_PCT:
            flags.append(f"{name} 위치 확인")
    for name, region in record["regions"].items():
        boundary = region["boundary"]
        if boundary["referenceSamples"] and not boundary["meshSamples"]:
            flags.append(f"{name} 외곽 누락")
        if boundary["meshSamples"] and not boundary["referenceSamples"]:
            flags.append(f"{name} 추가 외곽")
        if boundary["error"] and boundary["error"]["p95Pct"] > BOUNDARY_P95_PCT:
            flags.append(f"{name} 외곽 확인")
        if region["coverage"] < MIN_COVERAGE:
            flags.append(f"{name} 가시 범위 부족")
        if region["depth"] is None:
            flags.append(f"{name} 깊이 미측정")
            continue
        alerts = 0
        for level in region["depth"]["contours"]:
            if level["error"] is None:
                flags.append(f"{name} {level['intervalMm']}mm 등고선 대응 없음")
            elif level["missingRatio"] > MAX_MISSING or level["error"]["p95Pct"] > BOUNDARY_P95_PCT:
                alerts += 1
        if alerts >= 2:
            flags.append(f"{name} 여러 간격에서 등고선 편차")
    return flags


# r27.1 고정 카메라의 눈 창. 정면 양쪽과 사선·측면의 가까운 눈을 측정한다.
EYE_WINDOWS = ((0, 125), (0, 212), (1, 175), (2, 258), (6, 78), (7, 152))
EYE_RED_THRESHOLD = 155


def eye_ink_overlap(sheet):
    """RGB 비교표의 눈매와 홍채 어두운 영역을 합쳐 비교한다. 형상 등급으로 쓰지 않는다."""
    if sheet.shape != (8 * 414, 3 * 414, 3) or sheet.dtype != np.uint8:
        raise ValueError("414px 8방향 RGB 원화·무채색·정점색 비교표가 필요합니다.")
    results = []
    for slot, left in EYE_WINDOWS:
        rows = sheet[slot * 414 + 171 : slot * 414 + 210]
        ref = rows[:, left:left + 77, 0] < EYE_RED_THRESHOLD
        model = rows[:, 828 + left:828 + left + 77, 0] < EYE_RED_THRESHOLD
        intersection = np.count_nonzero(ref & model)
        union = np.count_nonzero(ref | model)
        ratio = intersection / union if ref.any() else None
        results.append({"slot": slot, "left": left, "inkIoU": ratio})
    return results


def section_dents(depth, visible, region, radius=6):
    """가까울수록 큰 깊이에서 양끝 평균보다 먼 정도를 입력 단위로 구한다.

    중심만 검사 영역으로 제한한다. 배경을 가로지르는 선분은 제외한다.
    같은 전경 안의 가림 경계와 실제 패임은 다른 각도에서 구분해야 한다.
    """
    if depth.ndim != 2 or depth.shape != visible.shape or depth.shape != region.shape:
        raise ValueError("깊이와 가시성 및 검사 영역의 크기를 확인하세요.")
    if not isinstance(radius, int) or radius < 1:
        raise ValueError("단면 반경은 양의 정수여야 합니다.")
    diagonal = max(1, round(radius / np.sqrt(2)))
    valid = visible.astype(bool) & np.isfinite(depth)
    y, x = np.nonzero(valid & region.astype(bool))
    samples = []
    for dx, dy in ((radius, 0), (0, radius), (diagonal, diagonal), (diagonal, -diagonal)):
        inside = ((x >= dx) & (x < depth.shape[1] - dx)
                  & (y >= abs(dy)) & (y < depth.shape[0] - abs(dy)))
        xx, yy = x[inside], y[inside]
        clear = np.ones(len(xx), dtype=bool)
        steps = max(dx, abs(dy))
        for step in range(1, steps + 1):
            sx, sy = step * dx // steps, step * dy // steps
            clear &= valid[yy + sy, xx + sx] & valid[yy - sy, xx - sx]
        xx, yy = xx[clear], yy[clear]
        midpoint = depth[yy + dy, xx + dx] * .5 + depth[yy - dy, xx - dx] * .5
        samples.append(np.maximum(0, midpoint - depth[yy, xx]))
    gaps = np.concatenate(samples)
    if not gaps.size:
        return None
    return dict(samples=int(gaps.size), p95=float(np.percentile(gaps, 95)), maximum=float(gaps.max()))


PROFILE_EYE_CENTERS = {2: 302, 6: 108}
DARK_EYE_GREEN_LIMIT = 132


def profile_eye_overlap(reference, render, slot):
    """r27.1의 고정 측면 창에서 홍채와 속눈썹을 포함한 어두운 영역을 비교한다."""
    if slot not in PROFILE_EYE_CENTERS:
        raise ValueError("정합 측면 슬롯 2 또는 6이 필요합니다.")
    if reference.shape != (414, 414, 3) or render.shape != reference.shape:
        raise ValueError("414px RGB 검수 창이 필요합니다.")
    center = PROFILE_EYE_CENTERS[slot]
    region = np.s_[186:204, center - 13:center + 13, 1]
    target = reference[region] < DARK_EYE_GREEN_LIMIT
    actual = render[region] < DARK_EYE_GREEN_LIMIT
    if not target.any():
        return None
    width_delta = np.abs(actual.sum(axis=1) - target.sum(axis=1))
    return dict(
        overlap=float((target & actual).sum() / (target | actual).sum()),
        widthMaePx=float(width_delta.mean()),
        referenceAreaPx=int(target.sum()),
        modelAreaPx=int(actual.sum()),
    )


EYE_BAND_CENTERS = {0: 155, 1: 222, **PROFILE_EYE_CENTERS, 7: 188}


def eye_band_errors(reference, render, slot):
    """r27.1의 가까운 눈 한쪽에서 어두운 윗선과 밝은 흰자의 투영 폭 오차를 구한다.

    RGB에서 분리한 가시 영역이므로 실제 눈꺼풀의 해부학적 두께와 구별한다.
    """
    if slot not in EYE_BAND_CENTERS:
        raise ValueError("눈이 보이는 정면, 앞 사선, 측면 슬롯을 선택하세요.")
    if reference.shape != (414, 414, 3) or render.shape != reference.shape:
        raise ValueError("414px RGB 검수 창이 필요합니다.")
    center = EYE_BAND_CENTERS[slot]
    lid = slice(18, 34) if slot in PROFILE_EYE_CENTERS else slice(10, 23)

    def widths(image):
        crop = image[165:215, center - 40:center + 40]
        if slot in (6, 7):
            crop = crop[:, ::-1]
        red, green, blue = crop.astype(float).transpose(2, 0, 1)
        line = green < 97
        sclera = (blue > 132) & (green > 155) & (red - blue < 70)
        return line[:23, lid].sum(0), sclera[20:39, 5:36].sum(1)

    line, white = widths(reference)
    if not line.any() or not white.any():
        return None
    actual_line, actual_white = widths(render)
    return dict(
        upperLineMaePx=float(np.abs(actual_line - line).mean()),
        scleraMaePx=float(np.abs(actual_white - white).mean()),
    )


def rear_ear_spacing(frame):
    """r27.1 후면 정합 창에서 귀 뒤 두 명암선 사이의 간격을 잰다. 한 골만 보이는 행은 제외한다."""
    if frame.shape != (414, 414, 3):
        raise ValueError("414px 정사각형 후면 RGB 렌더가 필요합니다.")
    samples = []
    for side in (frame, frame[:, ::-1]):
        spacing = []
        for y in range(195, 241):
            green = side[y, :, 1].astype(float)
            anchor = round(80 + .28 * (y - 220))
            outer = anchor - 7 + green[anchor - 7:anchor + 7].argmin()
            root = anchor + 8 + green[anchor + 8:anchor + 23].argmin()
            contrast = green[outer:root].max() - max(green[outer], green[root])
            if contrast > 4:
                spacing.append(root - outer)
        samples.append({
            "rows": len(spacing),
            "medianPx": float(np.median(spacing)) if spacing else None,
        })
    return samples
