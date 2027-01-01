"""r27.55에서 양쪽 귓바퀴의 높이별 폭과 귓불 돌출을 함께 조정한다."""

import hashlib
import numpy as np
from . import display_glb, geometry, replay_lashes as lash, surface, work_review
from .replay_aperture import smooth

SOURCE = "replay-jaw-r27.55"
DIGEST = "d16ed5a5e3c0a3a3ff7aebf869bd0f78034a6c54f352d05a43194af9d0476226"


def shape(points, strength):
    """귀 뿌리와 얼굴 중심을 고정한 채 피부 양면을 같은 변위장으로 움직인다."""
    if not 0 <= strength <= 1:
        raise ValueError("귀 보정 강도는 0~1 범위여야 합니다.")
    result = points.copy()
    x, y, z = points.T * 1000
    side = np.sign(x)
    x = abs(x)
    weight = (
        strength
        * smooth((x - 69) / 17)
        * smooth((860 - y) / 13)
        * smooth((y - 775) / 13)
        * smooth((z + 51) / 12)
        * smooth((25 - z) / 12)
    )

    def band(height, radius):
        return np.exp(-(((y - height) / radius) ** 2))

    result[:, 0] += (
        0.001
        * side
        * weight
        * (2.6 * band(818, 19) - 3 * band(787, 11) - 1.2 * band(842, 11))
    )
    result[:, 1] -= 0.001 * weight * (0.55 * band(844, 13) + 0.4 * band(781, 10))
    return result


def build(blob, strength):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("r27.55 원본이 필요합니다.")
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
        raise ValueError("같은 프로젝트의 r27.55 검수본이 필요합니다.")
    source = work_review.read_asset(root, item, work_review.MODEL)
    blob = build(source, 1.0)
    return blob, dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        blinkCheck=lash.verify_blink(blob),
    )
