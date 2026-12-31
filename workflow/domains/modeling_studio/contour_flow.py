"""가림을 제외한 가시 표면의 등고선 흐름과 반복되는 닫힌 선을 찾는다."""
import cv2
import numpy as np

FLOW = "contourFlow"
ANOMALY = "contourAnomaly"
LANDMARKS = "contourLandmarks"
COMPARE = "contourCompare"
STEPS = (2, 5, 10)
LEVELS = (.3, .5, .7)
KERNEL = np.ones((3, 3), np.uint8)
MAX_LOOPS = 256
RIDGE = "ridge"
VALLEY = "valley"
PROTECTED = "protected"
REVIEW = "review"


def region_properties(mask):
    y, x = np.nonzero(mask)
    if len(x) < 4:
        return None
    points = np.stack((x, y), axis=1)
    values, vectors = np.linalg.eigh(np.cov(points.T))
    direction = np.degrees(np.arctan2(*vectors[::-1, 1])) % 180
    aspect = np.sqrt((values[1] + .08333) / (values[0] + .08333))
    return dict(area=len(x), center=points.mean(0).tolist(), aspect=float(aspect),
                degrees=float(direction) if aspect > 1.05 else None)


def normalized_regions(depth, valid):
    low, high = np.percentile(depth[valid], [5, 95])
    if high - low <= 1e-8:
        return []
    return [valid & (depth >= low + level * (high - low)) for level in LEVELS]


def compare_regions(actual, estimate, valid):
    """같은 부위와 가시 범위에서 독립 정규화한 상대 깊이 영역을 비교한다."""
    if valid.sum() < 16:
        return []
    result = []
    for level, left, right in zip(LEVELS, normalized_regions(actual, valid),
                                 normalized_regions(estimate, valid)):
        a, b = region_properties(left), region_properties(right)
        if not a or not b:
            continue
        delta = None
        if a["degrees"] is not None and b["degrees"] is not None:
            delta = abs((a["degrees"] - b["degrees"] + 90) % 180 - 90)
        edge_a = left & ~cv2.erode(left.astype(np.uint8), KERNEL).astype(bool)
        edge_b = right & ~cv2.erode(right.astype(np.uint8), KERNEL).astype(bool)
        if not edge_a.any() or not edge_b.any():
            continue
        distances = [cv2.distanceTransform((~target).astype(np.uint8), cv2.DIST_L2, 5)[source]
                     for source, target in ((edge_a, edge_b), (edge_b, edge_a))]
        result.append(dict(level=level, mesh=a, reference=b, angleGap=delta,
                           centerGapPx=float(np.linalg.norm(np.subtract(a["center"], b["center"]))),
                           iou=float((left & right).sum() / (left | right).sum()),
                           curveGapPx=float(np.concatenate(distances).mean())))
    return result


def closed_loops(depth, valid, step):
    """경계와 닿는 폐곡선은 제외한다. 돌출과 함몰을 각각 상위·하위 집합으로 찾는다."""
    interior = cv2.erode(valid.astype(np.uint8), KERNEL, borderValue=0).astype(bool)
    low, high = float(depth[valid].min()), float(depth[valid].max())
    if (high - low) / step > 1000:
        raise ValueError("등고선 탐색 범위를 좁히세요.")
    loops = []
    for level in np.arange(np.floor(low / step) + 1, np.ceil(high / step)) * step:
        for kind, side in ((RIDGE, depth >= level), (VALLEY, depth <= level)):
            contours, _ = cv2.findContours((side & valid).astype(np.uint8), cv2.RETR_EXTERNAL,
                                           cv2.CHAIN_APPROX_NONE)
            for contour in contours:
                area = cv2.contourArea(contour)
                if area < 3 or not interior[tuple(contour[:, 0, ::-1].T)].all():
                    continue
                moments = cv2.moments(contour)
                loops.append(dict(kind=kind, levelMm=float(level), areaPx=area,
                                  center=[moments["m10"] / area, moments["m01"] / area]))
                if len(loops) >= MAX_LOOPS:
                    return loops
    return loops


