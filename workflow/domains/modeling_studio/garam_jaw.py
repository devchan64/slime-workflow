"""r27.16 통합 메시 전용. 원래 스킨과 모션을 유지하며 턱 경계를 보정하고 하악을 바인드한다."""

import hashlib

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial.transform import Rotation

from . import geometry, jaw_boundary, modeling
from .facial_expression import smooth
from .mannequin import HEAD
from .ocular_rig import UNSIGNED_SHORT
from .replay_mouth import JAW

STAGE = "garamJaw"
SOURCE = "r27.16"
SOURCE_HASH = "4bd5c7e34c2e99835d207234a3555d0f5f6eeecead63e96bc178796e587cf45e"
CHIN = "Chin"
ANGLES = ("JawAngle_L", "JawAngle_R")
BONES = (JAW, CHIN, *ANGLES)
PIVOT = np.array([0, 1.499, -0.006])
OPEN_DEGREES = (0, 1, 2, 3, 4)
MM = 1000
RIG_TAG = "garamJawSource"


def sculpt(points, faces, calibration):
    """원화 높이를 완화해 적용한다. 미검출 구간은 이 기준본의 중립 단면 근삿값으로 연결한다."""
    before = jaw_boundary.inspect(points, faces, calibration)
    heights = [sample["referenceYmm"] for sample in before["samples"]]
    target = gaussian_filter1d(heights, 1.8, mode="nearest")
    x, y, z = points.T * MM
    width = smooth((abs(x) - 14) / 20) * smooth((97 - abs(x)) / 15)
    depth = smooth((z + 21) / 20) * smooth((63 - z) / 22)
    blend = width * depth * smooth((y - 1408) / 19) * smooth((1503 - y) / 19)
    base = np.interp(z, [0, 10, 20, 30, 38], [1464, 1459, 1454, 1447, 1440])
    offset = y - base
    amount = np.interp(z, [0, 20, 38], [10, 13, 19])
    profile = np.tanh(offset / 7) - np.tanh(offset / 10)
    adjusted = points.copy()
    adjusted[:, 0] += np.sign(x) * blend * amount * profile * .4 / MM
    height_delta = .9 * (np.interp(z, jaw_boundary.Z_MM, target) - base) - .2 * offset
    adjusted[:, 1] += blend * height_delta * np.exp(-(offset / 24) ** 2) / MM
    # 턱각을 내릴 때 정면 하악 폭이 함께 늘어나는 현상을 제한한다.
    lateral = smooth((abs(x) - 28) / 26) * smooth((98 - abs(x)) / 16)
    lateral *= smooth((z + 18) / 22) * smooth((86 - z) / 27)
    lateral *= smooth((y - 1400) / 24) * smooth((1505 - y) / 21)
    adjusted[:, 0] -= .0028 * np.sign(x) * lateral * np.exp(-((adjusted[:, 1] * MM - 1454) / 23) ** 2)
    return adjusted.astype(np.float32)


def bind_nodes(model, skin, boundary):
    """월드 피벗과 양쪽 턱각 표면 안쪽을 Head 및 Jaw의 로컬 좌표로 바꾼다."""
    head = model.names[HEAD]
    transform = model.calculate_world_transforms()[head]
    pivot = np.linalg.solve(transform, [*PIVOT, 1])[:3]
    jaw = model.append_model_node(JAW, head, translation=pivot.tolist(), extras={RIG_TAG: SOURCE_HASH})
    locations = {CHIN: np.array([0, 1.429, .076])}
    sample = boundary["samples"][5]
    for name, anchor in zip(ANGLES, (sample["positiveAnchor"], sample["negativeAnchor"])):
        point = np.array(anchor["worldMm"]) / MM
        point[0] *= .80
        locations[name] = point
    for name, point in locations.items():
        model.append_model_node(name, jaw, translation=(point - PIVOT).tolist())
    model.rebuild_parent_lookup()
    nodes = [model.names[name] for name in BONES]
    inverse = np.linalg.inv(model.calculate_world_transforms()[nodes]).transpose(0, 2, 1)
    old = model.read_accessor_values(skin["inverseBindMatrices"])
    skin["inverseBindMatrices"] = model.append_accessor_values(
        np.vstack([old, inverse.reshape(-1, 16)]), geometry.GLB_MATRIX_FORMAT)
    skin["joints"].extend(nodes)


def jaw_weights(points, joints, weights, head_slot, first):
    """Head 지분만 분배한 뒤 큰 네 가중치를 유지한다. 턱이 닿지 않는 정점은 그대로 둔다."""
    x, y, z = points.T * MM
    influence = smooth((z + 16) / 47) * smooth((84 - abs(x)) / 23)
    influence *= smooth((y - 1399) / 32) * smooth((1479 - y) / 40)
    share = weights * (joints == head_slot) * influence[:, None]
    chin = .45 * smooth((z - 40) / 40)
    angle = .42 * smooth((abs(x) - 24) / 25) * smooth((60 - z) / 40)
    split = np.column_stack((1 - chin - angle, chin, angle * (x > 0), angle * (x < 0)))
    amounts = np.column_stack((weights - share, share.sum(axis=1)[:, None] * split))
    slots = np.column_stack((joints, np.broadcast_to(np.arange(first, first + 4), joints.shape)))
    keep = np.argsort(-amounts, axis=1, kind="stable")[:, :4]
    selected = np.take_along_axis(amounts, keep, axis=1)
    changed = share.sum(axis=1) > 0
    output = joints.copy()
    output[changed] = np.take_along_axis(slots, keep, axis=1)[changed]
    values = weights.copy()
    values[changed] = (selected / selected.sum(axis=1, keepdims=True))[changed]
    return output, values


