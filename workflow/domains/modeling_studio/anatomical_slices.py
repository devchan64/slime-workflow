"""관절 축을 지나는 연속 단면과 반사 단면을 비교한다. 몸통과 합쳐진 고리는 제외한다."""
import cv2
import numpy as np
from scipy.spatial import cKDTree

from . import sections

FIELD = "anatomicalSlices"
SYMMETRY = "contourSymmetry"
INVALID = "openOrMissing"
MERGED = "outsideRadius"
OFF_AXIS = "axisOutside"
SUPPORT_ANGLES = np.arange(64) * np.pi / 32
DIRECTIONS = np.column_stack((np.cos(SUPPORT_ANGLES), np.sin(SUPPORT_ANGLES)))
REFLECT = np.array([-1., 1., 1.])


def polygon_metrics(ring):
    """삼각형 밀도와 무관하게 폐곡선 내부의 면적 모멘트로 주축을 계산한다."""
    moments = cv2.moments(np.asarray(ring, dtype=np.float32))
    area = moments["m00"]
    if area < 1e-6:
        raise ValueError("단면 면적이 너무 작습니다.")
    center = np.array([moments["m10"], moments["m01"]]) / area
    covariance = np.array([[moments["mu20"], moments["mu11"]],
                           [moments["mu11"], moments["mu02"]]]) / area
    values, axes = np.linalg.eigh(covariance)
    if values[0] <= 0:
        raise ValueError("단면 주축을 계산할 수 없습니다.")
    aspect = float(np.sqrt(values[1] / values[0]))
    angle = float(np.degrees(np.arctan2(*axes[::-1, 1])) % 180) if aspect > 1.03 else None
    return dict(areaMm2=float(area), centerMm=center.tolist(), aspect=aspect, angleDeg=angle)


def radial_profile(ring, radius):
    """축에서 각 방향으로 만나는 첫 선분만 사용한다. 최대 반경을 넘는 방향은 비워 둔다."""
    end = np.roll(ring, -1, axis=0)
    perpendicular = ring @ np.column_stack((-DIRECTIONS[:, 1], DIRECTIONS[:, 0])).T
    following = np.roll(perpendicular, -1, axis=0)
    crosses = (perpendicular > 0) != (following > 0)
    along = ring @ DIRECTIONS.T
    fraction = np.divide(perpendicular, perpendicular - following,
                         out=np.zeros_like(perpendicular), where=crosses)
    hit = along + fraction * ((end - ring) @ DIRECTIONS.T)
    hit[~crosses | (hit <= 0) | (hit > radius)] = np.inf
    return hit.min(axis=0) * 1000


def sample(points, faces, origin, basis, length, count, radius, curvature=None):
    local = (points - origin) @ basis
    tree = cKDTree(points) if curvature is not None else None
    rows = []
    for level in np.linspace(0, length, count):
        row = dict(distanceMm=float(level * 1000))
        rows.append(row)
        try:
            ring = sections.nearest_outline(local, faces, level)
            if cv2.pointPolygonTest(ring.astype(np.float32), (0., 0.), False) < 0:
                row["excluded"] = OFF_AXIS
                continue
            profile = radial_profile(ring, radius)
            row["rays"] = profile
            row["validRays"] = int(np.isfinite(profile).sum())
            if np.linalg.norm(ring, axis=1).max() > radius:
                row["excluded"] = MERGED
            else:
                row.update(polygon_metrics(ring * 1000))
        except ValueError:
            row["excluded"] = INVALID
            continue
        if tree is not None:
            visible = ring[np.linalg.norm(ring, axis=1) <= radius]
            if not len(visible):
                continue
            world = origin + level * basis[:, 0] + visible @ basis[:, 1:].T
            row["curvatureP95"] = float(np.percentile(abs(curvature[tree.query(world)[1]]), 95))
    for a, b, c in zip(rows, rows[1:], rows[2:]):
        if not all("rays" in item for item in (a, b, c)):
            continue
        valid = np.isfinite(a["rays"] + b["rays"] + c["rays"])
        if not valid.any():
            continue
        residual = b["rays"][valid] - (a["rays"][valid] + c["rays"][valid]) / 2
        peak = int(np.argmax(abs(residual)))
        direction = int(np.flatnonzero(valid)[peak])
        b.update(bendMm=float(residual[peak]), directionDeg=direction * 360 / len(DIRECTIONS))
    return rows


