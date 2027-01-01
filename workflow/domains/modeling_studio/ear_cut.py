"""r27.134 양쪽 귀를 절개하고 개방된 경계만 남기는 검수 명령."""

import hashlib
import json

import numpy as np

from . import (
    display_glb,
    ear_rim,
    geometry,
    patch_rebuild,
    replay_brow,
    section_review,
    surface,
    topology,
)
from . import trial_review as trial
from . import work_review as work

SOURCE = "inner-fold-r27.134"
SOURCE_HASH = "479fef882b7eba1eb8410451acaf756ac25c4b160d6680a1359040b41a2f070e"
CUT_MM = "cutMm"
REVISION = "reviewRevision"
PROJECT = "project"
FOLDER = "ear-cut"
MODEL_FILE = "model.glb"
COMPARISON_FILE = "comparison.png"
DEFAULT_MM = 74.5
TIDY = "tidyRim"
RIM_ONLY = "rimOnly"


def root_distance(points, limit):
    """귀 뿌리의 기울어진 타원과 외측 절개면의 합집합. 음수 쪽 두피를 보존한다."""
    x, y, z = points.T * 1000
    height = y - 814
    back = -z - 18 - 0.20 * height
    radius = np.hypot(height / 35, back / 25)
    root = np.minimum(20 * (1 - radius), abs(x) - 55)
    return np.maximum(abs(x) - limit * 1000, root)


def clip(points, faces, limit, *, exterior=False):
    """두 평면 사이만 유지한다. 이웃 삼각형이 공유하는 교점은 한 번만 만든다."""
    distance = root_distance(points, limit)
    if exterior:
        distance = -distance
    keep = distance < 0
    if np.any(distance == 0) or keep.all() or not keep.any():
        raise ValueError("절개면이 정점을 지나거나 절개할 영역이 없습니다.")
    remap = np.cumsum(keep) - 1
    flags = keep[faces]
    intact = flags.all(1)
    border = faces[flags.any(1) & ~intact]
    lookup = {}
    added = []
    factors = []
    triangles = []
    start = int(keep.sum())
    retained = points[keep]

    def crossing(i, j):
        if not keep[i]:
            i, j = j, i
        edge = (int(i), int(j))
        if edge not in lookup:
            a, b = points[i], points[j]
            t = distance[i] / (distance[i] - distance[j])
            lookup[edge] = start + len(added)
            added.append(a + t * (b - a))
            factors.append([1 - t, t])
        return lookup[edge]

    for face in border:
        polygon = []
        for i, j in zip(face, np.roll(face, -1), strict=True):
            if keep[i]:
                polygon.append(remap[i])
            if keep[i] != keep[j]:
                polygon.append(crossing(i, j))
        if len(polygon) == 4:
            # 대칭면에서 정점 순서가 반대여도 같은 대각선을 고른다.
            def vertex(k):
                return retained[k] if k < start else added[k - start]

            v = [vertex(k) for k in polygon]
            if np.linalg.norm(v[0] - v[2]) > np.linalg.norm(v[1] - v[3]):
                polygon = polygon[1:] + polygon[:1]
        for i in range(1, len(polygon) - 1):
            triangles.append((polygon[0], polygon[i], polygon[i + 1]))
    if not added:
        raise ValueError("절개 교점이 없습니다.")
    vertices = np.vstack((points[keep], added)).astype(np.float32).astype(float)
    combined = np.vstack((remap[faces[intact]], triangles))
    return vertices, combined, keep, np.array(list(lookup)), np.array(factors)


def inspect(points, faces, limit, *, tolerance_mm=0.25, table=None):
    edges, counts, wrong = surface.edge_table(faces) if table is None else table
    rim = edges[counts == 1]
    ids, degree = np.unique(rim, return_counts=True)
    if (
        wrong
        or np.any(counts > 2)
        or not len(ids)
        or np.any(degree != 2)
        or np.max(abs(root_distance(points[ids], limit))) > tolerance_mm
    ):
        raise ValueError("절개선 외의 구멍이나 잘못 연결된 면이 있습니다.")
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import connected_components

    def components(pairs, total):
        graph = csr_matrix((np.ones(len(pairs)), pairs.T), shape=(total, total))
        return connected_components(graph, directed=False, return_labels=False)

    if (
        components(edges, len(points)) != 1
        or components(np.searchsorted(ids, rim), len(ids)) != 2
    ):
        raise ValueError("두상 한 덩어리와 두 개의 경계가 필요합니다.")
    right = points[ids[points[ids, 0] > 0]]
    left = points[ids[points[ids, 0] < 0]] * surface.REFLECTION
    if not len(right) or set(map(tuple, right)) != set(map(tuple, left)):
        raise ValueError("좌우 절개선이 일치하지 않습니다.")
    return {
        "boundaryLoops": 2,
        "verticesPerLoop": len(right),
        "vertices": len(points),
        "triangles": len(faces),
    }


