"""좌우 구형 안구의 광축을 +Z에 정렬하고 공통 부모 아래 독립 회전 본을 연결한다."""

import numpy as np

from . import (
    appearance,
    display_glb,
    eye_review,
    geometry,
    mannequin_socket,
    region_transfer,
    surface,
)

LASH_NAMES = ("UpperLash_L", "UpperLash_R")
ROOT = "GazeRoot"
SKINS = "skins"
SKIN = "skin"
ANIMATIONS = "animations"
ATTRIBUTES = "attributes"
UNSIGNED_SHORT = 5123
BONES = eye_review.INDEPENDENT_EYE_BONES[::-1]
MARGIN = 0.0005


def fit_socket(points, faces, center, radius):
    """안구 근처에만 부드럽게 여유를 둔다. 면 뒤집힘 또는 음수 간격이면 폐기한다."""
    if not 0 < radius < center[0] - MARGIN or not np.isfinite(center).all():
        raise ValueError("안구 반경과 양쪽 중심 사이 간격을 확인하세요.")
    centers = np.broadcast_to(center, points.shape).copy()
    centers[points[:, 0] < 0, 0] *= -1
    delta = points - centers
    distance = np.linalg.norm(delta, axis=1)
    if distance.min() <= 0:
        raise ValueError("안와 표면에 안구 중심이 있습니다.")
    gap = radius + MARGIN - distance
    falloff = 2 * MARGIN
    lift = falloff * np.logaddexp(0, gap / falloff)
    lift[gap < -12 * MARGIN] = 0
    fitted = points + delta * (lift / distance)[:, None]
    region_transfer.verify(points, fitted, faces, [])
    return fitted


def eye_colors(offset, sign, iris_radius):
    """홍채와 동공의 반경은 구면 중심축의 직교 투영에서 측정한다."""
    x, y, z = offset.T / iris_radius
    distance = np.hypot(x, y)
    smooth = mannequin_socket.smooth
    white = (
        np.array([249, 221, 195])
        - np.clip(y * 57, 0, 47)[:, None]
        - 35 * smooth((abs(x) - 1.2) / 0.6)[:, None]
    )
    iris = np.array([144, 70, 14]) - np.tanh((y + 0.13) / 0.4)[:, None] * [55, 40, 9]
    iris -= np.exp(-(((distance - 0.92) / 0.10) ** 2))[:, None] * [81, 41, 12]
    iris += (np.array([42, 17, 4]) - iris) * smooth((0.41 - distance) / 0.10)[:, None]
    iris += (255 - iris) * np.exp(-((x * sign + 0.18) ** 2 + (y - 0.4) ** 2) / 0.021)[
        :, None
    ]
    pigment = smooth((1.04 - distance) / 0.105) * (z > 0)
    return np.clip((white + (iris - white) * pigment[:, None]) / 255, 0, 1) ** 2.2


def bind_eye(model, item, center, radius, iris_radius, joint, sign):
    node, primitive, points, faces, transform = item
    local = points - transform[:3, 3]
    lengths = np.linalg.norm(local, axis=1)
    if lengths.min() <= 0 or np.ptp(lengths) > 1e-5:
        raise ValueError("중심이 정렬된 구형 안구를 사용하세요.")
    offset = local * (radius / lengths)[:, None]
    model.nodes[node].pop(geometry.NODE_POSITION_FIELD, None)
    model.nodes[node][SKIN] = 0
    surface.write_part(model, (*item[:4], np.eye(4)), offset + center, faces)
    attrs = primitive[ATTRIBUTES]
    attrs[appearance.VERTEX_COLOR_FIELD] = model.append_accessor_values(
        eye_colors(offset, sign, iris_radius), geometry.GLB_VECTOR_FORMAT
    )
    joints = np.zeros((len(points), 4), dtype=np.uint16)
    joints[:, 0] = joint
    weights = np.zeros_like(joints, dtype=float)
    weights[:, 0] = 1
    attrs[geometry.VERTEX_JOINT_FIELD] = model.append_accessor_values(
        joints, geometry.GLB_QUATERNION_FORMAT, UNSIGNED_SHORT
    )
    attrs[geometry.VERTEX_WEIGHT_FIELD] = model.append_accessor_values(
        weights, geometry.GLB_QUATERNION_FORMAT
    )


