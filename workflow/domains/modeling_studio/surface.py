"""바인드 월드 좌표(m)에서 연결된 패치만 수정한다. 저장은 서비스가 담당한다."""

import base64
import hashlib
import io
import json

import numpy as np
from PIL import Image
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from . import region_transfer, region_tools
from . import anatomical_slices, anatomy, contacts, patch_rebuild, section_review, sections, topology
from .appearance import FRAME_IMAGE_SHAPE, VERTEX_COLOR_FIELD, visible_triangle_samples
from .geometry import (
    GLB_SCALAR_FORMAT,
    GLB_VECTOR_FORMAT,
    VERTEX_NORMAL_FIELD,
    VERTEX_POSITION_FIELD,
    parse_binary_model,
)
from .modeling import MODEL_EDIT_OPERATIONS, calculate_vertex_normals, edit_studio_model
from .symmetry import MIRROR_SOURCE_FIELD, protects_hair_geometry

FILL, SCRAPE, MATCH, FAIR, RELAX = "fill", "scrape", "match", "fair", "relax"
CLEAN, SPLIT, FLIP, PAIR = "clean", "split", "flip", "mirrorPair"
MIRROR = MODEL_EDIT_OPERATIONS["mirror"]
CONTOUR_RELAX = "contourRelax"
LEVEL = "levelBrush"
LEVEL_MODE = "mode"
LEVEL_FIELDS = {"center", "radius", "strength", "maxMove", "locked", LEVEL_MODE, region_transfer.LOCKS}
HEIGHT_TOOLS = (FILL, SCRAPE, MATCH, CONTOUR_RELAX, LEVEL)
COLLAPSE = "collapse"
REMESH = (SPLIT, FLIP, COLLAPSE)
PATCH_TOOLS = (*HEIGHT_TOOLS, FAIR, RELAX, *REMESH)
REFLECTION = np.array([-1.0, 1.0, 1.0])
AREA_EPS = 1e-13
VERSION = 3
MAX_EDITS = 16
LINEAR_COLORS = "linearColors"
DISPLACE = "displaceVertices"
MIRROR_OFFSETS = "mirrorOffsets"
PAIR_TOLERANCE = 1e-6
MAX_DISPLACEMENT_METRES = 0.05
MAX_FACES = 500000
SHAPE_ATTRIBUTES = {VERTEX_POSITION_FIELD, VERTEX_NORMAL_FIELD}


def face_vectors(points, faces):
    a, b, c = points[faces].transpose(1, 0, 2)
    return np.cross(b - a, c - a)


def edge_table(faces):
    directed = np.concatenate([faces[:, [i, (i + 1) % 3]] for i in range(3)])
    ordered = np.sort(directed, axis=1)
    # GLB 인덱스 두 개를 상위·하위 32비트에 담아 기존 사전식 순서를 유지한다.
    if (np.issubdtype(ordered.dtype, np.integer) and ordered.size
            and ordered.min() >= 0 and int(ordered.max()) <= np.iinfo(np.uint32).max):
        keys = ordered[:, 0].astype(np.uint64) << 32
        keys |= ordered[:, 1].astype(np.uint64)
        _, first, inverse, counts = np.unique(
            keys, return_index=True, return_inverse=True, return_counts=True
        )
        edges = ordered[first]
    else:
        edges, inverse, counts = np.unique(
            ordered, axis=0, return_inverse=True, return_counts=True
        )
    # GLB의 부호 없는 인덱스는 역방향 변을 뺄 때 언더플로가 발생한다.
    start, end = directed.T
    direction = (end > start).astype(np.int8) - (end < start).astype(np.int8)
    balance = np.bincount(inverse.ravel(), weights=direction)
    return edges, counts, int(np.sum((counts == 2) & (balance != 0)))


def clean_faces(points, faces):
    valid = faces[np.linalg.norm(face_vectors(points, faces), axis=1) > AREA_EPS]
    indices = np.unique(np.sort(valid, axis=1), axis=0, return_index=True)[1]
    if not len(indices):
        raise ValueError("유효한 면이 없습니다.")
    return valid[np.sort(indices)]