def build(data, calibration):
    if hashlib.sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("가람 턱 보정은 등록된 r27.16 원본만 지원합니다.")
    model = geometry.parse_binary_model(data)
    node, part, original, faces = next(iter(model.collect_mesh_parts()))
    points = sculpt(original.astype(float), faces, calibration)
    report = jaw_boundary.inspect(points.astype(float), faces, calibration)
    if not report["passed"]:
        raise ValueError("턱선 추정 검수를 통과하지 못했습니다.")
    skin = model.document["skins"][model.nodes[node]["skin"]]
    attrs = part["attributes"]
    joints, weights = jaw_weights(
        points.astype(float), model.read_accessor_values(attrs[geometry.VERTEX_JOINT_FIELD]),
        model.read_accessor_values(attrs[geometry.VERTEX_WEIGHT_FIELD]),
        skin["joints"].index(model.names[HEAD]), len(skin["joints"]))
    bind_nodes(model, skin, report)
    unique, ids = np.unique(points.astype(float), axis=0, return_inverse=True)
    ids = ids.ravel()
    normals = model.read_accessor_values(attrs[geometry.VERTEX_NORMAL_FIELD]).copy()
    changed = np.any(original != points, axis=1)
    adjacent = np.unique(ids[faces[changed[faces].any(axis=1)]])
    affected = np.isin(ids, adjacent)
    calculated = modeling.calculate_vertex_normals(unique, ids[faces])
    normals[affected] = calculated[ids[affected]]
    attrs[geometry.VERTEX_POSITION_FIELD] = model.append_accessor_values(
        points, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True)
    attrs[geometry.VERTEX_NORMAL_FIELD] = model.append_accessor_values(normals, geometry.GLB_VECTOR_FORMAT)
    attrs[geometry.VERTEX_JOINT_FIELD] = model.append_accessor_values(joints, geometry.GLB_QUATERNION_FORMAT, UNSIGNED_SHORT)
    attrs[geometry.VERTEX_WEIGHT_FIELD] = model.append_accessor_values(weights, geometry.GLB_QUATERNION_FORMAT)
    return model.serialize_binary_model()


def pose(model, angle):
    """회전은 임시 행렬에만 적용한다. 기준 표정과 애니메이션은 변경하지 않는다."""
    node, part, points, _ = next(iter(model.collect_mesh_parts()))
    positions, rotations = model.default_local_transforms()
    rotations[model.names[JAW]] = Rotation.from_euler("x", angle, degrees=True).as_matrix()
    matrices = model.calculate_vertex_matrices(node, part, model.calculate_world_transforms(positions, rotations))
    return np.einsum("ijk,ik->ij", matrices[:, :3, :3], points) + matrices[:, :3, 3]


def face_vectors(points, faces):
    a, b, c = points[faces].transpose(1, 0, 2)
    return np.cross(b - a, c - a)


def inspect_rig(model, boundary):
    """등록한 가람 하악에서만 표면 기준점의 이동과 회전 단계별 면 방향을 확인한다."""
    jaw = model.names.get(JAW)
    if jaw is None or model.nodes[jaw].get("extras", {}).get(RIG_TAG) != SOURCE_HASH:
        return None
    node, part, points, faces = next(iter(model.collect_mesh_parts()))
    skin = model.document["skins"][model.nodes[node]["skin"]]
    attrs = part["attributes"]
    joints = model.read_accessor_values(attrs[geometry.VERTEX_JOINT_FIELD])
    weights = model.read_accessor_values(attrs[geometry.VERTEX_WEIGHT_FIELD])
    counts = {}
    for name in BONES:
        index = skin["joints"].index(model.names[name])
        counts[name] = int(np.count_nonzero((joints == index) & (weights > 0)))
    neutral = pose(model, 0)
    rest_error = float(np.linalg.norm(neutral - points, axis=1).max() * MM)
    vectors = face_vectors(neutral, faces)
    anchors = [anchor for sample in boundary["samples"]
               for anchor in (sample["negativeAnchor"], sample["positiveAnchor"]) if anchor]
    steps = []
    for angle in OPEN_DEGREES:
        moved = pose(model, angle)
        changed = face_vectors(moved, faces)
        flipped = int(np.count_nonzero((vectors * changed).sum(axis=1) <= 0))
        delta = (moved - neutral) * MM
        travel = [float(np.linalg.norm(a["barycentric"] @ delta[faces[a["triangle"]]])) for a in anchors]
        steps.append(dict(degrees=angle, reversedFaces=flipped, minAnchorMotionMm=min(travel, default=0),
                          maxMotionMm=float(np.linalg.norm(delta, axis=1).max())))
    hierarchy = model.parents.get(jaw) == model.names[HEAD] and all(
        model.parents.get(model.names[name]) == jaw for name in BONES[1:])
    passed = (hierarchy and all(counts.values()) and rest_error < .001 and boundary["passed"]
              and len(anchors) == 2 * len(jaw_boundary.Z_MM)
              and all(not step["reversedFaces"] and (not step["degrees"] or step["minAnchorMotionMm"] > 0)
                      for step in steps))
    return dict(passed=passed, weightedVertices=counts, anchorCount=len(anchors),
                restErrorMm=rest_error, steps=steps, maxDegrees=max(OPEN_DEGREES))
