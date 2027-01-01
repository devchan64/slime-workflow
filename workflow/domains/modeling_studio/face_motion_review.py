"""독립 안구·속눈썹과 구강이 통합된 두상에서 실제 GLB 스킨과 모프를 함께 평가한다."""

import numpy as np
from scipy.spatial.transform import Rotation
from . import (
    contacts,
    dentition,
    display_glb,
    facial_expression,
    geometry,
    mannequin_socket,
    modeling,
    ocular_rig,
    replay_lashes,
    replay_lids,
    replay_mouth,
    topology,
)

# 턱 각도, 미소, 원순, 입술 벌림, 좌우 눈 감기, 시선 좌우·상하 각도
POSES = {
    "neutral": (0, 0, 0, 0, 0, 0, 0, 0),
    "smile": (3, 1, 0, 0, 1, 0, 18, 8),
    "a": (14, 0, 0, 0, 0, 0, -18, 12),
    "i": (4, 0, 0, 1, 0, 1, -16, -10),
    "u": (6, 0, 1, 0, 0.5, 0.5, 12, -12),
    "o": (11, 0, 0.78, 0, 0, 0, 20, 0),
    "smileBlink": (7, 0.9, 0, 0, 1, 1, 0, 0),
}
HEAD_TARGETS = [
    *replay_lids.BLINK_NAMES,
    facial_expression.SMILE,
    facial_expression.ROUND,
    facial_expression.SPREAD,
]
EXTRAS = facial_expression.EXTRAS
MESH = "mesh"
PART_NAMES = (
    *mannequin_socket.PART_NAMES,
    dentition.UPPER,
    dentition.UPPER_GUM,
    dentition.LOWER,
    dentition.LOWER_GUM,
    replay_mouth.TONGUE,
    *replay_lashes.LABELS,
)


def samples(steps=4):
    """마지막 자세에서 중립으로 복귀하는 구간까지 각 시작점을 한 번씩 낸다."""
    if type(steps) is not int or not 1 <= steps <= 10:
        raise ValueError("표정 구간 분할은 1~10 사이의 정수여야 합니다.")
    keys = list(POSES)
    for i, key in enumerate(keys):
        start = np.asarray(POSES[key])
        end = np.asarray(POSES[keys[(i + 1) % len(keys)]])
        for step in range(steps):
            yield key, step, start + (end - start) * (step / steps)


def pose(model, params):
    jaw, smile, rounded, spread, left, right, yaw, pitch = params
    positions, rotations = model.default_local_transforms()
    rotations[model.names[replay_mouth.JAW]] = Rotation.from_euler(
        "x", jaw, degrees=True
    ).as_matrix()
    for bone in ocular_rig.BONES:
        rotations[model.names[bone]] = Rotation.from_euler(
            "xy", [-pitch, yaw], degrees=True
        ).as_matrix()
    world = model.calculate_world_transforms(positions, rotations)
    weights = dict(
        zip(HEAD_TARGETS, [left, right, smile, rounded, spread], strict=True)
    )
    parts = []
    for i, (node, primitive, points, faces) in enumerate(model.collect_mesh_parts()):
        if i >= len(PART_NAMES) or model.names.get(PART_NAMES[i]) != node:
            raise ValueError("통합 두상의 부품 순서가 다릅니다.")
        mesh = model.meshes[model.nodes[node][MESH]]
        names = mesh.get(EXTRAS, {}).get(modeling.MORPH_NAMES, [])
        expected = (
            HEAD_TARGETS
            if i == 0
            else [replay_lids.BLINK_NAMES[i - 8]]
            if i in (8, 9)
            else []
        )
        if names != expected:
            raise ValueError("통합 두상과 속눈썹의 모프 구성을 확인하세요.")
        for name, target in zip(
            names, primitive.get(display_glb.TARGETS, []), strict=True
        ):
            points = points + weights[name] * model.read_accessor_values(
                target[geometry.VERTEX_POSITION_FIELD]
            )
        matrices = model.calculate_vertex_matrices(node, primitive, world)
        moved = (matrices[:, :3, :3] @ points[:, :, None])[:, :, 0] + matrices[:, :3, 3]
        parts.append((moved, faces))
    if len(parts) != 10:
        raise ValueError("안구·구강·속눈썹이 포함된 두상이 필요합니다.")
    return parts, [world[model.names[bone], :3, 3] for bone in ocular_rig.BONES]