def surface_data(points, faces):
    edges, counts, winding = edge_table(faces)
    border = np.unique(edges[counts != 2])
    a, b = edges.T
    delta = points[b] - points[a]
    lengths = np.linalg.norm(delta, axis=1)
    normals = calculate_vertex_normals(points, faces)
    # 이웃 법선 변화의 엣지 방향 성분을 평균한 부호 있는 법곡률 근사치.
    directional = np.einsum("ij,ij->i", normals[b] - normals[a], delta) / np.maximum(
        lengths**2, 1e-20
    )
    curvature = np.bincount(
        edges.ravel(), np.repeat(directional, 2), minlength=len(points)
    )
    curvature /= np.maximum(1, np.bincount(edges.ravel(), minlength=len(points)))
    metrics = {
        "vertices": len(points),
        "triangles": len(faces),
        "boundary": int(sum(counts == 1)),
        "nonManifold": int(sum(counts > 2)),
        "winding": winding,
        "badFaces": len(faces) - len(clean_faces(points, faces)),
        "curvatureP95": float(np.percentile(abs(curvature), 95)),
        "peakPosition": points[np.argmax(abs(curvature))].tolist(),
    }
    return metrics, curvature, normals, edges, lengths, border


def render_map(points, faces, curvature, yaw, limit, bounds):
    if not np.isfinite([yaw, limit]).all() or limit <= 0:
        raise ValueError("각도와 곡률 표시 범위를 확인하세요.")
    angle = np.radians(yaw)
    c, s = np.cos(angle), np.sin(angle)
    vertices = (points - bounds[0]) @ np.array([[c, 0, s], [0, -1, 0], [-s, 0, c]])
    vertices[:, :2] *= min(FRAME_IMAGE_SHAPE) * 0.94 / bounds[1]
    vertices[:, :2] += np.array(FRAME_IMAGE_SHAPE[::-1]) / 2
    screen = vertices[faces, :2]
    visible = ((screen.max(1) >= 0) & (screen.min(1) < FRAME_IMAGE_SHAPE[::-1])).all(1)
    faces = faces[visible]
    if not len(faces) or np.abs(screen[visible]).max() > 1e5:
        raise ValueError("부위와 확대 범위를 확인하세요.")
    depths = []
    ids, weights = visible_triangle_samples(vertices, faces, depth_view_list=depths)
    mask = ids >= 0
    values = (curvature[faces[ids[mask]]] * weights[mask]).sum(1)
    color = np.clip(values / limit, -1, 1)
    pixels = np.zeros((*mask.shape, 3), dtype=np.uint8)
    pixels[mask] = np.column_stack(
        [220 + 120 * color, 220 - 150 * abs(color), 220 - 120 * color]
    ).clip(0, 255)
    depth = np.zeros_like(pixels)
    # 확대 중심보다 앞쪽에 있는 표면도 흰색으로 포화되지 않게 단조 압축한다.
    depth[mask] = 128 + (126 * 2 / np.pi) * np.arctan(
        3 * depths[0][mask, None] / bounds[1]
    )
    buffer = io.BytesIO()
    Image.fromarray(np.hstack([pixels, depth])).save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


def robust_height(design, height, weight, fit, radius):
    """외곽 띠의 이상점이 중심부 높이를 끌어당기지 않도록 잔차로 가중치를 갱신한다."""
    for _ in range(3):
        residual = height - design @ fit
        deviation = abs(residual - np.median(residual))
        threshold = max(radius * 1e-5, 2.0 * np.median(deviation))
        adjusted = weight * np.sqrt(threshold / np.maximum(deviation, threshold))
        matrix = design * adjusted[:, None]
        if np.linalg.cond(matrix) > 100:
            raise ValueError("주변 높이의 유효 표본이 한쪽에 치우쳤습니다.")
        fit = np.linalg.lstsq(matrix, height * adjusted, rcond=None)[0]
    return fit


