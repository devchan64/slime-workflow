"""r27.52의 미간과 정점색을 보존하고 코끝 아래와 콧방울을 함께 조정한다."""

import hashlib

import numpy as np

from . import display_glb, geometry, replay_lashes as lash, surface, work_review
from .replay_aperture import smooth

SOURCE = "replay-nasionProfile-r27.52"
DIGEST = "5471178be0dc6620604b5e0de796902bf1f3446d26d18588d7f942e9a2aa3429"


def shape(points, strength=1.0):
    """코 주변 외피에만 대칭 변위를 적용한다. 강도 1은 5시점 비교 후보에 해당한다."""
    if not 0 <= strength <= 1:
        raise ValueError("코 보정 강도는 0~1 범위여야 합니다.")
    result = points.copy()
    x, y, z = points.T * 1000
    use = (
        (abs(x) < 24)
        & (y > 779)
        & (y < 809)
        & (z > 79)
        & (np.arange(len(x)) < lash.SOCKET_START)
    )
    side = np.sign(x[use])
    x, y, z = abs(x[use]), y[use], z[use]
    weight = (
        smooth((24 - x) / 6)
        * smooth((y - 779) / 6)
        * smooth((809 - y) / 6)
        * smooth((z - 79) / 6)
        * 0.001
        * strength
    )

    def bump(cx, cy, width, height):
        return np.exp(-(((x - cx) / width) ** 2) - ((y - cy) / height) ** 2)

    nostril = bump(8.6, 789.6, 6.75, 4.4) * smooth(x / 7)
    wing = bump(12, 792, 3.6, 4.3)
    result[use, 2] += weight * (
        -5.60 * nostril
        + 1.237 * bump(0, 789, 4.5, 4)
        - 0.321 * wing
        - 1.2 * bump(8, 797, 3, 5) * smooth(x / 6)
    )
    result[use, 1] += weight * 0.1 * nostril
    result[use, 0] += (
        weight
        * side
        * smooth(x / 5)
        * ((-0.4 + 0.28 * (95 - z)) * bump(9, 790, 6, 5) + bump(5, 793, 5, 4))
    )
    return result


def build(blob, strength):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("r27.52 원본이 필요합니다.")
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
        raise ValueError("같은 프로젝트의 r27.52 검수본이 필요합니다.")
    source = work_review.read_asset(root, item, work_review.MODEL)
    blob = build(source, 1.0)
    return blob, dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        blinkCheck=lash.verify_blink(blob),
    )
