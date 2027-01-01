"""검증된 r27.56의 귓바퀴 안쪽만 5시점 정합 계수로 조형한다."""

import hashlib
import numpy as np
from scipy.spatial import cKDTree
from . import display_glb, geometry, replay_lashes as lash, surface, work_review
from .replay_aperture import smooth

SOURCE = "replay-auricle-r27.56"
DIGEST = "b861e6da47e006016d31193b316638db63dbae558ae1490ff162a516a5e5a341"
# r27.41 이식 후 연속 배치된 음의 X 귀의 정점 구간이다.
EAR_START = 179783
EAR_END = 193586
RING_SIZE = 134
CENTERS_MM = tuple((h, d) for h in (801, 811, 821, 831) for d in (-6, -14, -21))
OFFSETS_MM = [
    [0.595, 1.6988778417464965],
    [1.8771682841329072, -1.372298081659458],
    [0.595, -0.16395643721019354],
    [0.7956188856450082, 0.9043930938109884],
    [-0.7084414228163005, -0.18701039898989746],
    [0.6281835784015365, -0.48999999999999994],
    [-0.7793244662263947, 0.24483568812057946],
    [0.3012270309693678, -1.0241785683018845],
    [-0.7161848264692037, 0.48999999999999994],
    [1.7849999999999997, -0.11417387359565569],
    [0.12905191355258913, -1.2071233838177478],
    [0.06887970273475594, -0.14166269310843638],
]


def pairs(points):
    """안쪽 링의 상대편 대응이 일대일일 때만 변경한다."""
    left = np.arange(EAR_START, EAR_END)
    rows = (left - EAR_START) // RING_SIZE
    active = rows > 60
    left = left[active]
    distance, right = cKDTree(points).query(points[left] * [-1, 1, 1])
    if (
        distance.max() > 1e-7
        or len(np.unique(right)) != len(left)
        or np.any(points[right, 0] <= 0)
    ):
        raise ValueError("귀 내부 대응 정점을 확인하세요.")
    return left, right, rows[active]


def shape(points, strength):
    """귀 뒤와 바깥 테두리를 고정하고 이주·이개강과 대이륜의 깊이만 바꾼다."""
    if not 0 <= strength <= 1:
        raise ValueError("귀 내부 보정 강도는 0~1 범위여야 합니다.")
    left, right, rows = pairs(points)
    _, y, z = points[right].T * 1000
    weight = smooth((rows - 53) / 16) * smooth((rows - 60) / 30)
    fields = np.array(
        [
            weight * np.exp(-(((y - h) / 9) ** 2) - ((z - d) / 6) ** 2)
            for h, d in CENTERS_MM
        ]
    ).T
    result = points.copy()
    result[right[:, None], [0, 2]] += 0.001 * strength * (fields @ OFFSETS_MM)
    result[left] = result[right] * [-1, 1, 1]
    return result


def build(blob, strength):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("r27.56 원본이 필요합니다.")
    model = geometry.parse_binary_model(blob)
    _, pr, p, f, _ = surface.read_part(model, 0)
    a = shape(p, strength)

    def vec(v):
        return model.append_accessor_values(
            v, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    n = surface.calculate_vertex_normals(a, f)
    pr[display_glb.ATTRIBUTES].update(POSITION=vec(a), NORMAL=vec(n))
    for target in pr[display_glb.TARGETS]:
        end = a + model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        target[geometry.VERTEX_NORMAL_FIELD] = vec(
            surface.calculate_vertex_normals(end, f) - n
        )
    return display_glb.compact(model.serialize_binary_model())


def from_reviews(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("같은 프로젝트의 r27.56 검수본이 필요합니다.")
    source = work_review.read_asset(root, item, work_review.MODEL)
    blob = build(source, 1.0)
    return blob, dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        blinkCheck=lash.verify_blink(blob),
    )
