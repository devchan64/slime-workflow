"""정면·후면 이륜의 공통 외곽과 상대 깊이로 분리 귀 단면을 변형한다."""

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates

from scripts import ear_outer_line, ear_outline_guard
from scripts import ear_rear_contours as rear
from scripts import ear_surface_fair as fairing
from scripts import stage_ear_placement as stage
from scripts.ear_helix_flow import DIGEST
from scripts.ear_rear_contours import smooth
from scripts.map_ear_pairs import BAND, INSET, MAX_SPREAD, camera


def displacement(report):
    """외곽은 중점으로 옮긴다. 깊이는 앞뒤 중심의 상대 변화만 사용해 한 단면의 두께를 보존한다."""
    if report["sourceHash"] != DIGEST:
        raise ValueError("기준 메시와 등고선이 다릅니다.")
    rows = report["frontBack"]["rows"]
    outline = {r["y"]: r["x"] for r in report["reports"][0]["rows"]}
    values = []
    for row in rows:
        edge = outline.get(row["y"])
        samples = row["samples"]
        if (
            edge is None
            or abs(row["gapPx"]) > MAX_SPREAD
            or len(samples) != BAND - INSET + 1
            or any(s["estimatedMm"] <= 0 for s in samples)
        ):
            continue
        centers = np.array([(s["frontMm"] + s["backMm"]) / 2 for s in samples])
        values.append(
            (
                row["y"],
                edge[2],
                np.clip(row["midX"], min(edge[:2]), max(edge[:2])) - edge[2],
                *(centers - centers[0]),
            )
        )
    if len(values) < 2 or np.any(np.diff(np.array(values)[:, 0]) != 1):
        raise ValueError("외곽 대응이 끊긴 구간은 연결할 수 없습니다.")
    return np.array(values)


