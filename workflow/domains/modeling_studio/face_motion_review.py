"""독립 안구·속눈썹과 구강이 통합된 두상에서 실제 GLB 스킨과 모프를 함께 평가한다."""

from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from . import (
    blink_clearance,
    contacts,
    dentition,
    display_glb,
    ear_seam,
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


SPLIT_PART_NAMES = (*PART_NAMES, *ear_seam.SIDES.values())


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


def pose(model, params, *, eye_angles=None):
    jaw, smile, rounded, spread, left, right, yaw, pitch = params
    positions, rotations = model.default_local_transforms()
    rotations[model.names[replay_mouth.JAW]] = Rotation.from_euler(
        "x", jaw, degrees=True
    ).as_matrix()
    if eye_angles is None:
        eye_angles = ((yaw, pitch), (yaw, pitch))
    for bone, (horizontal, vertical) in zip(ocular_rig.BONES, eye_angles, strict=True):
        rotations[model.names[bone]] = Rotation.from_euler(
            "xy", [-vertical, horizontal], degrees=True
        ).as_matrix()
    world = model.calculate_world_transforms(positions, rotations)
    weights = dict(
        zip(HEAD_TARGETS, [left, right, smile, rounded, spread], strict=True)
    )
    parts = []
    for i, (node, primitive, points, faces) in enumerate(model.collect_mesh_parts()):
        if i >= len(SPLIT_PART_NAMES) or model.names.get(SPLIT_PART_NAMES[i]) != node:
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
    if len(parts) not in (len(PART_NAMES), len(SPLIT_PART_NAMES)):
        raise ValueError("안구·구강·속눈썹이 포함된 두상이 필요합니다.")
    return parts, [world[model.names[bone], :3, 3] for bone in ocular_rig.BONES]


def lash_indices(neutral):
    """절개로 바뀐 정점 번호를 중립 자세에서만 복원한다. 표정 중에는 같은 번호를 추적한다."""
    if len(neutral) == len(PART_NAMES):
        return None
    tree = cKDTree(neutral[0][0])
    indices = []
    for vertices, _ in neutral[8 : len(PART_NAMES)]:
        anchors = (vertices[::12] + vertices[11::12]) / 2
        distance, ids = tree.query(anchors - [0, 0, replay_lashes.ROOT_GAP_MM / 1000])
        if distance.max() > 1e-6 or len(np.unique(ids)) != len(ids):
            raise ValueError("속눈썹 뿌리와 눈꺼풀의 대응이 불명확합니다.")
        indices.append(ids)
    return indices


def inspect(parts, pivots, *, full_head=False, head_cache=None, lash_ids=None):
    """기본 검사는 눈과 입 주변에 한정한다. 전체 검사는 모든 부품과 부품 쌍을 확인한다."""
    points, faces = parts[0]
    x, y, z = points.T
    region = (abs(x) < 0.064) & (y < 0.863) & (z > 0)
    local = faces[region[faces].any(1)]
    eye_faces = local[region[local].any(1) & (y[local].max(1) > 0.8)]
    clearance = min(
        mannequin_socket.rotation_clearance(points, eye_faces, parts[i + 1][0], pivot)
        for i, pivot in enumerate(pivots)
    )
    if full_head:
        hits_by_part = [
            head_cache.count(v, f)
            if i == 0 and head_cache is not None
            else topology.self_intersections(v, f)["count"]
            for i, (v, f) in enumerate(parts)
        ]
        hits = sum(hits_by_part)
        collisions = contacts.inspect(parts, set(range(len(parts))), cross_only=True)
    else:
        hits = topology.self_intersections(points, local)["count"]
        collisions = contacts.inspect([(points, local), *parts[1:]], set(range(3, 10)))
    roots = []
    for side, (vertices, triangles) in enumerate(parts[8 : len(PART_NAMES)]):
        if not full_head:
            hits += topology.self_intersections(vertices, triangles)["count"]
        anchors = (vertices[::12] + vertices[11::12]) / 2
        offset = (
            anchors
            - points[
                replay_lashes.upper_indices(side)
                if lash_ids is None
                else lash_ids[side]
            ]
        ) * 1000
        roots.append(
            float(
                np.linalg.norm(offset - [0, 0, replay_lashes.ROOT_GAP_MM], axis=1).max()
            )
        )
    result = {
        "selfHits": hits,
        "contacts": collisions,
        "clearanceMm": float(clearance * 1000),
        "rootErrorMm": max(roots),
    }
    if full_head and len(parts) == len(SPLIT_PART_NAMES):
        seam = ear_seam.inspect(parts)
        result.update(earSeam=seam)
        if ear_seam.aligned(seam):
            for contact in collisions.copy():
                first, second = contact["parts"]
                if (
                    first == 0
                    and second >= len(PART_NAMES)
                    and not ear_seam.seam_hits(parts[0], *parts[second])
                ):
                    collisions.remove(contact)
    if full_head:
        result.update(
            selfHitsByPart=hits_by_part, pairCount=len(parts) * (len(parts) - 1) // 2
        )
    return result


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


FULL_HEAD = "fullHead"
WORKERS = "workers"
MAX_WORKERS = 4
START_METHOD = "spawn"
SEGMENT = "segment"
ALL_SEGMENTS = "all"
STEPS = "steps"
PROJECT = "project"


GAZE_BLINK = "gazeBlink"
STUDIO_CYCLE = "studioCycle"
PARALLEL_SEGMENTS = (ALL_SEGMENTS, STUDIO_CYCLE, GAZE_BLINK)
EYE_TOLERANCE_MM = 0.001
GAZE_LIMITS = np.array([12, 8])
# 스튜디오의 독립 회전 한계에서 한 눈만 움직이는 경우와 윙크, 양쪽 폐안을 함께 확인한다.
GAZE_CASES = {
    "leftOnly": ((12, 8), (0, 0), (0, 0)),
    "rightOnly": ((0, 0), (-12, -8), (0, 0)),
    "leftWink": ((-12, 8), (12, -8), (1, 0)),
    "rightWink": ((12, -8), (-12, 8), (0, 1)),
    "halfUp": ((-12, 8), (12, 8), (0.5, 0.5)),
    "halfDown": ((12, -8), (-12, -8), (0.5, 0.5)),
    "closedUp": ((12, 8), (-12, 8), (1, 1)),
    "closedDown": ((-12, -8), (12, -8), (1, 1)),
}
NEAR_TARGET_M = 0.3


def studio_angles(params):
    """원본 스트레스 표본을 보존하고 스튜디오의 공통 시선 한도만 적용한다."""
    result = params.copy()
    result[6:] = np.clip(params[6:], -GAZE_LIMITS, GAZE_LIMITS)
    return result


def gaze_cases(pivots):
    """양 눈의 중점에서 30cm 앞을 바라보는 근거리 수렴과 정면 복귀를 포함한다."""
    yield from GAZE_CASES.items()
    target = np.mean(pivots, axis=0) + [0, 0, NEAR_TARGET_M]
    angles = []
    for pivot in pivots:
        x, y, z = target - pivot
        angles.append(
            (
                float(np.degrees(np.arctan2(x, z))),
                float(np.degrees(np.arctan2(y, np.hypot(x, z)))),
            )
        )
    yield "near", (*angles, (0, 0))
    yield "forward", ((0, 0), (0, 0), (0, 0))


def eye_error_mm(neutral, moved, pivot, angles):
    """중립 정점의 강체 회전과 실제 스킨 결과를 비교해 잘못 연결된 본과 축을 검출한다."""
    yaw, pitch = angles
    rotation = Rotation.from_euler("YX", [yaw, -pitch], degrees=True)
    expected = rotation.apply(neutral - pivot) + pivot
    return float(np.linalg.norm(expected - moved, axis=1).max() * 1000)


def inspect_gaze(model, full_head, *, cases=None):
    neutral, pivots = pose(model, np.zeros(8))
    lash_ids = lash_indices(neutral)
    cache = topology.CleanSurface() if full_head else None
    checks = []
    for label, (left, right, blink) in gaze_cases(pivots) if cases is None else cases:
        params = np.zeros(8)
        params[4:6] = blink
        angles = (left, right)
        parts, centers = pose(model, params, eye_angles=angles)
        errors = [
            eye_error_mm(neutral[i + 1][0], parts[i + 1][0], pivots[i], pair)
            for i, pair in enumerate(angles)
        ]
        report = inspect(
            parts, centers, full_head=full_head, head_cache=cache, lash_ids=lash_ids
        )
        checks.append(
            dict(
                case=label,
                eyeAngles=angles,
                blink=blink,
                eyeErrorMm=errors,
                passed=passed(report)
                and all(0 <= error <= EYE_TOLERANCE_MM for error in errors),
                **report,
            )
        )
    return checks


def passed(record):
    if "earSeam" in record:
        seam = record["earSeam"]
        if not ear_seam.aligned(seam):
            return False
    return (
        not record["selfHits"]
        and not record["contacts"]
        and 0 < record["clearanceMm"] < np.inf
        and 0 <= record["rootErrorMm"] <= 0.001
    )


def sequence_checks(model, sequence, name, full_head):
    """같은 작업 구간에서 교차가 없는 표면을 재사용한다."""
    checks = []
    lash_ids = (
        lash_indices(pose(model, np.zeros(8))[0])
        if ear_seam.SIDES[1] in model.names
        else None
    )
    head_cache = topology.CleanSurface() if full_head else None
    for label, index, params in sequence:
        if name not in (ALL_SEGMENTS, STUDIO_CYCLE) and label != name:
            continue
        if name == STUDIO_CYCLE:
            params = studio_angles(params)
        report = inspect(
            *pose(model, params),
            full_head=full_head,
            head_cache=head_cache,
            lash_ids=lash_ids,
        )
        row = dict(
            step=index, parameters=params.tolist(), passed=passed(report), **report
        )
        if name in (ALL_SEGMENTS, STUDIO_CYCLE):
            row[SEGMENT] = label
        checks.append(row)
    return checks


def _worker_checks(blob, sequence, name):
    model = geometry.parse_binary_model(blob, readonly=True)
    if name == GAZE_BLINK:
        return inspect_gaze(model, True, cases=sequence)
    return sequence_checks(model, sequence, name, True)


def parallel_checks(blob, sequence, name, workers):
    """한 번 읽은 GLB를 연속 구간별로 검사한다. 예외 시 부분 결과를 반환하지 않는다."""
    with ProcessPoolExecutor(
        max_workers=workers, mp_context=get_context(START_METHOD)
    ) as executor:
        futures = []
        for index in range(workers):
            start = index * len(sequence) // workers
            end = (index + 1) * len(sequence) // workers
            futures.append(
                executor.submit(_worker_checks, blob, sequence[start:end], name)
            )
        return [row for future in futures for row in future.result()]


def run(root, request):
    """한 구간 또는 중립 복귀까지 전체 순환을 검사한다. 표본을 저장하거나 검수본을 변경하지 않는다."""
    from . import work_review

    if request.keys() - {
        PROJECT,
        work_review.FIELD,
        SEGMENT,
        STEPS,
        FULL_HEAD,
        WORKERS,
    }:
        raise ValueError(
            "프로젝트, 검수 ID, 구간, 분할 수, 작업자 수와 전체 검사 여부만 지정하세요."
        )
    full_head = request.get(FULL_HEAD, False)
    if type(full_head) is not bool:
        raise ValueError("전체 검사 여부는 불리언이어야 합니다.")
    name = request.get(SEGMENT)
    if not isinstance(name, str) or name not in (
        *POSES,
        ALL_SEGMENTS,
        GAZE_BLINK,
        STUDIO_CYCLE,
        blink_clearance.SEGMENT,
    ):
        raise ValueError(
            f"표정 구간을 선택하세요. {', '.join((*POSES, ALL_SEGMENTS, GAZE_BLINK, STUDIO_CYCLE, blink_clearance.SEGMENT))}"
        )
    key = request.get(work_review.FIELD)
    if not isinstance(key, str) or key not in (items := work_review.entries(root)):
        raise ValueError("등록된 통합 두상 검수본을 지정하세요.")
    workers = request.get(WORKERS, 1)
    if type(workers) is not int or not 1 <= workers <= MAX_WORKERS:
        raise ValueError(f"검사 작업자 수는 1~{MAX_WORKERS} 정수로 지정하세요.")
    if workers > 1 and (not full_head or name not in PARALLEL_SEGMENTS):
        raise ValueError(
            "병렬 검사는 전체 두상의 표정 순환과 독립 시선 검사에서만 지원합니다."
        )
    if name == blink_clearance.SEGMENT and (STEPS in request or FULL_HEAD in request):
        raise ValueError(
            "연속 폐안 간격 검사는 구간 분할과 전체 표본 옵션을 받지 않습니다."
        )
    if name == GAZE_BLINK and STEPS in request:
        raise ValueError("독립 시선 검사는 고정 표본으로 실행합니다.")
    sequence = [] if name == GAZE_BLINK else list(samples(request.get(STEPS, 4)))
    item = items[key]
    blob = work_review.read_asset(root, item, work_review.MODEL)
    model = geometry.parse_binary_model(blob, readonly=True)
    if not {replay_mouth.JAW, *ocular_rig.BONES}.issubset(model.names):
        raise ValueError("턱과 양쪽 안구 회전 본이 필요합니다.")
    if name == blink_clearance.SEGMENT:
        return dict(
            reviewId=key,
            sourceHash=item[work_review.MODEL]["sha256"],
            **blink_clearance.inspect(model, pose, PART_NAMES),
        )
    checks = []
    if workers > 1:
        if name == GAZE_BLINK:
            _, pivots = pose(model, np.zeros(8))
            sequence = list(gaze_cases(pivots))
        checks = parallel_checks(blob, sequence, name, workers)
    elif name == GAZE_BLINK:
        checks = inspect_gaze(model, full_head)
    elif sequence:
        checks = sequence_checks(model, sequence, name, full_head)
    return {
        "reviewId": key,
        "sourceHash": item[work_review.MODEL]["sha256"],
        "segment": name,
        "samples": checks,
        "passed": all(row["passed"] for row in checks),
    }