def inspect(model, points, faces, spec, curvature):
    """본의 월드 위치 또는 명시한 두 점을 사용한다. 반대쪽의 폭과 깊이 축도 함께 반사한다."""
    count = spec.get("count", 17)
    radius = float(spec["radius"])
    if type(count) is not int or not 3 <= count <= sections.MAX_SAMPLES or not 0 < radius <= 2:
        raise ValueError("단면 수와 최대 허용 반경(m)을 확인하세요.")
    if "bones" in spec:
        bones = spec["bones"]
        if (not isinstance(bones, list) or len(bones) != 2
                or any(not isinstance(name, str) or name not in model.names for name in bones)):
            raise ValueError("두 관절 이름을 확인하세요.")
        world = model.calculate_world_transforms()
        start, end = [world[model.names[name], :3, 3] for name in bones]
        spec = dict(spec, start=start, end=end)
    origin, basis, length = sections.axes(points, spec)
    rows = sample(points, faces, origin, basis, length, count, radius, curvature)
    reflected = sample(points, faces, origin * REFLECT, basis * REFLECT[:, None],
                       length, count, radius, curvature)
    gaps = []
    for left, right in zip(rows, reflected, strict=True):
        profile = left.pop("rays", None)
        if profile is not None and "rays" in right:
            valid = np.isfinite(profile + right["rays"])
            if valid.any():
                gap = abs(profile[valid] - right["rays"][valid]).max()
                left["mirrorGapMm"] = float(gap)
                left["pairedRays"] = int(valid.sum())
                gaps.append(float(gap))
        if "excluded" in right:
            left["mirrorExcluded"] = right["excluded"]
    return dict(samples=rows, **{SYMMETRY: dict(paired=len(gaps), maxGapMm=max(gaps, default=None))})


def motion_profile(model, parts, world, spec):
    """동작 중 근위 본의 회전을 따라 폭 축을 옮긴다. 정자세와 같은 거리에서 방사형 윤곽을 비교한다."""
    part = spec["part"]
    bones = spec["bones"]
    if (type(part) is not int or not 0 <= part < len(parts) or not isinstance(bones, list)
            or len(bones) != 2 or any(not isinstance(name, str) or name not in model.names for name in bones)):
        raise ValueError("동작 단면 부위와 두 관절 이름을 확인하세요.")
    count = spec.get("count", 9)
    radius = float(spec["radius"])
    if type(count) is not int or not 3 <= count <= 33 or not 0 < radius <= 2:
        raise ValueError("동작 단면 수(3~33)와 반경을 확인하세요.")
    points, faces = parts[part]
    start, end = (model.names[name] for name in bones)
    bind = model.calculate_world_transforms()
    width = np.asarray(spec["widthAxis"], float)
    if width.shape != (3,):
        raise ValueError("폭 방향은 3차원 벡터입니다.")
    rotated = world[start, :3, :3] @ np.linalg.solve(bind[start, :3, :3], width)
    origin, basis, length = sections.axes(points, dict(
        start=world[start, :3, 3], end=world[end, :3, 3], widthAxis=rotated))
    return sample(points, faces, origin, basis, length, count, radius)


def motion_changes(rest, current):
    shifts, areas = [], []
    for before, after in zip(rest, current, strict=True):
        if "rays" in before and "rays" in after:
            valid = np.isfinite(before["rays"] + after["rays"])
            if valid.any():
                shifts.append(float(abs(before["rays"][valid] - after["rays"][valid]).max()))
        if "areaMm2" in before and "areaMm2" in after:
            areas.append(after["areaMm2"] / before["areaMm2"])
    return dict(paired=len(shifts), complete=len(areas), maxShiftMm=max(shifts, default=None),
                minAreaRatio=min(areas, default=None), maxAreaRatio=max(areas, default=None))