def patch(points, faces, edit, data, *, level_report=None):
    _, _, normals, edges, lengths, border = data
    radius = float(edit["radius"])
    center = np.asarray(edit["center"], float)
    if center.shape != (3,) or not np.isfinite(radius) or radius <= 0:
        raise ValueError("중심과 반경을 확인하세요.")
    distance, seed = cKDTree(points).query(center)
    if distance > radius:
        raise ValueError("시작점이 표면에서 너무 멉니다.")
    locked = np.zeros(len(points), bool)
    locked[border] = True
    for index in edit.get("locked", []):
        if type(index) is not int or not 0 <= index < len(points):
            raise ValueError("고정 정점 번호를 확인하세요.")
        locked[index] = True
    allowed = (~locked) & (normals @ normals[seed] > 0.35)
    keep = allowed[edges].all(1)
    graph = csr_matrix((lengths[keep], tuple(edges[keep].T)), shape=(len(points),) * 2)
    distances = dijkstra(graph, indices=int(seed), directed=False, limit=radius * 1.7)
    inside = (distances < radius) & allowed
    if not inside.any():
        raise ValueError("보호 경계 밖에서 시작하세요.")
    operation = edit["operation"]
    if operation == COLLAPSE:
        return collapse_edges(
            points, faces, edges, lengths, inside, float(edit["edgeLength"])
        )
    if operation in (SPLIT, FLIP):
        return rebuild(points, faces, edges, lengths, inside, edit)
    strength = float(edit.get("strength", 0.5))
    cap = float(edit["maxMove"])
    if not 0 < strength <= 1 or not 0 < cap <= radius:
        raise ValueError("강도 또는 이동 상한이 범위를 벗어났습니다.")
    if operation in HEIGHT_TOOLS:
        ring = (distances >= radius) & np.isfinite(distances)
        axis = normals[seed]
        tangent = np.linalg.svd(axis[None])[2][1:]
        x, y = tangent @ (points - points[seed]).T / radius
        design = np.column_stack([np.ones(len(x)), x, y, x * x, x * y, y * y])
        weight = radius / distances[ring]
        matrix = design[ring] * weight[:, None]
        sectors = np.arctan2(y[ring], x[ring])
        if (
            len(matrix) < 12
            or np.linalg.cond(matrix) > 100
            or np.diff(np.sort(np.r_[sectors, sectors.min() + 2 * np.pi])).max()
            > np.pi * 0.8
        ):
            raise ValueError("기준 띠가 부족하거나 편향되었습니다. 반경을 변경하세요.")
        height = (points - points[seed]) @ axis
        fit = np.linalg.lstsq(matrix, height[ring] * weight, rcond=None)[0]
        mode = operation
        if operation == LEVEL:
            mode = edit.get(LEVEL_MODE, MATCH)
            if mode not in (MATCH, FILL, SCRAPE) or radius > 0.1 or cap > 0.003:
                raise ValueError("평탄화 방식과 반경(100mm), 이동 상한(3mm)을 확인하세요.")
            fit = robust_height(design[ring], height[ring], weight, fit, radius)
        gap = design @ fit - height
        if mode == FILL:
            gap = gap.clip(min=0)
        elif mode == SCRAPE:
            gap = gap.clip(max=0)
        move = gap[:, None] * axis
        if operation == CONTOUR_RELAX:
            # 법선 방향으로만 이동한다. 고곡률 특징과 중심선, 열린 경계는 양쪽 모두 고정한다.
            limit = float(edit["featureLimit"])
            if not 0 < limit <= 500 or cap > .003 or radius > .1:
                raise ValueError("곡률 한계와 반경(100mm), 이동 상한(3mm)을 확인하세요.")
            inside &= (points[:, 0] > PAIR_TOLERANCE) & (abs(data[1]) < limit)
            protected = locked | (abs(data[1]) >= limit)
            if protected.any():
                tree = cKDTree(points[protected])
                clearance = np.minimum(tree.query(points)[0], tree.query(points * REFLECTION)[0])
                inside &= clearance > PAIR_TOLERANCE
                # 보호점 주위의 이동량을 점진적으로 줄여 이웃에 새로운 턱이 생기는 것을 막는다.
                fade = np.clip(clearance / (.45 * radius), 0, 1)
                move *= (fade ** 2 * (3 - 2 * fade))[:, None]
            if not inside.any():
                raise ValueError("대칭 보호 영역 밖의 +X 표면을 선택하세요.")
            move = normals * (move * normals).sum(axis=1)[:, None]
            move *= np.minimum(1, cap / np.maximum(np.linalg.norm(move, axis=1), 1e-15))[:, None]
    else:
        adjacency = csr_matrix((np.ones(len(edges)), tuple(edges.T)), shape=graph.shape)
        adjacency = adjacency + adjacency.T
        move = adjacency @ points / np.maximum(1, adjacency.sum(1).A) - points
        if operation == RELAX:
            move -= normals * (move * normals).sum(1)[:, None]
    scale = strength * (1 - (distances[inside] / radius) ** 2) ** 2
    scale = np.minimum(
        scale, cap / np.maximum(np.linalg.norm(move[inside], axis=1), 1e-15)
    )
    result = points.copy()
    result[inside] += move[inside] * scale[:, None]
    if operation == CONTOUR_RELAX:
        result = mirror_offsets(points, result)
    if np.any((face_vectors(points, faces) * face_vectors(result, faces)).sum(1) <= 0):
        raise ValueError("면이 뒤집힙니다. 강도를 줄이세요.")
    if operation == LEVEL and level_report is not None:
        target = design[inside] @ fit
        old_gap = height[inside] - target
        new_gap = (result[inside] - points[seed]) @ axis - target
        level_report.update(
            seed=int(seed), ringSamples=int(ring.sum()),
            centerBeforeMm=float((height[seed] - design[seed] @ fit) * 1000),
            centerAfterMm=float(((result[seed]-points[seed]) @ axis - design[seed] @ fit)*1000),
            beforeMaeMm=float(np.abs(old_gap).mean()*1000),
            afterMaeMm=float(np.abs(new_gap).mean()*1000),
        )
    return result, faces