def ridge_samples(depth, interior, protected):
    """주곡률 방향의 기울기가 0에 가까운 가시 표면에서 서로 떨어진 능선과 골 표본을 뽑는다."""
    y, x = np.nonzero(interior)
    if not len(y):
        return []
    dy, dx = np.gradient(depth.astype(float))
    yy, yx = np.gradient(dy)
    xy, xx = np.gradient(dx)
    mixed = (xy + yx) / 2
    matrix = np.stack([xx, mixed, mixed, yy], axis=-1)[y, x].reshape(-1, 2, 2)
    values, directions = np.linalg.eigh(matrix)
    selected = abs(values).argmax(axis=1)
    index = np.arange(len(x))
    strongest = values[index, selected]
    axis = directions[index, :, selected]
    slope = dx[y, x] * axis[:, 0] + dy[y, x] * axis[:, 1]
    eligible = (abs(strongest) > .05) & (abs(slope) <= .5 * abs(strongest))
    occupied = np.zeros_like(interior)
    result = []
    for k in np.argsort(-abs(strongest)):
        if not eligible[k] or occupied[y[k], x[k]]:
            continue
        u, v = int(x[k]), int(y[k])
        result.append(dict(kind=RIDGE if strongest[k] < 0 else VALLEY, center=[u, v],
                           secondDerivative=float(strongest[k]),
                           status=PROTECTED if protected[v, u] else REVIEW))
        occupied[max(0, v-4):v+5, max(0, u-4):u+5] = True
        if len(result) == 32:
            break
    return result


def inspect(depth, valid, protected):
    if valid.sum() < 16:
        raise ValueError("가시 표면 표본이 부족합니다.")
    interior = cv2.erode(valid.astype(np.uint8), KERNEL, iterations=2, borderValue=0).astype(bool)
    dy, dx = np.gradient(depth.astype(float))
    magnitude = np.hypot(dx, dy)
    stable = interior & (magnitude > .01)
    theta = np.arctan2(dy, dx)
    directions = np.mod(np.degrees(theta[stable]) + 90, 180)
    histogram = np.histogram(directions, bins=12, range=(0, 180))[0]
    # 인접 기울기 방향의 원형 차이를 사용해 ±π에서 생기는 거짓 급변을 피한다.
    turns = []
    for axis in (0, 1):
        adjacent = stable & np.roll(stable, 1, axis)
        turns.extend(np.degrees(np.arccos(np.clip(np.cos(theta - np.roll(theta, 1, axis))[adjacent], -1, 1))))
    flow, loops = [], []
    for step in STEPS:
        found = closed_loops(depth, valid, step)
        loops.extend(dict(item, step=step) for item in found)
        flow.append(dict(stepMm=step, loops=len(found), truncated=len(found) == MAX_LOOPS,
                         spacingPx=np.percentile(step / magnitude[stable], [10, 50, 90]).tolist()
                         if stable.any() else []))
    groups = []
    for loop in sorted(loops, key=lambda item: item["areaPx"]):
        for group in groups:
            if (loop["kind"] == group["kind"]
                    and np.linalg.norm(np.subtract(loop["center"], group["center"])) <= 3):
                group["steps"].add(loop["step"])
                break
        else:
            groups.append(dict(kind=loop["kind"], center=loop["center"], steps={loop["step"]}))
    repeated = []
    for group in groups:
        if len(group["steps"]) >= 2:
            x, y = np.rint(group["center"]).astype(int)
            group["steps"] = sorted(group["steps"])
            group["status"] = PROTECTED if protected[y, x] else REVIEW
            repeated.append(group)
    for loop in loops:
        x, y = np.rint(loop["center"]).astype(int)
        loop["status"] = PROTECTED if protected[y, x] else REVIEW
    return {FLOW: dict(intervals=flow, tangentBins15Deg=histogram.tolist(),
                       turnP95=float(np.percentile(turns, 95)) if turns else None),
            ANOMALY: repeated, LANDMARKS: loops + ridge_samples(depth, interior, protected)}
