"""세분화 두상의 정면·후면 여유를 공유해 이륜 후연과 안쪽 홈 후보를 일괄 생성한다."""

import hashlib
import json
from scipy.ndimage import map_coordinates, distance_transform_edt
from scipy.spatial import cKDTree
import numpy as np
from scripts.ear_fairing import solve
from scripts.ear_section_trace import REAR_SLOT
from scripts.review_ear_landmarks import CENTERS, CROP_HALF, CROP_TOP
from workflow.domains.modeling_studio import (
    depth_contours as dc,
    geometry,
    head_sheet,
    lip_profile,
    replay_brow,
    replay_lid_fit,
    surface,
)
from workflow.domains.modeling_studio.replay_aperture import smooth

SOURCE_HASH = "4718a36013b5ca5d6f1d90ecf57832e7947769eb52d7ba9c1687c2102c4889b7"
PRESETS = ((2.9, 15, 3), (3.4, 25, 3.5), (3.8, 45, 4))


def displacements(points, view, amount, groove):
    """rear 카메라의 고정 원화 좌표에서 높이에 따라 휘는 홈의 중심을 정한다."""
    x, y, z = points.T * 1000
    u, b = abs(x), -z
    pixels = dc.project(points, REAR_SLOT, view)
    t = pixels[:, 0] - (CENTERS[REAR_SLOT] - CROP_HALF)
    h = pixels[:, 1] - (dc.FRAME_IMAGE_SHAPE[0] - head_sheet.SIZE) // 2 - CROP_TOP
    w = (
        smooth((y - 792) / 14)
        * smooth((850 - y) / 11)
        * smooth((b - 24) / 11)
        * smooth((u - 75) / 10)
    )
    line = 83 + 0.012 * (h - 86) ** 2
    crease = np.exp(-(((t - line) / 5) ** 2)) - 0.17 * np.exp(
        -(((t - line - 6) / 5) ** 2)
    )
    target = np.zeros((len(points), 3))
    target[:, 2] = w * (0.58 * groove * crease - amount * smooth((b - 38) / 5))
    target[:, 0] = w * groove * crease * 0.8
    target[:, 1] = w * 1.5 * np.tanh((y - 823) / 8)
    target[:, 1] += (
        smooth((u - 75) / 6)
        * smooth((b - 26) / 10)
        * (
            2.5 * np.exp(-(((y - 840) / 4.5) ** 2))
            - 2.6 * np.exp(-(((y - 802) / 5) ** 2))
        )
    )
    target[:, 2] += (
        w
        * (2.5 * smooth((y - 825) / 12) + 1.3 * smooth((805 - y) / 9))
        * smooth((b - 27) / 8)
    )
    target[:, 2] += (
        smooth((u - 78) / 12)
        * smooth((y - 791) / 15)
        * smooth((846 - y) / 12)
        * smooth((b - 15) / 12)
        * smooth((41 - b) / 10)
        * 1.8
    )
    target[:, 0] += w * (1.8 * smooth((y - 830) / 10) + 1 * smooth((805 - y) / 9))
    return target


def candidates(blob, camera, presets=PRESETS):
    """입력과 좌우 대응을 검증한다. 후보는 메모리에서만 반환하고 자동 채택하지 않는다."""
    if (
        hashlib.sha256(blob).hexdigest() != SOURCE_HASH
        or hashlib.sha256(camera).hexdigest() != replay_lid_fit.CAMERA_HASH
    ):
        raise ValueError("후연 실험 입력과 고정 카메라를 확인하세요.")
    views = json.loads(camera)
    points, faces = surface.read_part(
        geometry.parse_binary_model(blob, readonly=True), 0
    )[2:4]
    distance = np.full(len(points), np.inf)
    for slot in (0, 4):
        mask = dc.rasterize(points, faces, slot, views[slot])[1]
        margin = distance_transform_edt(mask)
        for sign in (1, -1):
            xy = dc.project(points * [sign, 1, 1], slot, views[slot])[:, 1::-1]
            distance = np.minimum(distance, map_coordinates(margin, xy.T, order=1))
    x, y, z = points.T * 1000
    ids = np.flatnonzero(
        (x < -74) & (z < -24) & (z > -57) & (y > 786) & (y < 856) & (distance > 0.78)
    )
    gaps, mirror = cKDTree(points).query(points[ids] * surface.REFLECTION)
    if not len(ids) or gaps.max() > 1e-8 or len(np.unique(mirror)) != len(ids):
        raise ValueError("이륜 대칭 대응을 확인하세요.")
    local = faces[np.isin(faces, ids).any(1)]
    vertices, triangles = np.unique(local, return_inverse=True)
    indices = np.searchsorted(vertices, ids)
    bounds = np.minimum(8, (distance[ids] - 0.5) * 0.68)
    for amount, stiffness, groove in presets:
        target = displacements(points, views[REAR_SLOT], amount, groove)
        shift = solve(
            points[vertices] * 1000,
            triangles.reshape(-1, 3),
            indices,
            target[ids],
            bounds,
            stiffness,
        )
        candidate = points.copy()
        candidate[ids] += shift * 0.001
        candidate[mirror] = candidate[ids] * surface.REFLECTION
        candidate = candidate.astype(np.float32).astype(float)
        lip_profile.deformation_report(points, candidate, faces)
        yield replay_brow.build(blob, lambda _: candidate)