def collapse_edges(points, faces, edges, lengths, inside, threshold):
    """공유 이웃이 두 개인 짧은 엣지만 축소하고, 한 번 쓴 이웃은 다음 패스까지 고정한다."""
    if not np.isfinite(threshold) or threshold <= 0:
        raise ValueError("목표 길이를 확인하세요.")
    neighbors = {}
    for a, b in edges[inside[edges].any(1)]:
        neighbors.setdefault(a, set()).add(b)
        neighbors.setdefault(b, set()).add(a)
    mapping = np.arange(len(points))
    result = points.copy()
    blocked = set()
    for idx in np.argsort(lengths):
        if lengths[idx] >= threshold:
            break
        a, b = edges[idx]
        if not (inside[a] and inside[b]) or a in blocked or b in blocked:
            continue
        if len(neighbors[a] & neighbors[b]) != 2:
            continue
        result[a] = (points[a] + points[b]) / 2
        mapping[b] = a
        blocked.update(neighbors[a] | neighbors[b])
    remapped = mapping[faces]
    keep = (np.diff(np.sort(remapped, axis=1), axis=1) != 0).all(1)
    if keep.all():
        raise ValueError("축소 가능한 내부 엣지가 없습니다.")
    old = face_vectors(points, faces[keep])
    new = face_vectors(result, remapped[keep])
    if np.any((old * new).sum(1) <= 0):
        raise ValueError("축소 시 면이 뒤집힙니다. 목표 길이를 줄이세요.")
    retained = mapping == np.arange(len(points))
    return result[retained], (retained.cumsum() - 1)[remapped[keep]]


def rebuild(points, faces, edges, lengths, inside, edit):
    """한 패스에서 면을 중복 사용하지 않아 분할 시 T 접합이 생기지 않는다."""
    split = edit["operation"] == SPLIT
    target = float(edit["edgeLength"]) if split else 0
    if split and not target > 0:
        raise ValueError("목표 길이는 양수입니다.")
    incident = {}
    for i in np.flatnonzero(inside[faces].all(1)):
        a, b, c = map(int, faces[i])
        for u, v, w in ((a, b, c), (b, c, a), (c, a, b)):
            incident.setdefault((min(u, v), max(u, v)), []).append((i, u, v, w))
    occupied = set(map(tuple, edges)) if not split else set()
    used, additions, output = set(), [], []
    for index in np.argsort(-lengths):
        if lengths[index] <= target:
            break
        pair = incident.get(tuple(edges[index]), ())
        if len(pair) != 2:
            continue
        (i, a, b, c), (j, d, e, f) = pair
        if i in used or j in used or (a, b) != (e, d) or c == f:
            continue
        if split:
            m = len(points) + len(additions)
            additions.append((points[a] + points[b]) / 2)
            output.extend([[a, m, c], [m, b, c], [b, m, f], [m, a, f]])
        else:
            key = (min(c, f), max(c, f))
            if (
                key in occupied
                or np.linalg.norm(points[c] - points[f]) >= lengths[index] * 0.98
            ):
                continue
            proposed = np.array([[c, a, f], [f, b, c]])
            old = face_vectors(points, faces[[i, j]])
            new = face_vectors(points, proposed)
            if np.any(
                (old * new).sum(1)
                <= 0.98 * np.linalg.norm(old, axis=1) * np.linalg.norm(new, axis=1)
            ):
                continue
            occupied.add(key)
            output.extend(proposed)
        used.update([i, j])
    if not used:
        raise ValueError("재구성할 내부 엣지가 없습니다.")
    return (
        np.vstack([points, additions]) if additions else points,
        np.vstack([np.delete(faces, list(used), axis=0), output]),
    )


def read_part(model, part):
    if type(part) is not int or part < 0:
        raise ValueError("부위 번호는 0 이상 정수입니다.")
    node, primitive, local, faces = list(model.collect_mesh_parts())[part]
    transform = model.calculate_world_transforms()[node]
    points = local @ transform[:3, :3].T + transform[:3, 3]
    if len(faces) > MAX_FACES or not np.isfinite(points).all():
        raise ValueError("메시 크기와 좌표를 확인하세요.")
    return node, primitive, points, faces.astype(int), transform


