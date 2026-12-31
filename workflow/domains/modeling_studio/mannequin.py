"""분리형 A 자세 마네킨의 관절 중심과 부품별 웨이트를 바인드 자세에서 계산한다."""

import numpy as np
from scipy.spatial.transform import Rotation

from . import anatomy, topology
from .animation import append_animation_clip
from .contract import HUMANOID_BONE_NAMES, SOURCE_FRAME_RATE
from .geometry import GLB_VECTOR_FORMAT, NODE_POSITION_FIELD, VERTEX_POSITION_FIELD

BIND = "bindMannequin"
CLIP = "Studio.Bend"
HEAD = "Head"
SKULL = "SkullMesh"
TRUNK = "Trunk"
SIDES = ("_L", "_R")
EYE = "Eye"
SHOULDER = "UpperArm"
ELBOW = "UpperArmJoint"
FOREARM = "Forearm"
THIGH = "Thigh"
KNEE = "ThighJoint"
SHIN = "Shin"
REQUIRED = {HEAD, TRUNK} | {
    part + side
    for part in (EYE, SHOULDER, ELBOW, FOREARM, THIGH, KNEE, SHIN)
    for side in SIDES
}
WRIST = "wrist"
HIP = "hip"
ANKLE = "ankle"


def landmark(part, region=None):
    points, primitive = part
    if region:
        rings = (
            primitive.get("extras", {})
            .get(topology.QUAD_DATA, {})
            .get(anatomy.RINGS, [])
        )
        matches = [r for r in rings if r["region"] == region]
        if len(matches) != 3:
            raise ValueError(f"{region} 기준 루프 세 개가 필요합니다.")
        points = points[matches[1]["vertices"]]
    return (points.min(0) + points.max(0)) * 0.5


def joint_positions(parts):
    """본 순서는 공용 휴머노이드 계약을 따른다. 중앙 본은 두상과 양쪽 골반 높이에 맞춘다."""
    points = np.zeros((len(HUMANOID_BONE_NAMES), 3))
    for i, side in enumerate(SIDES):
        points[1 + i] = landmark(parts[THIGH + side], HIP)
        points[4 + i] = landmark(parts[KNEE + side])
        points[7 + i] = landmark(parts[SHIN + side], ANKLE)
        shin = parts[SHIN + side][0]
        points[7 + i, 1] *= 0.68
        points[10 + i] = [
            points[7 + i, 0],
            points[7 + i, 1] * 0.4,
            shin[:, 2].max() * 0.65,
        ]
        upper = parts[SHOULDER + side][0]
        cap = upper[upper[:, 1] >= np.percentile(upper[:, 1], 92)]
        points[16 + i] = cap.mean(0)
        points[13 + i] = points[16 + i] * [0.42, 1, 1]
        points[18 + i] = landmark(parts[ELBOW + side])
        points[20 + i] = landmark(parts[FOREARM + side], WRIST)
    points[0] = points[1:3].mean(0)
    points[15] = landmark(parts[SKULL])
    points[12] = [0, parts[SKULL][0][:, 1].min(), 0]
    for idx, t in ((3, 0.32), (6, 0.57), (9, 0.8)):
        points[idx] = (1 - t) * points[0] + t * points[12]
    return points


def blend(vertices, first, second, amount):
    weights = np.zeros((len(vertices), 4))
    weights[:, 1] = np.clip(amount, 0, 1)
    weights[:, 0] = 1 - weights[:, 1]
    joints = np.zeros_like(weights, dtype=int)
    joints[:, 0] = first
    joints[:, 1] = second
    return joints, weights


