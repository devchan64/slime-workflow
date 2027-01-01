"""r27.104의 귓불 아래 접합부를 연결된 면을 따라 완화한다."""

import hashlib
import numpy as np
from scipy.sparse import coo_matrix
from scipy.spatial import cKDTree
from . import geometry, lip_profile, replay_brow, surface, work_review
from .replay_aperture import smooth

STAGE = "lobuleJoin"
SOURCE = "replay-neckProfile-r27.104"
DIGEST = "f3c1b32e8c9cfdf7eda4d6e6087933203b968415ef5a70bbf5fe9f5ebdff6d14"
STRENGTH = "lobuleJoinStrength"
MIRROR = np.array([-1, 1, 1])


def neighbor_average(faces, count, ids):
    """접힌 귀의 반대 면을 섞지 않도록 삼각형의 직접 이웃만 사용한다."""
    a, b = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]).T
    edges = coo_matrix((np.ones(len(a)), (a, b)), shape=(count, count)).tocsr()
    selected = (edges + edges.T)[ids]
    degree = np.asarray(selected.sum(1))
    if np.any(degree == 0):
        raise ValueError("귓불 접합부의 고립 정점을 확인하세요.")
    return selected.multiply(1 / degree).tocsr()


def shape(points, faces, strength):
    if type(strength) not in (float, int) or not 0 <= strength <= 1:
        raise ValueError("귓불 접합 강도는 0~1 범위입니다.")
    if not strength:
        return points.copy()
    x, y, z = points.T * 1000
    fade = (
        smooth((x - 52) / 9)
        * smooth((76 - x) / 9)
        * smooth((y - 769) / 10)
        * smooth((797 - y) / 10)
        * smooth((z + 28) / 10)
        * smooth((9 - z) / 10)
    )
    ids = np.flatnonzero(fade > 0)
    gap, opposite = cKDTree(points).query(points[ids] * MIRROR)
    if not len(ids) or gap.max() > 1e-8 or len(np.unique(opposite)) != len(ids):
        raise ValueError("귓불의 대칭 대응을 확인하세요.")
    average = neighbor_average(faces, len(points), ids)
    result = points.copy()
    for _ in range(8):
        result[ids] += (average @ result - result[ids]) * (0.45 * fade[ids, None])
    result[opposite] = result[ids] * MIRROR
    extent = (
        smooth((abs(x) - 53) / 13)
        * smooth((y - 768) / 10)
        * smooth((805 - y) / 11)
        * smooth((z + 32) / 12)
        * smooth((12 - z) / 12)
    )
    weight = (
        np.exp(
            -(((abs(x) - 70) / 11) ** 2) - ((y - 783) / 10) ** 2 - ((z + 9) / 11) ** 2
        )
        * extent
    )
    result[:, 0] += 0.0005 * np.sign(x) * weight
    result[:, 2] += 0.001 * weight
    return points + strength * (result - points)


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.104 검수본이 필요합니다.")
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength
    )


def apply_generated(blob, strength):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("귓불 접합 조형 기준본을 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, faces, strength)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        deformation=stats,
    )
    report[STRENGTH] = strength
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