def require_editable(model, part, static=False):
    node, primitive, _, _, transform = part
    mesh = model.nodes[node]["mesh"]
    if (
        protects_hair_geometry(model, node, primitive)
        or primitive.get("targets")
        or sum(n.get("mesh") == mesh for n in model.nodes) != 1
        or np.linalg.det(transform[:3, :3]) <= 0
        or (
            static
            and (
                set(primitive["attributes"]) - SHAPE_ATTRIBUTES
                or "skin" in model.nodes[node]
            )
        )
    ):
        raise ValueError(
            "머리카락, 공유 메시, 반전 변환 또는 이전할 수 없는 속성입니다."
        )


def write_part(model, part, points, faces):
    _, primitive, _, old_faces, transform = part
    local = ((points - transform[:3, 3]) @ np.linalg.inv(transform[:3, :3]).T).astype(
        np.float32
    )
    attributes = primitive["attributes"]
    attributes[VERTEX_POSITION_FIELD] = model.append_accessor_values(
        local, GLB_VECTOR_FORMAT, include_value_bounds=True
    )
    attributes[VERTEX_NORMAL_FIELD] = model.append_accessor_values(
        calculate_vertex_normals(local, faces), GLB_VECTOR_FORMAT
    )
    if not np.array_equal(old_faces, faces):
        primitive["indices"] = model.append_accessor_values(
            faces, GLB_SCALAR_FORMAT, 5125
        )


def inspect(model, request):
    _, _, points, faces, _ = read_part(model, request["part"])
    data = surface_data(points, faces)
    metrics, curvature = data[:2]
    if {region_tools.MASK, region_tools.CURVE, region_tools.PAIRS}.intersection(request):
        metrics.update(region_tools.inspect(points, data, request))
    if region_transfer.SNAPSHOT in request:
        metrics[region_transfer.SNAPSHOT] = region_transfer.snapshot(
            points, faces, request[region_transfer.SNAPSHOT]
        )
    if anatomical_slices.FIELD in request:
        metrics[anatomical_slices.FIELD] = anatomical_slices.inspect(
            model, points, faces, request[anatomical_slices.FIELD], curvature
        )
    if request.get(section_review.SYMMETRY) is True:
        if "pair" in request:
            raise ValueError("대칭 연결 검사는 중심선을 공유하는 단일 메시에서 실행하세요.")
        metrics[section_review.SYMMETRY] = section_review.symmetry(points, faces, REFLECTION, PAIR_TOLERANCE)
    if section_review.PATCH in request:
        boundary = section_review.patch_boundary(
            points, faces, request[section_review.PATCH], part_index=request["part"]
        )
        boundary["diskCandidate"] &= not any(
            metrics[field] for field in ("badFaces", "winding", "nonManifold")
        )
        if not boundary["diskCandidate"]:
            boundary.pop(patch_rebuild.DRAFT, None)
        metrics[section_review.PATCH] = boundary
    if sections.PROFILE in request:
        metrics[sections.PROFILE] = sections.measure(points, faces, request[sections.PROFILE])
    metrics["selfIntersections"] = topology.self_intersections(points, faces)
    primitive = read_part(model, request["part"])[1]
    saved = primitive.get("extras", {}).get(topology.QUAD_DATA)
    selected = (
        set(range(len(model.nodes)))
        if request.get("allParts") is True
        else {request["part"]}
    )
    metrics["partContacts"] = contacts.inspect(contacts.geometry(model), selected)
    if saved:
        metrics["rings"] = saved.get(anatomy.RINGS, [])
        metrics["quadCount"] = len(saved["quads"])
    other = read_part(model, request["pair"])[2] if "pair" in request else points
    metrics["mirrorMax"] = max(
        float(cKDTree(a).query(b * REFLECTION)[0].max())
        for a, b in ((points, other), (other, points))
    )
    if "yaw" in request:
        bounds = (
            (points.max(0) + points.min(0)) / 2,
            np.linalg.norm(np.ptp(points, axis=0)),
        )
        if "center" in request:
            center = np.asarray(request["center"], float)
            radius = float(request["radius"])
            if (
                center.shape != (3,)
                or not np.isfinite(center).all()
                or not 1e-5 <= radius <= 100
            ):
                raise ValueError("확대 중심과 반경을 확인하세요.")
            bounds = (center, 2 * radius)
        metrics["png"] = render_map(
            points,
            faces,
            curvature,
            float(request["yaw"]),
            float(request.get("limit", 80)),
            bounds,
        )
    return metrics


