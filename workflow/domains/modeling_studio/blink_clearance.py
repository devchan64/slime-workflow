"""턱과 입을 중립으로 고정한 두상에서 좌우 독립 폐안 전 구간의 안구 간격을 검사한다."""

import numpy as np
from . import geometry, ocular_rig, replay_gaze

SEGMENT = "blinkClearance"
SURFACES = (0, 8, 9)
MAX_DEPTH = 12
BATCH = 16384
# 정점 단위 m. 화면과 CPU의 반올림 차이를 위해 0.001mm를 따로 남긴다.
RESERVE = 1e-6


def check_binding(model):
    """안구는 단일 본으로 회전하고 검사 대상 피부와 속눈썹은 시선 회전의 영향을 받지 않아야 한다."""
    eyes = [model.names[name] for name in ocular_rig.BONES]
    root = model.names[ocular_rig.ROOT]
    matrix = model.calculate_world_transforms()[root, :3, :3]
    if not np.allclose(matrix.T @ matrix, np.eye(3), atol=1e-12, rtol=0):
        raise ValueError("안구 부모의 회전에 축척이 섞여 있습니다.")
    for eye in eyes:
        if model.parents.get(eye) != root or eye in model.parents.values():
            raise ValueError("독립 안구 본의 부모와 하위 노드를 확인하세요.")
    for index, (node, primitive, _, _) in enumerate(model.collect_mesh_parts()):
        if index not in (*SURFACES, 1, 2):
            continue
        skin = model.nodes[node].get(ocular_rig.SKIN)
        if skin is None:
            if index in (1, 2):
                raise ValueError("안구에 스킨이 없습니다.")
            continue
        joints = np.asarray(model.document[ocular_rig.SKINS][skin][replay_gaze.JOINTS])
        attrs = primitive[ocular_rig.ATTRIBUTES]
        weights = model.read_accessor_values(attrs[geometry.VERTEX_WEIGHT_FIELD])
        links = joints[model.read_accessor_values(attrs[geometry.VERTEX_JOINT_FIELD])]
        if index in (1, 2):
            if np.any(links[weights != 0] != eyes[index - 1]) or not np.all(
                weights.astype(float).sum(1) == 1
            ):
                raise ValueError("안구는 해당 눈의 회전 본에만 완전히 연결해야 합니다.")
        elif np.isin(links[weights != 0], eyes).any():
            raise ValueError("피부 또는 속눈썹에 안구 본 웨이트가 있습니다.")


REFINEMENT_STEPS = 24
# 분리면이 구 표면에서 반경의 5% 이내일 때만 하한을 더 정밀하게 구한다.
REFINE_RATIO = 0.05


def projection_bound(center, a, b, radius):
    """가장 가까운 꼭짓점 쪽으로 분리축을 갱신한다. 매번 전체 구간에 유효한 최선의 하한만 남긴다."""
    indices = np.arange(len(center))
    direction = center.mean(1)
    best = np.full(len(center), -np.inf)
    for step in range(REFINEMENT_STEPS):
        axis = direction / np.maximum(np.linalg.norm(direction, axis=1), 1e-15)[:, None]

        def project(values):
            return np.einsum("ijk,ik->ij", values, axis)

        u, v = project(a), project(b)
        scores = project(center) - abs(u) - abs(v)
        low = scores.min(1) - radius - RESERVE
        best[indices] = np.maximum(best[indices], low)
        if step + 1 == REFINEMENT_STEPS:
            break
        rows = np.flatnonzero(best[indices] < radius * REFINE_RATIO)
        if not len(rows):
            break
        cols = scores[rows].argmin(1)
        pair = (rows, cols)
        extreme = (
            center[pair]
            - np.sign(u[pair])[:, None] * a[pair]
            - np.sign(v[pair])[:, None] * b[pair]
        )
        origin = direction[rows]
        edge = extreme - origin
        fraction = (
            -np.sum(origin * edge, axis=1)
            / np.maximum(np.sum(edge * edge, axis=1), 1e-30)
        ).clip(0, 1)
        active = fraction > 1e-12
        if not active.any():
            break
        direction = (origin + fraction[:, None] * edge)[active]
        indices, center, a, b = (x[rows[active]] for x in (indices, center, a, b))
    return best


def separation(triangles, left, right, radius):
    """삼각형별 단위축에 투영한 세 꼭짓점의 최솟값은 모든 내부 점의 하한이다.
    좌우 폐안 가중치의 구간 중심을 사용하고, 선형 변위의 최대 투영량을 뺀다.
    분리되지 않은 경우 가장 많이 움직이는 축의 구간만 이등분한다.
    """
    center = triangles + (left + right) * 0.5
    a, b = left * 0.5, right * 0.5
    minimum = np.inf
    pending = 0
    for depth in range(MAX_DEPTH + 1):
        low = projection_bound(center, a, b, radius)
        if not np.isfinite(low).all():
            raise ValueError("유한한 좌표가 필요합니다.")
        ok = low > 0
        if ok.any():
            minimum = min(minimum, float(low[ok].min()))
        if ok.all():
            break
        # 움직이지 않는 면은 더 나눠도 같은 결과이므로 미확정으로 남긴다.
        moving = (a != 0).any((1, 2)) | (b != 0).any((1, 2))
        pending += int(np.count_nonzero(~ok & ~moving))
        refine = ~ok & moving
        if not refine.any():
            break
        if depth == MAX_DEPTH or np.count_nonzero(refine) > BATCH:
            pending += int(np.count_nonzero(refine))
            break
        center, a, b = (x[refine] for x in (center, a, b))
        swap = abs(a).max((1, 2)) < abs(b).max((1, 2))
        a[swap], b[swap] = b[swap], a[swap]
        a *= 0.5
        center = np.concatenate([center - a, center + a])
        a = np.concatenate([a, a])
        b = np.concatenate([b, b])
    return minimum, pending


def inspect(model, pose, part_names):
    check_binding(model)
    neutral, pivots = pose(model, np.zeros(8))
    closed = []
    for side in (4, 5):
        params = np.zeros(8)
        params[side] = 1
        closed.append(pose(model, params)[0])
    records = []
    for eye, pivot in enumerate(pivots):
        radius = float(np.linalg.norm(neutral[eye + 1][0] - pivot, axis=1).max())
        for index in SURFACES:
            points, faces = neutral[index]
            left, right = (parts[index][0] - points for parts in closed)
            minimum = np.inf
            pending = 0
            for start in range(0, len(faces), BATCH):
                ids = faces[start : start + BATCH]
                low, count = separation(
                    points[ids] - pivot, left[ids], right[ids], radius
                )
                minimum = min(minimum, low)
                pending += count
            if not len(faces):
                raise ValueError("폐안 검사에 필요한 면이 없습니다.")
            records.append(
                dict(
                    eye=ocular_rig.BONES[eye],
                    surface=part_names[index],
                    faces=len(faces),
                    radiusMm=radius * 1000,
                    unresolved=pending,
                    lowerBoundMm=None if pending else minimum * 1000,
                )
            )
    return dict(
        segment=SEGMENT,
        passed=all(not row["unresolved"] for row in records),
        bounds=records,
        reserveMm=RESERVE * 1000,
    )
