"""두상 원래 정점 번호를 유지하고 귀의 선택 모서리만 양면에서 분할한다."""

import numpy as np
from . import display_glb, geometry, replay_brow, replay_lashes, surface
from .replay_aperture import smooth

COLOR = "COLOR_0"
INDEX_COMPONENT = 5125
JOINT_COMPONENT = 5123
EDGE_ORDER = ((0, 1), (1, 2), (2, 0))


def split(faces, selected):
    """끝점이 모두 선택된 모서리만 나눈다. 경계 삼각형은 두 개, 내부는 네 개로 분할한다."""
    counts = selected[faces].sum(1)
    local = faces[counts >= 2]
    if not len(local):
        raise ValueError("분할할 귀 모서리가 없습니다.")
    owners = {}
    for a, b, c in local.tolist():
        for u, v, w in ((a, b, c), (b, c, a), (c, a, b)):
            if selected[u] and selected[v]:
                owners.setdefault(tuple(sorted((u, v))), []).append(w)
    if any(len(pair) != 2 for pair in owners.values()):
        raise ValueError("닫힌 두상에서 두 면을 공유하는 모서리만 분할합니다.")
    lookup = {edge: len(selected) + i for i, edge in enumerate(owners)}
    children = []
    for face in local.tolist():
        for i, j in EDGE_ORDER:
            a, b, c = face[i], face[j], face[(i + 2) % 3]
            if selected[a] and selected[b]:
                break
        ab = lookup[tuple(sorted((a, b)))]
        if selected[c]:
            bc = lookup[tuple(sorted((b, c)))]
            ca = lookup[tuple(sorted((c, a)))]
            children.extend(((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)))
        else:
            children.extend(((a, ab, c), (ab, b, c)))
    return (
        np.vstack((faces[counts < 2], children)),
        np.array(list(owners)),
        np.array(list(owners.values())),
    )


def _stencil(points, faces, weight):
    """새 모서리점에만 Loop 보간을 적용하며 기존 정점과 선택 경계는 고정한다."""
    if (
        weight.shape != (len(points),)
        or not np.isfinite(weight).all()
        or np.any((weight < 0) | (weight > 1))
    ):
        raise ValueError("정점별 세분화 가중치는 0~1 범위입니다.")
    triangles, edges, opposite = split(faces, weight > 0)
    return triangles, edges, opposite


def interpolate(points, edges, opposite, weight):
    mid = points[edges].mean(1)
    blend = weight[edges].min(1)[:, None] * 0.25
    extra = mid + blend * (points[opposite].mean(1) - mid)
    return np.vstack((points, extra))


def refine(points, faces, weight):
    triangles, edges, opposite = _stencil(points, faces, weight)
    return interpolate(points, edges, opposite, weight), triangles, edges


def skin_extension(joints, weights, edges, opposite, weight):
    """본 번호가 다른 슬롯을 합산한다. 4개를 넘는 영향은 조용히 버리지 않는다."""
    extra_joints = np.zeros((len(edges), 4), dtype=joints.dtype)
    extra_weights = np.zeros((len(edges), 4), dtype=float)
    for i, (edge, others) in enumerate(zip(edges, opposite, strict=True)):
        blend = weight[edge].min() * 0.25
        influence = {}
        for pair, factor in ((edge, 1 - blend), (others, blend)):
            for bone, value in zip(
                joints[pair].ravel(), weights[pair].ravel(), strict=True
            ):
                if value > 0 and factor > 0:
                    influence[bone] = influence.get(bone, 0.0) + value * factor * 0.5
        if not influence or len(influence) > 4:
            raise ValueError(
                "세분화한 정점의 본 영향을 원본 GLB 형식으로 보존할 수 없습니다."
            )
        for slot, (bone, value) in enumerate(
            sorted(influence.items(), key=lambda item: (-item[1], item[0]))
        ):
            extra_joints[i, slot] = bone
            extra_weights[i, slot] = value
        extra_weights[i] /= extra_weights[i].sum()
    return np.vstack((joints, extra_joints)), np.vstack((weights, extra_weights))


def build(blob, *, region_weight=None):
    model = geometry.parse_binary_model(blob)
    _, primitive, points, faces, _ = surface.read_part(model, 0)
    x, y, z = points.T * 1000
    weight = (
        smooth((abs(x) - 64) / 6)
        * smooth((88 - abs(x)) / 6)
        * smooth((y - 798) / 8)
        * smooth((834 - y) / 8)
        * smooth((-z - 11) / 6)
        * smooth((33 + z) / 7)
    )
    weight[replay_lashes.SOCKET_START :] = 0
    if region_weight is not None:
        weight = np.asarray(region_weight, dtype=float)
    triangles, edges, opposite = _stencil(points, faces, weight)
    result = interpolate(points, edges, opposite, weight)
    result = result.astype(np.float32).astype(float)
    normals = surface.calculate_vertex_normals(result, triangles)
    attrs = primitive[display_glb.ATTRIBUTES]
    pos, norm = geometry.VERTEX_POSITION_FIELD, geometry.VERTEX_NORMAL_FIELD
    joints, weights = geometry.VERTEX_JOINT_FIELD, geometry.VERTEX_WEIGHT_FIELD
    if set(attrs) != {pos, norm, joints, weights, COLOR}:
        raise ValueError("두상 정점 속성 구성을 확인하세요.")

    def vec(values):
        return model.append_accessor_values(
            values, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    bones = model.read_accessor_values(attrs[joints])
    skin = model.read_accessor_values(attrs[weights])
    colors = model.read_accessor_values(attrs[COLOR])
    if region_weight is None:
        if any(
            not np.array_equal(values[edges[:, 0]], values[edges[:, 1]])
            for values in (bones, skin)
        ):
            raise ValueError("귀 모서리의 양 끝 스킨이 서로 다릅니다.")
        bones = np.vstack((bones, bones[edges[:, 0]]))
        skin = np.vstack((skin, skin[edges[:, 0]]))
        colors = np.vstack((colors, colors[edges].mean(1)))
    else:
        bones, skin = skin_extension(bones, skin, edges, opposite, weight)
        colors = interpolate(colors, edges, opposite, weight)
    attrs[COLOR] = vec(colors)
    attrs[joints] = model.append_accessor_values(
        bones, geometry.GLB_QUATERNION_FORMAT, JOINT_COMPONENT
    )
    attrs[weights] = model.append_accessor_values(skin, geometry.GLB_QUATERNION_FORMAT)
    attrs[pos], attrs[norm] = vec(result), vec(normals)
    primitive[display_glb.INDICES] = model.append_accessor_values(
        triangles, geometry.GLB_SCALAR_FORMAT, INDEX_COMPONENT
    )
    for target in primitive[display_glb.TARGETS]:
        offsets = model.read_accessor_values(target[pos])
        if region_weight is None and np.any(offsets[edges]):
            raise ValueError("표정 변형 영역과 귀 세분화 영역이 겹칩니다.")
        extended = (
            interpolate(offsets, edges, opposite, weight)
            if region_weight is not None
            else np.vstack((offsets, np.zeros((len(edges), 3))))
        )
        target[pos] = vec(extended)
        target[norm] = vec(
            replay_brow.morph_normal_delta(result, triangles, normals, extended)
        )
    return display_glb.compact_model(model)