def displace_vertices(points, edit):
    """정점 번호 순으로 압축한 월드 변위(m)를 적용한다. 해시 검증은 preview에서 수행한다."""
    indices = np.asarray(edit["indices"])
    offsets = np.asarray(edit["offsets"])
    if (
        indices.ndim != 1
        or indices.dtype.kind not in ("i", "u")
        or not 0 < len(indices) <= len(points)
        or indices[0] < 0
        or indices[-1] >= len(points)
        or np.any(indices[1:] <= indices[:-1])
        or offsets.shape != (len(indices), 3)
        or offsets.dtype.kind not in ("f", "i", "u")
        or not np.isfinite(offsets).all()
        or np.any(np.linalg.norm(offsets, axis=1) > MAX_DISPLACEMENT_METRES)
    ):
        raise ValueError("오름차순 고유 정점 번호와 50mm 이내의 변위를 지정하세요.")
    result = points.copy()
    result[indices] += offsets
    return result


def mirror_offsets(points, edited):
    """+X 쪽 변경을 같은 메시의 대응점에 복사한다. 모호한 중복점과 중심선 이탈은 거절한다."""
    changed = np.flatnonzero(np.any(edited != points, axis=1))
    if not len(changed):
        return edited
    center = np.abs(points[changed, 0]) <= PAIR_TOLERANCE
    if np.any(points[changed, 0] < -PAIR_TOLERANCE) or np.any(
        edited[changed[center], 0] != points[changed[center], 0]
    ) or np.any(edited[changed[~center], 0] <= PAIR_TOLERANCE):
        raise ValueError("양의 X 쪽에서만 조형하고 중심선을 유지하세요.")
    indices = changed[~center]
    if not len(indices):
        return edited
    tree = cKDTree(points)
    distances, targets = tree.query(points[indices] * REFLECTION, k=2)
    source_distances, _ = tree.query(points[indices], k=2)
    if (
        np.any(distances[:, 0] > PAIR_TOLERANCE)
        or np.any(distances[:, 1] <= PAIR_TOLERANCE)
        or np.any(source_distances[:, 1] <= PAIR_TOLERANCE)
        or len(np.unique(targets[:, 0])) != len(indices)
    ):
        raise ValueError("정확히 대응하는 반대쪽 정점을 찾을 수 없습니다.")
    result = edited.copy()
    result[targets[:, 0]] += (edited[indices] - points[indices]) * REFLECTION
    return result


def update_displaced_colors(model, primitive, indices, values):
    """명시한 정점의 선형 RGB만 갱신한다. 반대편 색은 별도로 지정해야 한다."""
    attributes = primitive["attributes"]
    if VERTEX_COLOR_FIELD not in attributes:
        raise ValueError("기존 정점색이 필요합니다.")
    colors = model.read_accessor_values(attributes[VERTEX_COLOR_FIELD]).copy()
    patch = np.asarray(values)
    if (
        colors.ndim != 2
        or colors.shape[1] != 3
        or colors.dtype.kind != "f"
        or patch.shape != (len(indices), 3)
        or patch.dtype.kind not in ("f", "i", "u")
        or not np.isfinite(patch).all()
        or np.any((patch < 0) | (patch > 1))
    ):
        raise ValueError("실수형 RGB 정점색과 각 정점에 대응하는 0~1 선형 RGB가 필요합니다.")
    colors[indices] = patch
    attributes[VERTEX_COLOR_FIELD] = model.append_accessor_values(colors, GLB_VECTOR_FORMAT)