def build(source, center, radius, iris_radius, *, preserve_socket=False):
    """마네킨의 정적 두상과 두 안구를 새 GLB로 반환한다. 중심은 +X 쪽 월드 미터 좌표다."""
    model = geometry.parse_binary_model(display_glb.compact(source))
    center = np.asarray(center, float)
    if center.shape != (3,) or not 0 < iris_radius < radius:
        raise ValueError("홍채 반경과 구 중심을 확인하세요.")
    if SKINS in model.document or ANIMATIONS in model.document or model.parents:
        raise ValueError("독립된 정적 두상과 안구가 필요합니다.")
    parts = list(model.collect_mesh_parts())
    names = tuple(model.nodes[i].get("name") for i, *_ in parts)
    if names != mannequin_socket.PART_NAMES and not (
        preserve_socket and names == mannequin_socket.PART_NAMES + LASH_NAMES
    ):
        raise ValueError("두상과 좌우 안구, 선택적인 윗속눈썹 한 쌍의 순서를 확인하세요.")
    items = [surface.read_part(model, i) for i in range(3)]
    if any(not np.allclose(item[-1][:3, :3], np.eye(3)) for item in items):
        raise ValueError("기본 자세 회전을 먼저 적용하세요.")
    head = items[0]
    if not preserve_socket:
        fitted = fit_socket(head[2], head[3], center, radius)
        surface.write_part(model, head, fitted, head[3])
    root = model.append_model_node(ROOT)
    bones = []
    inverse = np.tile(np.eye(4), (2, 1, 1))
    for index, sign in enumerate((1, -1)):
        pivot = center * [sign, 1, 1]
        bones.append(
            model.append_model_node(BONES[index], root, translation=pivot.tolist())
        )
        inverse[index, :3, 3] = -pivot
        bind_eye(model, items[index + 1], pivot, radius, iris_radius, index, sign)
    matrices = model.append_accessor_values(
        inverse.transpose(0, 2, 1), geometry.GLB_MATRIX_FORMAT
    )
    model.document[SKINS] = [
        {"skeleton": root, "joints": bones, "inverseBindMatrices": matrices}
    ]
    data = model.serialize_binary_model()
    saved = geometry.parse_binary_model(data, readonly=True)
    _, _, points, faces, _ = surface.read_part(saved, 0)
    for index, sign in enumerate((1, -1)):
        globe = surface.read_part(saved, index + 1)[2]
        clearance = mannequin_socket.rotation_clearance(
            points, faces, globe, center * [sign, 1, 1]
        )
        if clearance <= 0:
            raise ValueError("안구가 안와에 닿습니다.")
    return data


def bind_existing_globes(source, iris_radius):
    """기존 두상과 대칭 구의 중심을 보존한다. 안와 간격은 저장본에서 검사한다."""
    model = geometry.parse_binary_model(source, readonly=True)
    centers = []
    radii = []
    for index in (1, 2):
        _, _, points, _, transform = surface.read_part(model, index)
        pivot = transform[:3, 3]
        centers.append(pivot)
        radii.append(np.linalg.norm(points - pivot, axis=1).mean())
    if (
        not np.allclose(centers[0] * [-1, 1, 1], centers[1], atol=1e-7, rtol=0)
        or abs(radii[0] - radii[1]) > 1e-7
    ):
        raise ValueError("좌우 안구 중심과 반경의 대칭을 확인하세요.")
    if not 0 < radii[0] < centers[0][0]:
        raise ValueError("안구가 중심선을 넘습니다.")
    return build(source, centers[0], radii[0], iris_radius, preserve_socket=True)
