"""계산용 평면의 외곽과 구멍을 모두 복원한다. 원시 깊이 교선과 별개인 표시 경계다."""

import numpy as np
from scipy.ndimage import distance_transform_edt
from skimage.measure import find_contours

OUTLINES = "plane-loops.npz"
RAW_IMAGE = "depth-crossings.png"
INSET = 2
MAX_BORDER = 4
PROBE_ROWS = 8
MIN_JUMP_RATIO = 0.05
JUMP_FACTOR = 5


def detect_border(depth, mask):
    """가장자리에서 내부로 이동하며 최저 깊이 급변을 찾는다. 내부 단독 단차는 제외한다."""
    distance = distance_transform_edt(mask)
    samples = depth[mask]
    if not samples.size or not np.isfinite(samples).all():
        raise ValueError("유효한 깊이 표본이 필요합니다.")
    minima = [
        float(depth[distance > i].min())
        for i in range(PROBE_ROWS + 1)
        if distance.max() > i
    ]
    if len(minima) < PROBE_ROWS + 1:
        raise ValueError("경계와 내부 깊이를 비교할 표본 부족")
    jumps = np.diff(minima)
    threshold = max(
        float(np.ptp(samples)) * MIN_JUMP_RATIO,
        float(np.median(jumps[MAX_BORDER:])) * JUMP_FACTOR,
    )
    inset = 0
    for delta in jumps[:MAX_BORDER]:
        if delta <= threshold:
            break
        inset += 1
    if inset == MAX_BORDER and jumps[inset] > threshold:
        raise ValueError("경계 깊이 급변이 탐색 범위를 초과합니다.")
    return {
        "insetPx": inset,
        "minima": minima,
        "threshold": threshold,
        "minimum": minima[inset],
    }


def interior_minimum(depth, mask):
    """하한 추정만 내부 표본에서 수행한다. 실제 추출 영역은 자르지 않는다."""
    inside = distance_transform_edt(mask) > INSET
    if not inside.any():
        raise ValueError("깊이 하한을 측정할 내부 표본이 없습니다.")
    return float(depth[inside].min())


def loops(mask):
    """셀 중심 기준 반 픽셀 경계. 영상 끝과 닿은 면도 패딩에서 닫힌다."""
    result = [
        path[:, ::-1] - 1
        for path in find_contours(np.pad(mask, 1), 0.5, fully_connected="low")
    ]
    if not result or any(not np.array_equal(xy[0], xy[-1]) for xy in result):
        raise ValueError("평면 경계 복원 실패")
    return result


def build(packed, edges, curves, plans, source_masks, axis):
    outlines, links, stats = {}, {}, {}
    for prefix, plan in plans.items():
        mask = source_masks[prefix]
        rows = []
        lookup = {z: i for i, z in enumerate(plan.depths)}
        for level in plan.depths:
            rows.append({"depth": float(level), "pixels": 0, "planes": 0, "holes": 0})
        for name, keys in edges.items():
            if not name.startswith(prefix):
                continue
            col = axis(keys[0])
            depth = curves[keys[0]][0, col]
            row = rows[lookup[depth]]
            area = np.unpackbits(packed[name], axis=1, count=mask.shape[1]).astype(bool)
            if np.any(area & ~mask):
                raise ValueError("원화 마스크 밖의 면")
            paths = loops(area)
            row["pixels"] += int(area.sum())
            row["planes"] += 1
            row["holes"] += len(paths) - 1
            links[name] = []
            for index, xy in enumerate(paths):
                key = f"{name}_{index}"
                points = np.empty((len(xy), 3))
                points[:, col] = depth
                points[:, [2 - col, 1]] = xy
                outlines[key] = points
                links[name].append(key)
        previous = int(mask.sum())
        for row in rows:
            row["removed"] = previous - row["pixels"]
            if row["removed"] < 0 or not row["planes"]:
                raise ValueError("누락 또는 역전된 면적")
            previous = row["pixels"]
        stats[prefix] = {"maskPixels": int(mask.sum()), "levels": rows}
    return outlines, links, stats


SPARSE_GRID = "spaced-nine.png"
SPARSE_SIDE = "spaced-side.png"
DISPLAY_STEP = 8


def sparse_views(folder, full, groups, heights):
    """검수 그림만 양 끝과 8단계 간격으로 표시한다. 측정은 모든 단계에서 수행한다."""
    subset, positions = {}, {}
    for view, lines in groups.items():
        levels = np.unique([line.raw for line in lines])
        selected = set(levels[DISPLAY_STEP - 1 :: DISPLAY_STEP]) | {
            levels[0],
            levels[-1],
        }
        indices = [i for i, line in enumerate(lines) if line.raw in selected]
        subset[view] = [lines[i] for i in indices]
        positions[view] = [heights[view][i] for i in indices]
    full.grid(subset, positions).save(folder / SPARSE_GRID)
    full.grid(subset, positions, yaws=(-90, 90), pitches=(0,)).save(
        folder / SPARSE_SIDE
    )