def apply_step(model, edit):
    operation = edit["operation"]
    if LINEAR_COLORS in edit and (operation != DISPLACE or edit.get(MIRROR_OFFSETS)):
        raise ValueError("정점색은 양쪽 정점 번호를 직접 지정한 변위 편집에서만 지원합니다.")
    if MIRROR_OFFSETS in edit and (
        type(edit[MIRROR_OFFSETS]) is not bool or operation not in (DISPLACE, sections.SCULPT, region_transfer.TRANSFER, *region_tools.OPERATIONS)
    ):
        raise ValueError("변위 또는 단면 조형에서만 대칭 복사를 지정하세요.")
    index = edit["part"]
    part = read_part(model, index)
    subdividing = operation == topology.QUAD and edit.get("mode") == topology.FULL_MODE
    require_editable(
        model, part, subdividing or operation in (PAIR, anatomy.OPERATION, *REMESH)
    )
    _, _, points, faces, transform = part
    if "locked" in edit and operation not in PATCH_TOOLS:
        raise ValueError("전체 부위 연산에는 고정점을 지정할 수 없습니다.")
    if operation == PAIR:
        if region_transfer.LOCKS in edit:
            raise ValueError("부품 복사에는 영역 잠금을 사용할 수 없습니다.")
        index = edit["pair"]
        target = read_part(model, index)
        require_editable(model, target, True)
        if (
            edit["part"] == index
            or points[:, 0].mean() * target[2][:, 0].mean() >= 0
            or np.linalg.norm((points * REFLECTION).mean(0) - target[2].mean(0))
            > 0.2 * np.linalg.norm(np.ptp(points, axis=0))
        ):
            raise ValueError("대응하는 반대쪽 부위를 지정하세요.")
        part = target
    data = surface_data(part[2], part[3])
    quad_report = None
    if operation in (MIRROR, PAIR, CLEAN, *REMESH):
        part[1].get("extras", {}).pop(topology.QUAD_DATA, None)
    if operation in region_tools.OPERATIONS:
        edited = region_tools.deform(points, data, edit)
        if edit.get(MIRROR_OFFSETS):
            edited = mirror_offsets(points, edited)
        write_part(model, part, edited, faces)
    elif operation == region_transfer.TRANSFER:
        edited, quad_report = region_transfer.transfer(points, faces, edit)
        if edit.get(MIRROR_OFFSETS):
            edited = mirror_offsets(points, edited)
        write_part(model, part, edited, faces)
    elif operation == patch_rebuild.SMOOTH_SKIN:
        quad_report = patch_rebuild.smooth_skin(model, part, edit)
    elif operation == patch_rebuild.REPLACE:
        if any(data[0][field] for field in ("nonManifold", "badFaces", "winding")):
            raise ValueError("먼저 원본의 면 결함을 정리하세요.")
        vertices, indices, quad_report = patch_rebuild.rebuild(model, part, edit, MAX_FACES)
        write_part(model, part, vertices, indices)
    elif operation == section_review.ALIGN:
        if part[1].get("extras", {}).get(topology.QUAD_DATA):
            raise ValueError("저장된 사각형 연결을 먼저 확인하세요.")
        aligned, quad_report = section_review.align_faces(
            points, faces, REFLECTION, PAIR_TOLERANCE, edit.get(MIRROR_SOURCE_FIELD, 1)
        )
        if aligned is not faces:
            if surface_data(points, aligned)[0]["winding"]:
                raise ValueError("기준 쪽의 면 방향을 먼저 정리하세요.")
            write_part(model, part, points, aligned)
    elif operation == MIRROR:
        if not np.allclose(transform[0], [1, 0, 0, 0], atol=1e-7) or not np.allclose(
            transform[1:3, 0], 0
        ):
            raise ValueError("중심면이 월드 X=0과 일치해야 합니다.")
        edit_studio_model(model, edit)
    elif operation == PAIR:
        write_part(model, part, points * REFLECTION, faces[:, ::-1])
    elif operation in (topology.QUAD, anatomy.OPERATION):
        rings = (
            part[1].get("extras", {}).get(topology.QUAD_DATA, {}).get(anatomy.RINGS, [])
        )
        if operation == anatomy.OPERATION:
            if rings or edit.get("mode", topology.PAIR_MODE) != topology.PAIR_MODE:
                raise ValueError(
                    "새 해부학 루프는 삽입 전 리비전에서 pair 모드로 생성하세요."
                )
            name = model.nodes[part[0]].get("name", "")
            points, faces, rings = anatomy.generate(
                points, faces, name, anatomy.joint_anchors(model, name, points, edit)
            )
        elif subdividing and rings:
            raise ValueError("기존 해부학 루프를 보존하려면 pair 모드를 사용하세요.")
        if subdividing and len(faces) * 6 > MAX_FACES:
            raise ValueError("세분화 후 부위의 면 수 제한을 초과합니다.")
        if data[0]["badFaces"] or data[0]["winding"] or data[0]["nonManifold"]:
            raise ValueError("사각형 변환 전에 면 결함을 정리하세요.")
        vertices, indices, metadata, quad_report = topology.quad_mesh(
            points, faces, edit, [ring["vertices"] for ring in rings]
        )
        if rings:
            metadata[anatomy.RINGS] = rings
            quad_report["rings"] = [
                {
                    "region": ring["region"],
                    "edges": len(ring["vertices"]),
                    "center": ring["center"],
                }
                for ring in rings
            ]
        if subdividing or operation == anatomy.OPERATION:
            write_part(model, part, vertices, indices)
        part[1].setdefault("extras", {})[topology.QUAD_DATA] = metadata
    elif operation in (DISPLACE, sections.SCULPT):
        sculpt = displace_vertices if operation == DISPLACE else sections.sculpt
        edited = sculpt(points, edit)
        if LINEAR_COLORS in edit:
            update_displaced_colors(model, part[1], edit["indices"], edit[LINEAR_COLORS])
        if edit.get(MIRROR_OFFSETS):
            edited = mirror_offsets(points, edited)
        write_part(model, part, edited, faces)
    elif operation == anatomy.SEPARATE:
        write_part(model, part, anatomy.separate_midline(points, edit), faces)
    elif operation == CLEAN:
        write_part(model, part, points, clean_faces(points, faces))
    elif operation in PATCH_TOOLS:
        if operation == CONTOUR_RELAX:
            rings = part[1].get("extras", {}).get(topology.QUAD_DATA, {}).get(anatomy.RINGS, [])
            locked = list(edit.get("locked", []))
            for ring in rings:
                locked.extend(ring["vertices"])
            edit = dict(edit, locked=locked)
        write_part(model, part, *patch(points, faces, edit, data))
    else:
        raise ValueError("등록되지 않은 표면 연산입니다.")
    _, _, result, triangles, _ = read_part(model, index)
    if operation in (region_transfer.TRANSFER, *region_tools.OPERATIONS) or region_transfer.LOCKS in edit:
        if result.shape != points.shape or not np.array_equal(triangles, faces):
            raise ValueError("보호 영역을 사용할 때는 정점과 면 연결을 유지하세요.")
        region_transfer.verify(points, result, faces, edit.get(region_transfer.LOCKS, []))
    after, curvature, *_ = surface_data(result, triangles)
    before = data[0]
    # 전체 세분화는 열린 경계 하나를 두 변으로 나누며 새 구멍은 만들지 않는다.
    boundary_limit = before["boundary"] * (2 if subdividing else 1)
    if (
        after["boundary"] > boundary_limit
        or after["badFaces"]
        or any(after[k] > before[k] for k in ("nonManifold", "winding"))
    ):
        raise ValueError("면 결함 또는 열린 경계가 늘었습니다.")
    report = {"part": index, "operation": operation, "before": before, "after": after}
    if quad_report is not None:
        report["topology"] = quad_report
    if operation in PATCH_TOOLS and operation not in REMESH:
        changed = np.linalg.norm(result - part[2], axis=1) > 1e-8
        if changed.any():
            before["changedP95"] = float(np.percentile(abs(data[1][changed]), 95))
            after["changedP95"] = float(np.percentile(abs(curvature[changed]), 95))
    if result.shape == part[2].shape:
        distances = np.linalg.norm(result - part[2], axis=1)
        report.update(moved=int(sum(distances > 1e-8)), maxMove=float(distances.max()))
    return report