def weights_for_part(name, v, joints):
    if name == SKULL or name.startswith(EYE):
        return blend(v, 15, 15, 0)
    if name == TRUNK:
        chain = np.array([0, 3, 6, 9, 12])
        heights = joints[chain, 1]
        index = np.clip(np.searchsorted(heights, v[:, 1]) - 1, 0, len(chain) - 2)
        return blend(
            v,
            chain[index],
            chain[index + 1],
            (v[:, 1] - heights[index]) / (heights[index + 1] - heights[index]),
        )
    side = SIDES.index(name[-2:])
    part = name[:-2]
    # 접합부 근처의 양쪽 끝은 같은 비율로 회전시키고 근복 쪽으로 점차 풀어 준다.
    arm = part in (SHOULDER, ELBOW, FOREARM)
    parent, hinge, tip = (
        (16 + side, 18 + side, 20 + side) if arm else (1 + side, 4 + side, 7 + side)
    )
    if part in (ELBOW, KNEE):
        return blend(v, parent, parent, 0)
    proximal = part in (SHOULDER, THIGH)
    direction = joints[parent if proximal else tip] - joints[hinge]
    along = (v - joints[hinge]) @ (direction / np.linalg.norm(direction))
    fade = np.maximum(0, along) / (0.05 if arm else 0.085)
    hinge_mix = 0.45 / (1 + fade**2)
    if proximal:
        ids, weights = blend(v, parent, hinge, hinge_mix)
        if not arm:
            # 골반에 가까운 허벅지 끝은 몸통 쪽에 남겨 접합부 돌출을 완화한다.
            u = np.clip((v[:, 1] - joints[parent, 1]) / 0.27 + 0.5, 0, 1)
            pelvis = u * u * (3 - 2 * u)
            weights[:, :2] *= 1 - pelvis[:, None]
            weights[:, 2] = pelvis
        return ids, weights
    axis = joints[tip] - joints[hinge]
    distance = (v - joints[tip]) @ (axis / np.linalg.norm(axis))
    t = np.clip(0.5 + distance / 0.09 if arm else (0.22 - v[:, 1]) / 0.175, 0, 1)
    ids, weights = blend(v, hinge, tip, t * t * (3 - 2 * t))
    ids[:, 2] = parent
    hinge_mix *= weights[:, 0]
    weights[:, 2] = hinge_mix
    weights[:, 0] -= hinge_mix
    return ids, weights


def append_bend(model, angle):
    """한 주기 동안 팔꿈치와 무릎을 굽힌 뒤 원래 자세로 복귀한다."""
    pos, rot = model.default_local_transforms()
    half = np.sin(np.linspace(0, np.pi / 2, SOURCE_FRAME_RATE // 2 + 1)) ** 2
    phase = np.r_[half, half[-2::-1]]
    pos = np.repeat(pos[None], len(phase), 0)
    rot = np.repeat(rot[None], len(phase), 0)
    targets = []
    for side, sign in enumerate((1, -1)):
        for bone, axis, degree in (
            (18, [-0.73, -sign * 0.683, 0], angle),
            (1, [1, 0, 0], -angle * 0.5),
            (4, [1, 0, 0], angle),
            (7, [1, 0, 0], -angle * 0.5),
            (20, [0, 0, sign], 15),
        ):
            node = model.names[HUMANOID_BONE_NAMES[bone + side]]
            rot[:, node] = Rotation.from_rotvec(
                phase[:, None]
                * np.deg2rad(degree)
                * np.array(axis)
                / np.linalg.norm(axis)
            ).as_matrix()
            targets.append(node)
    # 좌우 발의 회전을 상쇄한 상태에서 발목 중점을 고정해 골반을 내린다.
    feet = [model.names[HUMANOID_BONE_NAMES[i]] for i in (7, 8)]
    hips = model.names[HUMANOID_BONE_NAMES[0]]
    anchors = model.calculate_world_transforms(pos, rot)[:, feet][:, :, :3, 3].mean(1)
    pos[:, hips] += anchors[0] - anchors
    targets.append(hips)
    append_animation_clip(model, CLIP, pos, rot, targets)


def bind(model, edit):
    from .modeling import bind_character_meshes

    if (
        model.document.get("skins")
        or model.document.get("animations")
        or set(model.names) != REQUIRED
        or len(model.nodes) != len(REQUIRED)
    ):
        raise ValueError("루프를 생성한 분리형 표준 마네킨이 필요합니다.")
    transforms = model.calculate_world_transforms()
    parts = {}
    for node, primitive, v, _ in model.collect_mesh_parts():
        info = model.nodes[node]
        if (
            node in model.parents
            or not np.allclose(transforms[node, :3, :3], np.eye(3))
            or primitive.get("targets")
        ):
            raise ValueError("루트의 이동만 있는 정적 부품을 사용하세요.")
        if info["name"] == HEAD:
            info["name"] = SKULL
        if np.any(transforms[node, :3, 3]):
            v = (v + transforms[node, :3, 3]).astype(np.float32)
            primitive["attributes"][VERTEX_POSITION_FIELD] = (
                model.append_accessor_values(
                    v, GLB_VECTOR_FORMAT, include_value_bounds=True
                )
            )
            info.pop(NODE_POSITION_FIELD, None)
        parts[info["name"]] = (v, primitive)
    model.rebuild_parent_lookup()
    joints = joint_positions(parts)
    bind_character_meshes(model, joints, weights_for_part)
    if edit.get("testClip", False):
        angle = float(edit.get("angle", 90))
        if not 0 < angle <= 140:
            raise ValueError("시험 굽힘 각도는 0 초과 140도 이하입니다.")
        append_bend(model, angle)
