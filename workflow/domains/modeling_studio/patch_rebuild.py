"""단일 원판의 내부를 교체한다. 공통 테두리는 복제하지 않고 원본의 정점을 공유한다."""
from collections import defaultdict

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components

from .geometry import (
    VERTEX_POSITION_FIELD, VERTEX_NORMAL_FIELD, VERTEX_JOINT_FIELD,
    VERTEX_WEIGHT_FIELD, GLB_QUATERNION_FORMAT,
)
from .topology import QUAD_DATA

REPLACE = "replacePatch"
MAX_PATCH_FACES = 20000
MAX_OFFSET = 0.05
INTERPOLATED_PREFIXES = ("TEXCOORD_", "COLOR_")
POSITION_FIELDS = {VERTEX_POSITION_FIELD, VERTEX_NORMAL_FIELD}
SKIN_FIELDS = {VERTEX_JOINT_FIELD, VERTEX_WEIGHT_FIELD}
FLOAT = 5126
UNSIGNED_SHORT = 5123


def disk_rim(faces):
    """한 방향으로 순회 가능한 테두리와 변으로 연결된 원판인지 확인한다."""
    if len(faces) > MAX_PATCH_FACES or not len(faces):
        raise ValueError("교체할 면 개수를 확인하세요.")
    edges = faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    unique, inverse, counts = np.unique(
        np.sort(edges, axis=1), axis=0, return_inverse=True, return_counts=True
    )
    if (np.any(counts > 2) or len(np.unique(edges, axis=0)) != len(edges)
            or len(np.unique(faces)) - len(unique) + len(faces) != 1):
        raise ValueError("면 방향이 일관된 원판 영역만 교체할 수 있습니다.")
    order = np.argsort(inverse.ravel())
    start = (np.cumsum(counts) - counts)[counts == 2]
    graph = csr_matrix((np.ones(len(start)), (order[start] // 3, order[start + 1] // 3)),
                       shape=(len(faces), len(faces)))
    if connected_components(graph, directed=False, return_labels=False) != 1:
        raise ValueError("절제 영역이 분리되어 있습니다.")
    border = edges[counts[inverse.ravel()] == 1]
    successors = dict(map(tuple, border))
    if len(successors) != len(border) or len(border) < 3 or set(successors) != set(successors.values()):
        raise ValueError("테두리가 갈라지거나 닫히지 않았습니다.")
    rim = [min(successors)]
    while successors[rim[-1]] != rim[0]:
        rim.append(successors[rim[-1]])
    if len(rim) != len(border):
        raise ValueError("여러 경계가 있는 영역은 교체할 수 없습니다.")
    return np.asarray(rim, dtype=int)


def transfer_skin(joints, weights, anchors, factors):
    """세 원본 정점의 동일 관절 기여를 합산한다. 유효한 다섯 번째 본을 임의로 버리지 않는다."""
    indices = np.zeros((len(anchors), 4), dtype=np.uint16)
    values = np.zeros((len(anchors), 4))
    for row, (vertices, barycentric) in enumerate(zip(anchors, factors, strict=True)):
        influence = defaultdict(float)
        for vertex, factor in zip(vertices, barycentric, strict=True):
            for joint, weight in zip(joints[vertex], weights[vertex], strict=True):
                if weight * factor > 0:
                    influence[int(joint)] += float(weight * factor)
        if not 1 <= len(influence) <= 4:
            raise ValueError("스킨 영향 본을 네 개 이내로 보존할 수 없습니다.")
        indices[row, :len(influence)] = list(influence)
        values[row, :len(influence)] = list(influence.values())
    return indices, values / values.sum(axis=1, keepdims=True)


def remap_attributes(model, primitive, keep, anchors, factors):
    attributes = primitive["attributes"]
    available = set(attributes) - POSITION_FIELDS
    if available & SKIN_FIELDS and not SKIN_FIELDS <= available:
        raise ValueError("관절과 웨이트가 모두 필요합니다.")
    replacements = {}
    for field in available - SKIN_FIELDS:
        if not field.startswith(INTERPOLATED_PREFIXES):
            raise ValueError("이전할 수 없는 정점 속성이 있습니다.")
        accessor = attributes[field]
        values = model.read_accessor_values(accessor)
        interpolated = np.einsum("ij,ijk->ik", factors, values[anchors])
        kind = model.document["accessors"][accessor]["type"]
        replacements[field] = (np.vstack((values[keep], interpolated)), kind, FLOAT)
    if SKIN_FIELDS <= available:
        joints = model.read_accessor_values(attributes[VERTEX_JOINT_FIELD])
        weights = model.read_accessor_values(attributes[VERTEX_WEIGHT_FIELD])
        new_joints, new_weights = transfer_skin(joints, weights, anchors, factors)
        replacements[VERTEX_JOINT_FIELD] = (
            np.vstack((joints[keep], new_joints)), GLB_QUATERNION_FORMAT, UNSIGNED_SHORT
        )
        replacements[VERTEX_WEIGHT_FIELD] = (
            np.vstack((weights[keep], new_weights)), GLB_QUATERNION_FORMAT, FLOAT
        )
    for field, record in replacements.items():
        attributes[field] = model.append_accessor_values(*record)


def rebuild(model, part, edit, max_faces):
    """미리보기용 사본에서만 실행한다. 원래 경계를 순서까지 확인한 뒤 내부 속성을 보간한다."""
    _, primitive, points, faces, _ = part
    if QUAD_DATA in primitive.get("extras", {}) or primitive.get("extensions"):
        raise ValueError("사각형 또는 확장 메타데이터가 있는 메시입니다.")
    selected = np.asarray(edit["faceIndices"])
    if (selected.ndim != 1 or selected.dtype.kind not in ("i", "u")
            or not 0 < len(selected) <= MAX_PATCH_FACES or selected.min() < 0
            or selected.max() >= len(faces) or np.any(selected[1:] <= selected[:-1])):
        raise ValueError("절제할 면 번호를 중복 없이 오름차순으로 지정하세요.")
    rim = disk_rim(faces[selected])
    if not np.array_equal(rim, edit["rim"]):
        raise ValueError("기준 경계가 달라졌습니다.")
    remove = np.setdiff1d(faces[selected], rim)
    outside = np.delete(faces, selected, axis=0)
    if np.intersect1d(remove, outside).size:
        raise ValueError("내부 정점이 바깥 면과 연결돼 있습니다.")
    incident = faces[np.isin(faces, rim).any(axis=1)]
    links = incident[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    links, counts = np.unique(np.sort(links, axis=1), axis=0, return_counts=True)
    if np.intersect1d(links[counts != 2], rim).size:
        raise ValueError("기존 열린 경계에 닿는 패치입니다.")
    exterior = outside[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    exterior_links = set(map(tuple, exterior))
    if not all((b, a) in exterior_links for a, b in zip(rim, np.roll(rim, -1))):
        raise ValueError("기존 열린 경계는 교체하지 않습니다.")
    old = np.asarray(edit["anchorFaces"])
    factors = np.asarray(edit["barycentric"], dtype=float)
    offsets = np.asarray(edit["offsets"], dtype=float)
    if (old.ndim != 1 or old.dtype.kind not in ("i", "u") or not 0 < len(old) <= MAX_PATCH_FACES
            or not np.isin(old, selected).all() or factors.shape != (len(old), 3)
            or offsets.shape != factors.shape or not np.isfinite(factors).all()
            or not np.isfinite(offsets).all() or np.any(factors < 0)
            or not np.allclose(factors.sum(axis=1), 1, atol=1e-7, rtol=0)
            or np.any(np.linalg.norm(offsets, axis=1) > MAX_OFFSET)):
        raise ValueError("원본 삼각형과 무게중심 좌표, 50mm 이내의 변위를 확인하세요.")
    anchors = faces[old]
    added = np.einsum("ij,ijk->ik", factors, points[anchors]) + offsets
    triangles = np.asarray(edit["triangles"])
    if (triangles.ndim != 2 or triangles.shape[1] != 3 or triangles.dtype.kind not in ("i", "u")
            or len(outside) + len(triangles) > max_faces
            or not np.array_equal(np.unique(triangles), np.arange(len(rim) + len(added)))
            or not np.array_equal(disk_rim(triangles), np.arange(len(rim)))):
        raise ValueError("교체 패치의 정점 번호와 경계 방향이 맞지 않습니다.")
    keep = np.ones(len(points), dtype=bool)
    keep[remove] = False
    remap = np.cumsum(keep) - 1
    vertices = np.vstack((points[keep], added))
    local = np.r_[remap[rim], np.arange(keep.sum(), len(vertices))]
    combined = np.vstack((remap[outside], local[triangles]))
    remap_attributes(model, primitive, keep, anchors, factors)
    return vertices, combined, dict(removed=len(remove), inserted=len(added), boundary=len(rim))


DRAFT = "draft"
MAX_DRAFT_FACES = 1500


def refined_draft(faces, selected, part_index):
    """테두리를 유지하고 내부 변에만 중점을 추가한다. 원본 삼각형별 보간 좌표도 함께 반환한다."""
    if len(selected) > MAX_DRAFT_FACES:
        raise ValueError("패치 초안의 면 수가 너무 많습니다. 범위를 줄이세요.")
    rim = disk_rim(faces[selected])
    boundary = {tuple(sorted(edge)) for edge in zip(rim, np.roll(rim, -1))}
    indices = {int(vertex): i for i, vertex in enumerate(rim)}
    anchors, weights, triangles = [], [], []

    def add(key, face, factors):
        if key not in indices:
            indices[key] = len(indices)
            anchors.append(int(face))
            weights.append(factors.tolist())
        return indices[key]

    basis = np.eye(3)
    for face in selected:
        corners = faces[face]
        vertices = [add(int(v), face, basis[i]) for i, v in enumerate(corners)]
        polygon = []
        for i, vertex in enumerate(vertices):
            polygon.append(vertex)
            j = (i + 1) % 3
            key = tuple(sorted((corners[i], corners[j])))
            if key not in boundary:
                polygon.append(add(key, face, (basis[i] + basis[j]) / 2))
        if len(polygon) == 6:
            a, ab, b, bc, c, ca = polygon
            triangles.extend([[a, ab, ca], [b, bc, ab], [c, ca, bc], [ab, bc, ca]])
        else:
            # 접합부에 새 정점을 만들지 않도록 삼각형 중심으로 연결한다.
            center = add(tuple(corners), face, np.full(3, 1 / 3))
            triangles.extend([[u, v, center] for u, v in zip(polygon, polygon[1:] + polygon[:1])])
    return dict(operation=REPLACE, part=part_index, faceIndices=selected.tolist(), rim=rim.tolist(),
                anchorFaces=anchors, barycentric=weights, offsets=np.zeros((len(anchors), 3)).tolist(),
                triangles=triangles)

SMOOTH_SKIN = "smoothSkin"
MAX_INFLUENCES = 4


def smooth_skin(model, part, edit):
    """좌우 같은 반경에 한해 연결된 이웃의 웨이트를 확산한다. 영역 밖의 값은 유지한다."""
    node, primitive, points, faces, _ = part
    attributes = primitive["attributes"]
    center = np.asarray(edit["center"], dtype=float)
    radius = float(edit["radius"])
    rounds = edit["iterations"]
    if (center.shape != (3,) or not np.isfinite(center).all() or not 0 < radius <= 1
            or type(rounds) is not int or not 1 <= rounds <= 128):
        raise ValueError("중심과 반경, 반복 수를 확인하세요.")
    if ("skin" not in model.nodes[node] or not SKIN_FIELDS <= attributes.keys()
            or "JOINTS_1" in attributes or "WEIGHTS_1" in attributes):
        raise ValueError("정점당 최대 4개의 본을 가진 스킨이 필요합니다.")
    mirrored = points.copy()
    mirrored[:, 0] = np.abs(points[:, 0])
    distance = np.linalg.norm(mirrored - [abs(center[0]), *center[1:]], axis=1)
    active = np.flatnonzero(distance < radius)
    if not len(active):
        raise ValueError("해당 범위에 정점이 없습니다.")
    edges = faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    graph = csr_matrix((np.ones(len(edges)), tuple(edges.T)), shape=(len(points), len(points)))
    neighbors = (graph + graph.T)[active]
    local = np.union1d(active, neighbors.indices)
    rows = np.searchsorted(local, active)
    matrix = neighbors[:, local]
    matrix = matrix.multiply(1 / np.maximum(matrix.sum(axis=1), 1)).tocsr()
    joints = model.read_accessor_values(attributes[VERTEX_JOINT_FIELD]).copy()
    weights = model.read_accessor_values(attributes[VERTEX_WEIGHT_FIELD]).copy()
    bones, columns = np.unique(joints[local], return_inverse=True)
    if len(bones) * len(local) > 16000000 or weights.dtype.kind != "f":
        raise ValueError("영역을 줄이고 실수 웨이트를 사용하세요.")
    dense = np.zeros((len(local), len(bones)))
    np.add.at(dense, (np.arange(len(local))[:, None], columns.reshape(-1, 4)), weights[local])
    original = dense[rows]
    for _ in range(rounds):
        dense[rows] = (dense[rows] + matrix @ dense) * .5
    blend = np.clip((1 - distance[active, None] / radius) * 3, 0, 1)
    values = original + blend ** 2 * (3 - 2 * blend) * (dense[rows] - original)
    order = np.argsort(-values, axis=1, kind="stable")[:, :MAX_INFLUENCES]
    top = np.take_along_axis(values, order, axis=1)
    if np.any(top.sum(axis=1) <= 0):
        raise ValueError("영향을 주는 본이 없는 정점입니다.")
    joints[active] = 0
    weights[active] = 0
    joints[active, :order.shape[1]] = bones[order]
    weights[active, :order.shape[1]] = top / top.sum(axis=1, keepdims=True)
    attributes[VERTEX_JOINT_FIELD] = model.append_accessor_values(joints, GLB_QUATERNION_FORMAT, UNSIGNED_SHORT)
    attributes[VERTEX_WEIGHT_FIELD] = model.append_accessor_values(weights, GLB_QUATERNION_FORMAT, FLOAT)
    return dict(vertices=len(active), iterations=rounds)