def preview(source, request):
    edits = request["edits"]
    if not isinstance(edits, list) or not 1 <= len(edits) <= MAX_EDITS:
        raise ValueError(f"한 번에 1~{MAX_EDITS}개 연산을 지정하세요.")
    if hashlib.sha256(source).hexdigest() != request["sourceHash"]:
        raise ValueError("기준 모델 해시가 다릅니다.")
    if len(edits) != 1 and any(
        e["operation"] in (region_transfer.TRANSFER, *region_tools.OPERATIONS) or region_transfer.LOCKS in e
        for e in edits
    ):
        raise ValueError("영역 이식은 단독으로 검수하세요.")
    model = parse_binary_model(source)
    steps = []
    renumbered = set()
    for edit in edits:
        if edit["part"] in renumbered and ("locked" in edit or edit["operation"] in (DISPLACE, patch_rebuild.REPLACE)):
            raise ValueError("정점 번호 변경 후 다시 검사하세요.")
        step = apply_step(model, edit)
        if edit["operation"] in (COLLAPSE, MIRROR, PAIR, patch_rebuild.REPLACE):
            renumbered.add(step["part"])
        steps.append(step)
    checks = {}
    original = parse_binary_model(source)
    for index in sorted({step["part"] for step in steps}):
        _, _, points, faces, _ = read_part(model, index)
        check = topology.self_intersections(points, faces)
        if check["count"]:
            # 기본 인체의 여러 도형은 서로 겹친다. 위치와 면이 완전히 같은 요청은 결함을 기록만 한다.
            _, _, old_points, old_faces, _ = read_part(original, index)
            check["unchanged"] = np.array_equal(points, old_points) and np.array_equal(
                faces, old_faces
            )
        checks[str(index)] = check
    collisions = contacts.compare(original, model, {step["part"] for step in steps})
    output = model.serialize_binary_model()
    record = {
        "version": VERSION,
        "sourceHash": request["sourceHash"],
        "modelHash": hashlib.sha256(output).hexdigest(),
        "edits": edits,
    }
    fingerprint = hashlib.sha256(
        json.dumps(record, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()
    return output, {
        "version": VERSION,
        "candidateHash": fingerprint,
        "modelHash": record["modelHash"],
        "steps": steps,
        "selfIntersections": checks,
        "partContacts": collisions,
        "safeToApply": not collisions["newPenetrations"]
        and not any(
            check["count"] and not check.get("unchanged") for check in checks.values()
        ),
    }
