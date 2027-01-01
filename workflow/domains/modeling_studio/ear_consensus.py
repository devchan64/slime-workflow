"""r27.112에서 양쪽 귀의 여러 시점이 지지하는 깊이 변화만 조형한다."""

import hashlib
import io
import json

import numpy as np
from scipy.ndimage import binary_erosion
from scipy.spatial import cKDTree

from . import (
    antihelix_arch,
    geometry,
    head_sequence,
    head_sheet,
    lip_profile,
    lobule_join,
    replay_brow,
    replay_lashes,
    replay_lid_fit,
    silhouette_guard,
    surface,
    work_review,
)
from . import depth_contours as dc
from . import trial_review as trial
from .replay_aperture import smooth

STAGE = "earConsensus"
STRENGTH = "earConsensusStrength"
SOURCE = antihelix_arch.SOURCE
DIGEST = antihelix_arch.DIGEST
FIT_SLOTS = (1, 2, 3, 5, 6, 7)


def signed_shift(points, faces, normals, region, slot, view, mask, relative):
    """귀 바깥에서 척도를 추정하고 가시 삼각형의 잔차를 정점 법선 방향으로 환산한다."""
    depth, body, corners, bary = dc.rasterize(points, faces, slot, view)
    local = np.zeros_like(body)
    local[body] = region[corners].any(axis=1)
    offset = (len(body) - head_sheet.SIZE) // 2
    crop = slice(offset, offset + head_sheet.SIZE)
    valid = mask & body[crop]
    scale, bias = dc.fit_relative_depth(
        relative, depth[crop], binary_erosion(valid & ~local[crop], iterations=5)
    )
    use = local[crop] & binary_erosion(valid, iterations=2)
    if not use.any():
        return np.full(len(points), np.nan)
    target = np.full(body.shape, np.nan)
    target[crop][use] = relative[use] * scale + bias
    delta = target[body] - depth[body]
    delta -= np.nanmedian(delta)
    basis = dc.project(np.vstack([np.zeros(3), np.eye(3) * 0.001]), slot, view)[:, 2]
    cosine = normals @ (basis[1:] - basis[0])
    visible = np.isfinite(delta) & ((cosine[corners] * bary).sum(1) > 0.35)

    def collect(values):
        return np.bincount(
            corners[visible].ravel(),
            weights=(bary[visible] * values[visible, None]).ravel(),
            minlength=len(points),
        )

    votes = collect(np.ones(len(delta)))
    result = collect(np.clip(delta, -5, 5)) / np.maximum(votes, 1e-7) * cosine
    return np.where(votes > 0.1, result, np.nan)


def consensus(samples):
    """좌우 반사 쌍은 한 표로 세고 두 방향씩 상반된 부호를 지지하면 보류한다."""
    means = np.nansum(samples, axis=0) / np.maximum(np.isfinite(samples).sum(axis=0), 1)
    positive = (means > 0.3).sum(axis=0) >= 2
    negative = (means < -0.3).sum(axis=0) >= 2
    direction = positive.astype(int) - negative.astype(int)
    accepted = np.where(means * direction > 0.3, means, 0)
    return accepted.sum(axis=0) / np.maximum((accepted != 0).sum(axis=0), 1)


def shape(points, faces, strength, views, masks, depth):
    if type(strength) not in (int, float) or not 0 <= strength <= 1:
        raise ValueError("귀 깊이 보정 강도는 0~1 범위입니다.")
    if not strength:
        return points.copy()
    x, y, z = points.T * 1000
    weight = (
        smooth((x - 64) / 9)
        * smooth((y - 790) / 12)
        * smooth((847 - y) / 11)
        * smooth((-z - 1) / 12)
        * smooth((z + 47) / 10)
    )
    weight[replay_lashes.SOCKET_START :] = 0
    ids = np.flatnonzero(weight > 0)
    gap, mirror = cKDTree(points).query(points[ids] * lobule_join.MIRROR)
    if (
        not len(ids)
        or gap.max() > 1e-8
        or len(np.unique(mirror)) != len(ids)
        or np.any(mirror >= replay_lashes.SOCKET_START)
    ):
        raise ValueError("귀 깊이 좌우 대응을 확인하세요.")
    region = weight > 0
    region[mirror] = True
    normals = surface.calculate_vertex_normals(points, faces)
    shifts = np.full((len(views), len(points)), np.nan)
    for slot in FIT_SLOTS:
        shifts[slot] = signed_shift(
            points, faces, normals, region, slot, views[slot], masks[slot], depth[slot]
        )
    opposite = (-np.arange(len(views))) % len(views)
    heights = consensus(np.stack([shifts[:, ids], shifts[opposite][:, mirror]]))
    displacement = np.zeros_like(points)
    displacement[ids] = heights[:, None] * normals[ids]
    average = lobule_join.neighbor_average(faces, len(points), ids)
    for _ in range(15):
        displacement[ids] = 0.5 * (average @ displacement + displacement[ids])
    result = points.copy()
    result[ids] += 0.0008 * strength * weight[ids, None] * displacement[ids]
    result[mirror] = result[ids] * lobule_join.MIRROR
    return silhouette_guard.protect(points, result, faces, views)


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.112 검수본이 필요합니다.")
    inputs = root / trial.INPUTS
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL),
        strength,
        (inputs / trial.VIEWS).read_bytes(),
        (inputs / trial.DEPTH / head_sheet.ARCHIVE).read_bytes(),
    )


def apply_generated(blob, strength, camera, archive):
    if (
        hashlib.sha256(blob).hexdigest() != DIGEST
        or hashlib.sha256(camera).hexdigest() != replay_lid_fit.CAMERA_HASH
        or hashlib.sha256(archive).hexdigest() != head_sequence.DEPTH_HASH
    ):
        raise ValueError("귀 깊이 기준본과 원화·카메라 입력을 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    with np.load(io.BytesIO(archive)) as data:
        result = shape(
            points,
            faces,
            strength,
            json.loads(camera),
            data[trial.MASK].astype(bool),
            data[trial.DEPTH],
        )
    deformation = lip_profile.deformation_report(points, result, faces)
    report = {
        "stages": [{"reviewId": SOURCE, "sha256": DIGEST}],
        "deformation": deformation,
        "fitSlots": list(FIT_SLOTS),
        STRENGTH: strength,
    }
    return (
        replay_brow.build(blob, lambda _: result) if deformation["vertices"] else blob
    ), report
