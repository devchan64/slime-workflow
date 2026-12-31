"""A 자세의 주요 근복과 관절 주변에 실제 공유 엣지를 삽입한다."""

import numpy as np

OPERATION = "anatomyLoops"
SEPARATE = "separateMidline"
RINGS = "anatomyRings"
TRUNK = "trunk"
SHIN = "shin"
# 근위 → 원위 방향의 탐색 구간. 근복은 굵은 단면, 관절은 잘록한 단면을 찾는다.
ELBOW = "upperarmjoint"
KNEE = "thighjoint"
JOINT_LINKS = {ELBOW: ("upperarm", "forearm"), KNEE: ("thigh", "shin")}
PROFILES = {
    ELBOW: (("elbow", 0.5, 0.5, 1),),
    KNEE: (("knee", 0.5, 0.5, 1),),
    "upperarm": (
        ("deltoid", 0.13, 0.27, 1),
        ("biceps", 0.36, 0.57, 1),
        ("elbow", 0.77, 0.86, -1),
    ),
    "forearm": (
        ("elbow", 0.07, 0.13, -1),
        ("flexors", 0.19, 0.36, 1),
        ("wrist", 0.53, 0.65, -1),
    ),
    "thigh": (
        ("hip", 0.14, 0.23, 1),
        ("quadriceps", 0.34, 0.56, 1),
        ("knee", 0.78, 0.88, -1),
    ),
    SHIN: (
        ("knee", 0.07, 0.14, -1),
        ("calf", 0.23, 0.42, 1),
        ("ankle", 0.68, 0.79, -1),
    ),
    TRUNK: (
        ("pectoral", 0.25, 0.36, 1),
        ("waist", 0.51, 0.65, -1),
        ("pelvis", 0.71, 0.84, 1),
    ),
}
JOINTS = {"knee", "elbow", "wrist", "ankle", "hip"}


def joint_anchors(model, name, points, edit):
    """구형 관절은 자체 주축 대신 인접 두 부위의 중심을 이은 방향을 쓴다."""
    prefix, _, side = name.lower().partition("_")
    profile = edit.get("profile", prefix)
    if profile not in JOINT_LINKS or "start" in edit or "end" in edit:
        return edit
    transforms = model.calculate_world_transforms()
    centers = []
    for neighbor in JOINT_LINKS[profile]:
        key = neighbor + "_" + side
        matches = [
            (node, v)
            for node, _, v, _ in model.collect_mesh_parts()
            if model.nodes[node].get("name", "").lower() == key
        ]
        if len(matches) != 1:
            raise ValueError("관절의 양끝 기준점을 지정하세요.")
        node, v = matches[0]
        matrix = transforms[node]
        centers.append((v.max(0) + v.min(0)) * 0.5 @ matrix[:3, :3].T + matrix[:3, 3])
    direction = centers[1] - centers[0]
    norm = np.linalg.norm(direction)
    if norm < 1e-7:
        raise ValueError("인접 부위의 중심이 같습니다.")
    direction /= norm
    center = (points.max(0) + points.min(0)) * 0.5
    half = direction * np.ptp(points @ direction) * 0.5
    return dict(edit, start=center - half, end=center + half)


def frame(points, profile, edit):
    if "start" in edit or "end" in edit:
        origin = np.asarray(edit["start"], float)
        end = np.asarray(edit["end"], float)
        if (
            origin.shape != (3,)
            or end.shape != (3,)
            or not np.isfinite([origin, end]).all()
        ):
            raise ValueError("근위와 원위 기준점은 유한한 3차원 좌표여야 합니다.")
        direction = end - origin
        length = np.linalg.norm(direction)
        if length < 1e-6:
            raise ValueError("서로 다른 기준점을 지정하세요.")
        return origin, direction / length, length
    axis = np.linalg.eigh(np.cov(points.T))[1][:, -1]
    if profile in (TRUNK, SHIN):
        axis = np.array([0.0, -1.0, 0.0])
    if abs(axis[1]) < 0.25:
        raise ValueError("수평 부위는 근위와 원위 기준점을 지정하세요.")
    if axis[1] > 0:
        axis = -axis
    center = points.mean(0)
    heights = (points - center) @ axis
    return center + axis * heights.min(), axis, np.ptp(heights)


def trace_ring(edges):
    neighbors = {}
    for a, b in edges:
        neighbors.setdefault(a, []).append(b)
        neighbors.setdefault(b, []).append(a)
    if len(neighbors) < 6 or any(len(row) != 2 for row in neighbors.values()):
        raise ValueError("닫힌 단면을 구성할 수 없습니다.")
    ring = [min(neighbors)]
    previous = None
    while True:
        a, b = neighbors[ring[-1]]
        nxt = b if a == previous else a
        if nxt == ring[0]:
            break
        previous = ring[-1]
        ring.append(nxt)
    if len(ring) != len(neighbors):
        raise ValueError("분리된 단면이 있습니다. 기준점을 다시 지정하세요.")
    return list(map(int, ring))


