"""r27.40의 눈꺼풀과 구강 인덱스를 유지하며 r27.37의 양쪽 귀를 이식한다."""

import hashlib
import numpy as np
from scipy.spatial import cKDTree
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from . import appearance, display_glb, geometry, ocular_rig, surface, section_review

HEAD_HASH = "f06e51c913b2174dbd738b066343b897e94eaf7e2408ba3199ee2e76487f02a7"
EAR_HASH = "4e0368bb63228bf05545630dc6563425ec55e5711a5ea51d50126e34fed1f050"
BASE_END = 165308
PATCH_START = 156618
PATCH_END = 184224
# 공여 두상에서 양쪽 직사각형 패치 모서리를 메운 네 면이다.
CORNERS = np.array(
    [
        [86504, 86984, 86505],
        [114862, 114437, 114861],
        [86777, 87148, 86778],
        [115025, 114599, 115024],
    ]
)


def _correspondence(points, total):
    back = np.flatnonzero((points[:, 0] == 0) & (points[:, 2] < 0))
    rows = back[(back >= 87121) & (back <= 123153)]
    positive = (rows[:, None] - np.arange(136, 81, -1)).ravel()
    errors, negative = cKDTree(points).query(points[positive] * [-1, 1, 1])
    removed = np.r_[positive, negative]
    if len(np.unique(removed)) != 8690 or errors.max() > 1e-7:
        raise ValueError("귀 개구부의 좌우 대응에 실패했습니다.")
    keep = np.delete(np.arange(BASE_END), removed)
    return np.r_[keep, removed, np.arange(len(points), total)], removed


def _falloff(points, faces, root, width_mm):
    """유클리드 거리로 반대 면이 딸려오지 않게 표면을 따라 연결 폭을 잰다."""
    edges = surface.edge_table(faces)[0]
    lengths = np.linalg.norm(points[edges[:, 0]] - points[edges[:, 1]], axis=1)
    graph = csr_matrix((lengths, edges.T), shape=(PATCH_START, PATCH_START))
    distance = dijkstra(
        graph, directed=False, indices=root, min_only=True, limit=width_mm / 1000
    )
    s = np.clip((width_mm - distance * 1000) / (width_mm - 3), 0, 1)
    return (s * s * (3 - 2 * s))[:, None]


def build(source, donor, *, width_mm=20):
    """고정된 두 원본에만 허용한다. 저장과 검수 등록은 하지 않는다."""
    if (
        hashlib.sha256(source).hexdigest() != HEAD_HASH
        or hashlib.sha256(donor).hexdigest() != EAR_HASH
    ):
        raise ValueError("r27.40과 r27.37의 검증된 원본이 필요합니다.")
    if not 12 <= width_mm <= 30:
        raise ValueError("귀 연결 범위는 12~30mm입니다.")
    model = geometry.parse_binary_model(source)
    other = geometry.parse_binary_model(donor, readonly=True)
    head = surface.read_part(model, 0)
    patch = surface.read_part(other, 0)
    p, t = head[2:4]
    q, f = patch[2:4]
    mapping, removed = _correspondence(p, len(q))
    keep = mapping[:PATCH_START]
    ears = np.arange(PATCH_START, PATCH_END)
    zone = (f >= PATCH_START) & (f < PATCH_END)
    root = np.unique(f[zone.any(1) & ~zone.all(1)])
    root = root[root < PATCH_START]
    weight = _falloff(q, f[(f < PATCH_START).all(1)], root, width_mm)
    # 후두부와 안와로 번지는 작은 변위도 차단한다.
    lateral = np.clip((np.abs(p[keep, 0]) - 0.050) / 0.006, 0, 1)
    forward = np.clip((0.036 - p[keep, 2]) / 0.010, 0, 1)
    for gate in (lateral, forward):
        weight *= (gate * gate * (3 - 2 * gate))[:, None]
    retained = t[~np.isin(t, removed).any(1)]
    joined = np.vstack([retained, mapping[CORNERS], mapping[f[zone.any(1)]]])
    if not np.all(surface.edge_table(joined)[1] == 2):
        raise ValueError("귀 연결부가 닫히지 않았습니다.")

    def extend(values):
        return np.pad(values, ((0, len(q) - len(p)), (0, 0)))

    def merge(base, addition):
        result = extend(base)
        result[keep] += (addition[:PATCH_START] - base[keep]) * weight
        result[mapping[ears]] = addition[ears]
        return result

    points = merge(p, q).astype(np.float32)
    joined, _ = section_review.align_faces(
        points, joined, surface.REFLECTION, surface.PAIR_TOLERANCE, 1
    )
    surface.write_part(model, head, points, joined)
    attrs = head[1][display_glb.ATTRIBUTES]
    for field, fmt in (
        (appearance.VERTEX_COLOR_FIELD, geometry.GLB_VECTOR_FORMAT),
        (geometry.VERTEX_WEIGHT_FIELD, geometry.GLB_QUATERNION_FORMAT),
    ):
        base = model.read_accessor_values(attrs[field])
        addition = other.read_accessor_values(patch[1][display_glb.ATTRIBUTES][field])
        attrs[field] = model.append_accessor_values(merge(base, addition), fmt)
    key = geometry.VERTEX_JOINT_FIELD
    joints = extend(model.read_accessor_values(attrs[key]))
    donor_joints = other.read_accessor_values(patch[1][display_glb.ATTRIBUTES][key])
    if not np.array_equal(joints[keep], donor_joints[:PATCH_START]):
        raise ValueError("두상의 하악 본 순서가 다릅니다.")
    joints[mapping[ears]] = donor_joints[ears]
    attrs[key] = model.append_accessor_values(
        joints, geometry.GLB_QUATERNION_FORMAT, ocular_rig.UNSIGNED_SHORT
    )
    normals = model.read_accessor_values(attrs[geometry.VERTEX_NORMAL_FIELD])
    for target in head[1][display_glb.TARGETS]:
        delta = extend(
            model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        )
        if delta[removed].any() or delta[keep][weight[:, 0] > 0].any():
            raise ValueError("접합 범위가 표정 변형과 겹칩니다.")
        moved = surface.calculate_vertex_normals(points + delta, joined)
        target[geometry.VERTEX_POSITION_FIELD] = model.append_accessor_values(
            delta, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )
        target[geometry.VERTEX_NORMAL_FIELD] = model.append_accessor_values(
            moved - normals, geometry.GLB_VECTOR_FORMAT
        )
    return display_glb.compact(model.serialize_binary_model())


HEAD_REVIEW = "replay-lashes-r27.40"
EAR_REVIEW = "concha-flow-r27.37"


def from_reviews(root):
    """같은 프로젝트에서 등록한 원본만 사용한다. 원화 단독 재생성과 구분한다."""
    from . import work_review, replay_lashes

    reviews = work_review.entries(root)
    if HEAD_REVIEW not in reviews or EAR_REVIEW not in reviews:
        raise ValueError("통합할 r27.40 두상과 r27.37 귀 검수본이 모두 필요합니다.")
    source, donor = [
        work_review.read_asset(root, reviews[key], work_review.MODEL)
        for key in (HEAD_REVIEW, EAR_REVIEW)
    ]
    result = build(source, donor)
    return result, dict(
        stages=[
            dict(reviewId=HEAD_REVIEW, sha256=HEAD_HASH),
            dict(reviewId=EAR_REVIEW, sha256=EAR_HASH),
        ],
        blinkCheck=replay_lashes.verify_blink(result),
        graftSha256=hashlib.sha256(result).hexdigest(),
    )