def inspect(parts, pivots):
    """눈과 입의 국소 자기 교차 및 구강 부품·속눈썹 접촉을 표본별로 확인한다."""
    points, faces = parts[0]
    x, y, z = points.T
    region = (abs(x) < 0.064) & (y < 0.863) & (z > 0)
    local = faces[region[faces].any(1)]
    eye_faces = local[region[local].any(1) & (y[local].max(1) > 0.8)]
    clearance = min(
        mannequin_socket.rotation_clearance(points, eye_faces, parts[i + 1][0], pivot)
        for i, pivot in enumerate(pivots)
    )
    hits = topology.self_intersections(points, local)["count"]
    roots = []
    for side, (vertices, triangles) in enumerate(parts[8:]):
        hits += topology.self_intersections(vertices, triangles)["count"]
        anchors = (vertices[::12] + vertices[11::12]) / 2
        offset = (anchors - points[replay_lashes.upper_indices(side)]) * 1000
        roots.append(
            float(
                np.linalg.norm(offset - [0, 0, replay_lashes.ROOT_GAP_MM], axis=1).max()
            )
        )
    collisions = contacts.inspect([(points, local), *parts[1:]], set(range(3, 10)))
    return dict(
        selfHits=hits,
        contacts=collisions,
        clearanceMm=float(clearance * 1000),
        rootErrorMm=max(roots),
    )


def sheet(blob, views):
    """통합 두상 원화 카메라의 정면·사선·측면으로 눈과 입이 함께 보이는 표를 반환한다."""
    import cv2
    from . import depth_contours, trial_review

    model = geometry.parse_binary_model(blob, readonly=True)
    _, faces, colors = trial_review.assembled(blob)
    panels = []
    for label, _, params in samples(1):
        parts, _ = pose(model, params)
        vertices = np.vstack([points for points, _ in parts])
        row = []
        for view in (0, 1, 2):
            _, mask, corners, weights = depth_contours.rasterize(
                vertices, faces, view, views[view]
            )
            pixels = np.full((*mask.shape, 3), 250, np.uint8)
            pixels[mask] = (colors[corners] * weights[:, :, None]).sum(1)
            row.append(pixels[216:490, 60:360])
        panel = np.hstack(row)
        cv2.putText(
            panel,
            label,
            (6, 22),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            (20, 30, 40),
            1,
            cv2.LINE_AA,
        )
        panels.append(panel)
    ok, png = cv2.imencode(trial_review.PNG, np.vstack(panels)[:, :, ::-1])
    if not ok:
        raise ValueError("표정 비교표를 저장하지 못했습니다.")
    return png.tobytes()


SEGMENT = "segment"
STEPS = "steps"
PROJECT = "project"


def passed(record):
    return (
        not record["selfHits"]
        and not record["contacts"]
        and 0 < record["clearanceMm"] < np.inf
        and 0 <= record["rootErrorMm"] <= 0.001
    )


def run(root, request):
    """한 전환 구간만 검사한다. 표본을 저장하거나 검수본을 변경하지 않는다."""
    from . import work_review

    if request.keys() - {PROJECT, work_review.FIELD, SEGMENT, STEPS}:
        raise ValueError("프로젝트, 검수 ID, 구간과 분할 수만 지정하세요.")
    name = request.get(SEGMENT)
    if not isinstance(name, str) or name not in POSES:
        raise ValueError(f"표정 구간을 선택하세요. {', '.join(POSES)}")
    key = request.get(work_review.FIELD)
    if not isinstance(key, str) or key not in (items := work_review.entries(root)):
        raise ValueError("등록된 통합 두상 검수본을 지정하세요.")
    sequence = list(samples(request.get(STEPS, 4)))
    item = items[key]
    blob = work_review.read_asset(root, item, work_review.MODEL)
    model = geometry.parse_binary_model(blob, readonly=True)
    if not {replay_mouth.JAW, *ocular_rig.BONES}.issubset(model.names):
        raise ValueError("턱과 양쪽 안구 회전 본이 필요합니다.")
    checks = []
    for label, index, params in sequence:
        if label == name:
            report = inspect(*pose(model, params))
            checks.append(
                dict(
                    step=index,
                    parameters=params.tolist(),
                    passed=passed(report),
                    **report,
                )
            )
    return dict(
        reviewId=key,
        sourceHash=item[work_review.MODEL]["sha256"],
        segment=name,
        samples=checks,
        passed=all(row["passed"] for row in checks),
    )