def cut_ring(points, faces, values, level):
    """교차 변마다 정점 하나를 공유하고 잘린 사변형은 짧은 대각선으로 분할한다."""
    signs = values[faces] > level
    split = signs.any(1) & ~signs.all(1)
    rows = faces[split]
    single = signs[split] == (signs[split].sum(1) == 1)[:, None]
    order = (single.argmax(1)[:, None] + np.arange(3)) % 3
    a, b, c = np.take_along_axis(rows, order, axis=1).T
    pairs = np.vstack([np.column_stack([a, b]), np.column_stack([a, c])])
    edges, lookup = np.unique(np.sort(pairs, axis=1), axis=0, return_inverse=True)
    i, j = edges.T
    fraction = (level - values[i]) / (values[j] - values[i])
    extra = points[i] + fraction[:, None] * (points[j] - points[i])
    e, f = lookup.reshape(2, -1) + len(points)
    ring = trace_ring(zip(e, f))
    vertices = np.vstack([points, extra])
    shorter = np.linalg.norm(vertices[e] - points[c], axis=1) < np.linalg.norm(
        vertices[f] - points[b], axis=1
    )
    x = np.where(shorter[:, None], np.c_[e, b, c], np.c_[e, b, f])
    y = np.where(shorter[:, None], np.c_[e, c, f], np.c_[b, c, f])
    triangles = np.vstack([np.c_[a, e, f], x, y])
    p, q, r = vertices[triangles].transpose(1, 0, 2)
    area = np.linalg.norm(np.cross(q - p, r - p), axis=1)
    quality = area / (
        np.sum((p - q) ** 2 + (q - r) ** 2 + (r - p) ** 2, axis=1) + 1e-30
    )
    return vertices, np.vstack([faces[~split], triangles]), ring, float(quality.min())


def generate(points, faces, name, edit):
    profile = edit.get("profile", name.lower().split("_")[0])
    if profile not in PROFILES:
        raise ValueError("지원하는 몸통 또는 팔다리 프로필을 지정하세요.")
    origin, axis, length = frame(points, profile, edit)
    axial = (points - origin) @ axis / length
    radial = points - origin - axial[:, None] * length * axis
    rings = []
    for label, lo, hi, sign in PROFILES[profile]:
        levels = np.linspace(lo, hi, 13)
        widths = []
        for level in levels:
            band = radial[abs(axial - level) < 0.025]
            widths.append(
                np.linalg.norm(np.ptp(band, axis=0)) if len(band) > 5 else np.nan
            )
        if not np.isfinite(widths).any():
            raise ValueError("단면 표본이 부족합니다.")
        peak = levels[np.nanargmax(sign * np.array(widths))]
        spacing = 0.12 if profile in JOINT_LINKS else 0.026
        offsets = (-spacing, 0, spacing) if label in JOINTS else (0,)
        for offset in offsets:
            # 앞면에서 근복을 따라 완만하게 휘되 관절 보조선은 평행하게 한다.
            height = (points - origin) @ axis / length
            depth = points[:, 2] - origin[2] - height * length * axis[2]
            # 전면 돌출이 큰 곳에 근복 경계를 더 낮게 배치한다.
            bulge = np.maximum(0, depth) / length
            field = (
                height
                if label in JOINTS
                else height - 0.09 * depth / length - 0.18 * bulge**2
            )
            options = []
            for level in peak + offset + np.linspace(-0.008, 0.008, 9):
                try:
                    options.append(cut_ring(points, faces, field, level))
                except ValueError:
                    continue
            if not options:
                raise ValueError(f"{label} 단면에서 단일 폐루프를 찾지 못했습니다.")
            points, faces, ring, quality = max(options, key=lambda row: row[-1])
            rings.append(
                {
                    "region": label,
                    "vertices": ring,
                    "center": points[ring].mean(0).tolist(),
                    "quality": quality,
                }
            )
    return points, faces, rings


def separate_midline(points, edit):
    """좌우가 분리된 부품의 중심선 돌출만 연속적으로 압축한다. 반대편은 별도 요청한다."""
    width = float(edit["blend"])
    gap = float(edit["gap"])
    cap = float(edit["maxMove"])
    if not 0 < width <= 0.05 or not 0 < gap <= 0.02 or not 0 < cap <= 0.05:
        raise ValueError("중심선 보정 범위를 확인하세요.")
    sign = np.sign(points[:, 0].mean())
    distance = sign * points[:, 0]
    if np.mean(distance > 0) < 0.85:
        raise ValueError("좌우가 분리된 부위에만 적용하세요.")
    corrected = gap / 2 + width * np.logaddexp(0, (distance - gap / 2) / width)
    if np.max(corrected - distance) > cap:
        raise ValueError("중심선 보정이 이동 상한을 초과합니다.")
    result = points.copy()
    result[:, 0] = sign * corrected
    return result