def build(blob, mm, *, tidy=False, rim_only=False):
    if (
        hashlib.sha256(blob).hexdigest() != SOURCE_HASH
        or type(mm) not in (int, float)
        or not 74.5 <= mm <= 77
    ):
        raise ValueError("r27.134와 74.5~77mm 절개 위치를 확인하세요.")
    model = geometry.parse_binary_model(blob)
    part = surface.read_part(model, 0)
    _, _, p, f, _ = part
    a, g, keep, anchors, factors = clip(p, f, mm * 0.001)
    table = surface.edge_table(g)
    report = inspect(a, g, mm * 0.001, table=table)
    if tidy:
        original = a
        a = ear_rim.relax(a, g, table=table)
        report.update(
            tidyRim=True,
            maxMoveMm=float(np.linalg.norm(a - original, axis=1).max() * 1000),
        )
    if rim_only:
        # 경계 탐색에서는 GLB 직렬화와 전체 검사를 생략하고 저장 가능한 모델을 반환하지 않는다.
        if tidy:
            inspect(a, g, mm * 0.001, tolerance_mm=0.75, table=table)
        edges, counts, _ = table
        start, end = edges[counts == 1].T
        lengths = np.linalg.norm(a[start] - a[end], axis=1) * 1000
        report.update(
            rimOnly=True,
            registered=False,
            fullCheck=False,
            cutMm=mm,
            sourceHash=SOURCE_HASH,
            edgeMmP05P50P95=np.percentile(lengths, [5, 50, 95]).tolist(),
        )
        return None, report
    write_patch(model, part, a, g, keep, anchors, factors)
    report.update(removedVertices=int((~keep).sum()), cutMm=mm, sourceHash=SOURCE_HASH)
    return display_glb.compact_model(model), report


def write_patch(model, part, a, g, keep, anchors, factors):
    """원본 정점 선택 순서 뒤에 절개 교점을 추가하고 스킨과 표정 속성을 맞춘다."""
    primitive = part[1]
    patch_rebuild.remap_attributes(model, primitive, keep, anchors, factors)
    surface.write_part(model, part, a, g)
    normals = surface.calculate_vertex_normals(a, g)
    for target in primitive[display_glb.TARGETS]:
        old = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        offsets = np.vstack((old[keep], np.einsum("ij,ijk->ik", factors, old[anchors])))
        delta = replay_brow.morph_normal_delta(a, g, normals, offsets)
        for key, values in (
            (geometry.VERTEX_POSITION_FIELD, offsets),
            (geometry.VERTEX_NORMAL_FIELD, delta),
        ):
            target[key] = model.append_accessor_values(
                values, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
            )


def run(root, request):
    """번호 생략 시 미리보기만 반환한다. 검수 번호가 있을 때만 새 읽기 전용 자료로 등록한다."""
    if (
        request.keys() - {PROJECT, REVISION, CUT_MM, work.FIELD, TIDY, RIM_ONLY}
        or request.get(work.FIELD) != SOURCE
    ):
        raise ValueError("기준 검수본 inner-fold-r27.134를 지정하세요.")
    revision = request.get(REVISION)
    if REVISION in request and (
        not isinstance(revision, str) or not trial.REVISION.fullmatch(revision)
    ):
        raise ValueError("검수 번호를 확인하세요.")
    tidy = request.get(TIDY, False)
    rim_only = request.get(RIM_ONLY, False)
    if type(tidy) is not bool or type(rim_only) is not bool:
        raise ValueError("절개선 옵션은 참 또는 거짓으로 지정하세요.")
    if rim_only and revision is not None:
        raise ValueError("경계 탐색 결과는 등록할 수 없습니다.")
    item = work.entries(root).get(SOURCE)
    if item is None:
        raise ValueError("절개 기준본이 없습니다.")
    raw = work.read_asset(root, item, work.MODEL)
    cut, report = build(
        raw, request.get(CUT_MM, DEFAULT_MM), tidy=tidy, rim_only=rim_only
    )
    if rim_only:
        return report
    model = geometry.parse_binary_model(cut, readonly=True)
    points, faces = surface.read_part(model, 0)[2:4]
    report.update(
        inspect(
            points, faces, report[CUT_MM] * 0.001, tolerance_mm=0.75 if tidy else 0.25
        )
    )
    symmetry = section_review.symmetry(
        points, faces, surface.REFLECTION, surface.PAIR_TOLERANCE
    )
    if any(
        symmetry[k]
        for k in (
            "unmatchedVertices",
            "uncheckedFaces",
            "reversedFaces",
            "missingReflectedFaces",
            "otherFaces",
        )
    ):
        raise ValueError("절개선 대칭을 확인하세요.")
    hits = topology.self_intersections(points, faces)["count"]
    if hits:
        raise ValueError("절개 후 자기 교차가 있습니다.")
    report.update(
        selfHits=hits, candidateHash=hashlib.sha256(cut).hexdigest(), registered=False
    )
    if revision is None:
        return report
    from . import replay_review

    inputs = root / trial.INPUTS
    fingerprints = replay_review._fingerprints(inputs)
    scores, png = trial.compare(cut, inputs)
    if fingerprints != replay_review._fingerprints(inputs):
        raise ValueError("검수 중 원화 입력이 변경됐습니다.")
    folder = root / (trial.GROUP + revision) / FOLDER
    key = f"{FOLDER}-{revision}"
    label = "귀 절개선 정리" if tidy else "양쪽 귀 절개·삭제"
    entry = {
        "label": f"{label} · {revision} · 개방 경계",
        "meanIoU": float(np.mean(scores)),
        "model": trial.store_file(root, folder / MODEL_FILE, cut),
        "comparison": trial.store_file(root, folder / COMPARISON_FILE, png),
    }
    evidence = {"review": entry, "inputs": fingerprints, "iou": scores, "cut": report}
    trial.store_file(
        root,
        folder / trial.REPORT,
        json.dumps(evidence, sort_keys=True, allow_nan=False).encode(),
    )
    previous = work.entries(root).get(key, {})
    work.register(root, {key: {**previous, **entry}})
    return dict(
        **{**report, "registered": True}, reviewId=key, meanIoU=entry["meanIoU"]
    )
