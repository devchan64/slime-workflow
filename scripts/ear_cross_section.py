"""가림과 무관하게 수평 절단면의 두피와 귓바퀴 사이 교점을 모두 기록한다."""

import numpy as np

MERGE_MM = 1e-5
MIN_X_MM = 50


def section_lines(triangles, height):
    """mm 단위 삼각형을 같은 높이에서 자른 뒤 X와 후방 거리로 반환한다."""
    following = np.roll(triangles, -1, axis=1)
    crossed = (triangles[:, :, 1] < height) != (following[:, :, 1] < height)
    a, b = triangles[crossed], following[crossed]
    fraction = (height - a[:, 1]) / (b[:, 1] - a[:, 1])
    xyz = a + (b - a) * fraction[:, None]
    return (xyz[:, [0, 2]] * [1, -1]).reshape(-1, 2, 2)


def crossings(lines, back):
    """교점이 정확히 세 개일 때만 안쪽 간격과 외측 구간 길이를 추정한다. 접선은 보류한다."""
    crossed = (lines[:, 0, 1] < back) != (lines[:, 1, 1] < back)
    a, b = lines[crossed, 0], lines[crossed, 1]
    hits = a[:, 0] + (b[:, 0] - a[:, 0]) * (back - a[:, 1]) / (b[:, 1] - a[:, 1])
    xs = np.sort(hits[hits > MIN_X_MM])
    distinct = len(xs) == 3 and np.all(np.diff(xs) > MERGE_MM)
    return dict(
        backMm=back,
        hitsXmm=xs.tolist(),
        gapXmm=float(xs[1] - xs[0]) if distinct else None,
        outerSpanXmm=float(xs[2] - xs[1]) if distinct else None,
    )


HEIGHTS_MM = (806, 812, 818, 825, 831, 837)
DISTANCES_MM = range(32, 47)


def posterior_sections(points, faces):
    """r27.1의 귀 뒤쪽 6개 높이에서 후방 거리별 교점과 X축 간격을 보존한다."""
    triangles = points[faces[(points[faces, 0] > MIN_X_MM / 1000).any(axis=1)]] * 1000
    rows = []
    for height in HEIGHTS_MM:
        lines = section_lines(triangles, height)
        rows.append(
            dict(heightMm=height, samples=[crossings(lines, d) for d in DISTANCES_MM])
        )
    return rows


def compare_sections(before, after):
    """세 교점이 유지된 위치만 대조하고 새로 분리되거나 사라진 구간은 따로 기록한다."""
    paired, gained, lost = [], [], []
    for old, new in zip(before, after, strict=True):
        if old["heightMm"] != new["heightMm"]:
            raise ValueError("절단 높이가 다릅니다.")
        for a, b in zip(old["samples"], new["samples"], strict=True):
            if a["backMm"] != b["backMm"]:
                raise ValueError("단면 표본 위치가 다릅니다.")
            location = dict(heightMm=old["heightMm"], backMm=a["backMm"])
            if a["gapXmm"] is None:
                if b["gapXmm"] is not None:
                    gained.append(location)
                continue
            if b["gapXmm"] is None:
                lost.append(location)
                continue
            paired.append(
                dict(
                    **location,
                    gapChangeMm=b["gapXmm"] - a["gapXmm"],
                    spanChangeMm=b["outerSpanXmm"] - a["outerSpanXmm"],
                    scalpChangeMm=b["hitsXmm"][0] - a["hitsXmm"][0],
                )
            )
    return dict(
        matched=len(paired),
        gained=gained,
        lost=lost,
        largestGapChange=max(paired, key=lambda v: abs(v["gapChangeMm"]), default=None),
        largestSpanChange=max(
            paired, key=lambda v: abs(v["spanChangeMm"]), default=None
        ),
        largestScalpChange=max(
            paired, key=lambda v: abs(v["scalpChangeMm"]), default=None
        ),
    )


CROWN_START_MM = 80
CROWN_PLANES_MM = tuple(range(10, 45, 2))


def upper_profile(points, faces):
    """후방 거리별 수직 절단선을 X≥80mm로 잘라 귀 바깥쪽 최고점을 찾는다."""
    outside = points[:, 0] * 1000 >= CROWN_START_MM
    triangles = points[faces[outside[faces].any(axis=1)]] * 1000
    # section_lines의 두 번째 축에 후방 거리, 세 번째 축에 음의 높이를 배치한다.
    reordered = triangles[:, :, [0, 2, 1]] * [1, -1, -1]
    heights = []
    for back in CROWN_PLANES_MM:
        lines = section_lines(reordered, back)
        edges = lines[:, :, 0] >= CROWN_START_MM
        first, last = lines[edges[:, 0] != edges[:, 1]].transpose(1, 0, 2)
        boundary = first[:, 1] + (last[:, 1] - first[:, 1]) * (
            CROWN_START_MM - first[:, 0]
        ) / (last[:, 0] - first[:, 0])
        samples = np.concatenate([lines[:, :, 1][edges], boundary])
        heights.append(float(samples.max()) if len(samples) else None)
    return dict(backMm=CROWN_PLANES_MM, topMm=heights)