def restore(
    p,
    f,
    report,
    offsets,
    target,
    gain,
    depth_gain,
    ridge_gain,
    relief,
    unfold=0.0,
    oblique=0.0,
):
    if not (
        0 <= gain <= 1
        and 0 <= depth_gain <= 1
        and 0 <= ridge_gain <= 1
        and 0 <= oblique <= 1
        and 0 <= relief <= 1
    ):
        raise ValueError("변형 계수를 확인하세요.")
    table = displacement(report)
    origin, axes = camera(0, report["views"])
    # 정면 화면 왼쪽 귀의 변위를 양의 X 귀에 반사한다.
    reflection = np.array([-1, 1, 1])
    x, y, _ = ((p * reflection * 1000) @ axes.T + origin).T
    # 실제 삼각형 단면에서 양면이 공유하는 최외곽점을 변형의 영점으로 사용한다.
    projected = (p * reflection * 1000) @ axes.T + origin
    tips = np.array(
        [ear_outer_line.section(projected, f, h)[1][0][0] for h in table[:, 0]]
    )
    table[:, 2] += table[:, 1] - tips[:, 0]
    table[:, 1] = tips[:, 0]
    row = y - table[0, 0]
    inset = x - np.interp(y, table[:, 0], table[:, 1])
    shift = np.interp(y, table[:, 0], gaussian_filter(table[:, 2], 2))
    dz = map_coordinates(
        gaussian_filter(table[:, 3:], (2, 1)),
        [row, inset - INSET],
        order=1,
        mode="nearest",
    )
    distance = stage.cKDTree(stage.rim(p, f)).query(p)[0] * 1000
    weight = (
        smooth(row / 8)
        * smooth((len(table) - 1 - row) / 8)
        * smooth((16 - inset) / 13)
        * smooth((distance - 1) / 5)
    )
    delta = (
        np.column_stack([gain * shift, np.zeros_like(x), depth_gain * dz])
        @ np.linalg.inv(axes).T
        * reflection
    )
    rear_origin, rear_axes = camera(4, report["views"])
    _, ry, back = ((p * 1000) @ rear_axes.T + rear_origin).T
    ridge = (
        smooth((back - 26) / 12)
        * smooth((ry - 180) / 13)
        * smooth((236 - ry) / 13)
        * smooth((inset - 0.5) / 5)
        * smooth((22 - inset) / 10)
        * smooth((distance - 1) / 5)
    )
    consensus = np.where(offsets[0] * offsets[1] > 0, offsets.mean(axis=0), 0)
    correction = np.interp(ry, np.arange(190, 226), gaussian_filter(consensus, 2))
    delta *= weight[:, None]
    delta[:, 0] += ridge_gain * ridge * correction / abs(rear_axes[0, 0])
    ids = np.flatnonzero((weight > 0) | (ridge * ridge_gain > 0))
    if not len(ids):
        raise ValueError("이륜 표본이 없습니다.")
    if relief:
        adjusted = rear.adjust(p, ids, report["views"], target, 0, relief)
        delta[ids, 2] += (
            (adjusted[ids, 2] - p[ids, 2]) * 1000 * smooth((distance[ids] - 1) / 5)
        )
    # 앞사선 경계는 이륜 이동 후의 화면 좌표로 제한한다.
    side_origin, side_axes = camera(1, report["views"])
    sx, sy, _ = ((p * reflection * 1000) @ side_axes.T + side_origin).T
    anchors = np.array(
        [
            (r["y"], r["x"][2], r["errorPx"])
            for r in report["reports"][2]["rows"]
            if r["errorPx"] is not None
        ]
    )
    boundary = np.interp(sy, anchors[:, 0], anchors[:, 1])
    excess = np.interp(sy, anchors[:, 0], anchors[:, 2])
    normal = side_axes[0] * reflection
    protect = (
        smooth((6 - sx + boundary) / 5)
        * smooth(-excess / 2)
        * smooth((distance - 1) / 5)
    )
    correction = np.maximum(0, 0.35 - delta @ normal) * protect * weight
    delta += correction[:, None] * normal / (normal @ normal)
    # 외곽 정점에서 내부 구조선 보정이 공통 시작점을 밀지 않도록 한다.
    blend = smooth(inset / 4)
    delta *= blend[:, None]
    delta[:, 0] -= (1 - blend) * weight * gain * shift / abs(axes[0, 0])
    if not 0 <= unfold <= 2:
        raise ValueError("단면 정리 강도를 확인하세요.")
    if unfold:
        change = unfold_delta(projected, f, table[:, 0])
        delta[:, 0] += unfold * change * weight * blend / abs(axes[0, 0])
    # 평활화 전 측면 최후단과 이미 과하게 돌출된 사선의 외곽을 보호한다.
    move = delta.copy()
    peak = np.interp(p[:, 1] * 1000, rear.PROFILE_Y, rear.PROFILE_BACK)
    move[:, 2] *= smooth((peak - back - 1.2) / 4)
    outward = np.minimum(0, move @ normal)
    move[:, 0] -= (
        outward * smooth((5 - sx + boundary) / 3) * smooth(-excess) / normal[0]
    )
    delta += 0.45 * (move - delta)
    if oblique:
        # 양쪽 원화 모두에서 돌출된 행의 여유를 측면 후연에서 멀어질수록 전후 이동에 배분한다.
        request = oblique_request(report["reports"][2]["rows"], sy)
        support = (
            smooth((distance - 2) / 6)
            * smooth((10 - sx + boundary) / 8)
            * smooth((back - 20) / 10)
        )
        remaining = (
            np.maximum(0, oblique * request - delta @ normal)
            * support
            * smooth((204 - sy) / 14)
            * smooth((sy - 172) / 10)
        )
        forward = smooth((peak - back - 0.5) / 5)
        delta[:, 2] += remaining * forward / normal[2]
        delta[:, 0] += remaining * (1 - forward) / normal[0]
        ids = np.union1d(ids, np.flatnonzero(remaining > 0))
    patch = f[np.isin(f, ids).any(1)]
    q = p.copy()
    q[ids] += (
        fairing.solve(
            p * 1000,
            patch,
            ids,
            delta[ids],
            np.full(len(ids), 0.75),
            12,
        )
        * 0.001
    )
    q = ear_outline_guard.guard(p, q, f, ids, report)
    if oblique:
        for entry in report["reports"]:
            if entry["slot"] not in (1, 2):
                continue
            origin, axes = camera(entry["slot"], report["views"])
            screen = (p * reflection * 1000) @ axes.T + origin
            weight = contour_mobility(screen, entry["rows"])
            q = p + (q - p) * weight[:, None]
    q[ids] += (
        fairing.solve(
            q * 1000,
            patch,
            ids,
            np.zeros((len(ids), 3)),
            np.full(len(ids), 0.025),
            0.35,
        )
        * 0.001
    )
    return ear_outline_guard.guard(p, q, f, ids, report)


def unfold_delta(projected, faces, heights):
    """뒷면에서 외곽으로 되돌아가는 부분만 안쪽으로 정리한다. 앞면과 종점은 제외한다."""
    samples = []
    shifts = []
    for h in heights:
        _, (front, back) = ear_outer_line.section(projected, faces, h)
        samples.extend((front, back))
        shifts.extend((np.zeros(len(front)), fold_offsets(back)))
    tree = stage.cKDTree(np.vstack(samples))
    distances, indices = tree.query(projected, k=8)
    weights = np.exp(-(distances**2) / 2)
    return (weights * np.concatenate(shifts)[indices]).sum(1) / np.maximum(
        weights.sum(1), 1
    )


def fold_offsets(back):
    x = back[:, 0]
    return x - np.minimum.accumulate(x[::-1])[::-1]


def oblique_request(rows, y):
    """원화가 충돌하는 행과 표본 밖에서는 이동을 요구하지 않는다."""
    heights = np.array([r["y"] for r in rows])
    values = np.array([max(0, -(r["errorPx"] or 0)) for r in rows], float)
    filtered = np.minimum(values, gaussian_filter(values, 2))
    return np.interp(y, heights, filtered, left=0, right=0)


def contour_mobility(screen, rows):
    """대응이 있는 단면에서도 기점부터 마지막 교차점 부근까지만 보존한다."""
    mobility = np.ones(len(screen))
    x, y, _ = screen.T
    for row in rows:
        if not row["pairs"]:
            continue
        start = row["x"][2]
        end = start + max(c["offsetPx"][2] for c in row["pairs"])
        distance = np.hypot(y - row["y"], x - np.clip(x, start, end))
        mobility = np.minimum(mobility, smooth((distance - 1.5) / 12))
    return mobility
