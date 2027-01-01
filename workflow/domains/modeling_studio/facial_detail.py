"""같은 위상의 r27.97 계열에서 눈과 귀·하악 피부의 국소 품질을 비교한다."""

import hashlib
from . import display_glb, replay_lid_fit, work_review, replay_brow, lip_profile
from .replay_aperture import smooth
import numpy as np
from scipy.spatial import cKDTree
from . import (
    eye_opening as eye,
    replay_lashes as lash,
    replay_canthus,
    surface,
    geometry,
    face_motion_review as motion,
)

BASE = "replay-lidCrown-r27.97"
DIGEST = "3a76337aafa45079a78c70487fcf094420c379ce2048ca5fcbb9bfe3e2154dbd"
# 중심과 반경은 mm. 두 반구의 동일 부위를 평가한다.
PATCHES = {
    "glabella": ((0, 841, 83), (13, 17, 15)),
    "upperOrbit": ((33, 849, 70), (25, 11, 18)),
    "earRoot": ((66, 794, -9), (10, 16, 14)),
    "jawAngle": ((52, 764, 9), (13, 20, 22)),
    "jawSide": ((43, 753, 29), (14, 14, 16)),
    "underChin": ((21, 740, 33), (18, 9, 15)),
    "neck": ((37, 730, 1), (11, 20, 24)),
    "helix": ((85, 824, -25), (7, 17, 11)),
    "antihelix": ((78, 821, -21), (8, 7, 6)),
    "tragus": ((74, 813, -13), (7, 6, 4)),
    "concha": ((75, 811, -20), (9, 5, 4)),
    "lobule": ((76, 799, -18), (9, 6, 8)),
}


def residuals(
    points,
    faces,
    *,
    selected=None,
    neighbors=90,
    radius_mm=3.5,
    normal_limits=(0.6, 0.3),
):
    """피부 법선 방향 잔차를 구한다. 국소 이차 곡면으로 큰 곡률을 보존한다."""
    xyz = points[: lash.SOCKET_START] * 1000
    normals = surface.calculate_vertex_normals(points, faces)[: len(xyz)]
    folded = xyz.copy()
    folded[:, 0] = abs(folded[:, 0])
    areas = {
        key: np.sum(((folded - center) / radius) ** 2, axis=1) < 1
        for key, (center, radius) in PATCHES.items()
    }
    ids = (
        np.flatnonzero(np.logical_or.reduce(list(areas.values())))
        if selected is None
        else selected
    )
    tree = cKDTree(xyz)
    error = np.full(len(points), np.nan)
    for chunk in np.array_split(ids, max(1, len(ids) // 512)):
        if not len(chunk):
            continue
        dist, near = tree.query(xyz[chunk], k=neighbors)
        n = normals[chunk]
        tangent = np.cross(n, np.eye(3)[np.argmin(abs(n), axis=1)])
        tangent /= np.maximum(np.linalg.norm(tangent, axis=1, keepdims=True), 1e-10)
        basis = np.stack([tangent, np.cross(n, tangent), n], axis=2)
        u, v, h = np.moveaxis((xyz[near] - xyz[chunk, None]) @ basis, 2, 0)
        alignment = np.clip(
            ((normals[near] * n[:, None]).sum(2) - normal_limits[0]) / normal_limits[1],
            0,
            1,
        )
        if selected is not None:
            alignment = smooth(alignment)
        weight = np.exp(-((dist / radius_mm) ** 2)) * alignment
        design = np.stack([np.ones_like(u), u, v, u * u, u * v, v * v], axis=2)
        weighted = design.transpose(0, 2, 1) * weight[:, None]
        fit = np.linalg.solve(
            weighted @ design + np.eye(6) * 1e-8, weighted @ h[:, :, None]
        )
        valid = (weight > 0.1).sum(1) >= 18
        error[chunk[valid]] = fit[valid, 0, 0]
    return error, {key: np.flatnonzero(mask) for key, mask in areas.items()}


def outer_iou(actual, target, index):
    """좌우 눈 순서를 뒤집어 기존 안쪽 20%와 같은 규칙으로 바깥쪽을 측정한다."""
    return eye.inner_corner_iou(actual, target, index ^ 1)


def rings(points):
    size = lash.LID_ROWS * lash.RING_SIZE
    return points[lash.LID_START : lash.LID_START + 2 * size].reshape(
        2, lash.LID_ROWS, lash.RING_SIZE, 3
    )


def measure(blob, views):
    model = geometry.parse_binary_model(blob, readonly=True)
    posed, _ = motion.pose(model, np.zeros(8))
    parts = [posed[i] for i in eye.PARTS]
    eyes = []
    for i, (slot, cx) in enumerate(eye.CROPS):
        ref = eye.reference(i)
        actual = eye.exposure(parts, i, views)
        bare = eye.exposure(parts[:3], i, views)
        eyes.append(
            dict(
                slot=slot,
                centerX=cx,
                iou=eye.score(actual, ref)["iou"],
                cornerIoU=eye.inner_corner_iou(actual, ref, i),
                outerIoU=outer_iou(actual, ref, i),
                noLashesIoU=eye.score(bare, ref)["iou"],
            )
        )
    points, faces = posed[0]
    grid = rings(points)
    rim = lash.CONTACT_ROW
    thickness = 1000 * np.linalg.norm(grid[:, rim] - grid[:, rim + 1], axis=2)
    upper = grid[:, rim, :, 1] > 0.830
    widths = []
    for part in replay_canthus.LASH_PARTS:
        strip = posed[part][0].reshape(-1, replay_canthus.LASH_RING_SIZE, 3)
        widths.append(
            [
                float(np.median(v))
                for v in np.array_split(np.ptp(strip[:, :, 1], axis=1) * 1000, 3)
            ]
        )
    err, regions = residuals(points, faces)
    patches = {}
    for key, ids in regions.items():
        values = abs(err[ids])
        valid = values[np.isfinite(values)]
        patches[key] = dict(
            total=len(ids),
            samples=len(valid),
            p95Mm=float(np.percentile(valid, 95)) if len(valid) >= 18 else None,
        )
    return dict(
        eyes=eyes,
        upperRimMm=float(np.median(thickness[upper])),
        lowerRimMm=float(np.median(thickness[~upper])),
        linerHeightMm=widths,
        patches=patches,
    )


STAGE = "facialDetail"
STRENGTH = "detailStrength"
SKIN_REGIONS = (
    "glabella",
    "upperOrbit",
    "earRoot",
    "jawAngle",
    "jawSide",
    "underChin",
    "neck",
)


def skin_shift(points, faces):
    """해부학적 돌기와 접촉부를 피하고 반사 쌍에 같은 국소 평활 변위를 적용한다."""
    err, _ = residuals(points, faces)
    xyz = points * 1000
    folded = xyz.copy()
    folded[:, 0] = abs(folded[:, 0])
    weight = np.zeros(len(points))
    for key in SKIN_REGIONS:
        center, radius = PATCHES[key]
        weight = np.maximum(
            weight,
            smooth((1 - np.sum(((folded - center) / radius) ** 2, axis=1)) / 0.65),
        )
    ids = np.flatnonzero((weight > 0) & np.isfinite(err) & (xyz[:, 0] >= 0))
    distance, mirror = cKDTree(xyz).query(xyz[ids] * [-1, 1, 1])
    if distance.max() > 1e-5:
        raise ValueError("표면 좌우 대응이 일치하지 않습니다.")
    normals = surface.calculate_vertex_normals(points, faces)
    shift = np.zeros_like(points)
    step = np.clip(err[ids], -0.16, 0.16) * weight[ids] * 0.72
    shift[ids] = normals[ids] * step[:, None] / 1000
    shift[mirror] = shift[ids] * [-1, 1, 1]
    shift[xyz[:, 0] == 0, 0] = 0
    return shift


def lid_shift(points):
    """내벽과 접합행은 고정하고 바깥 피부를 앞으로 둥글게 부풀린다."""
    delta = np.zeros_like(points)
    grid = rings(points) * 1000
    rim = lash.CONTACT_ROW
    lift = 0.17 + 0.15 * smooth((grid[:, rim, :, 1] - 823) / 10)
    fade = (
        smooth((grid[:, rim, :, 2] - 51) / 9)
        * smooth((abs(grid[:, rim, :, 0]) - 21) / 6)
        * smooth((53 - abs(grid[:, rim, :, 0])) / 6)
    )
    profile = smooth(np.arange(rim + 1) / rim)
    rings(delta)[:, : rim + 1, :, 2] = (
        0.001 * profile[None, :, None] * (lift * fade)[:, None, :]
    )
    x, y, z = points.T * 1000
    inner = (
        np.exp(-(((abs(x) - 20) / 4) ** 2) - ((y - 826) / 4) ** 2)
        * smooth((z - 57) / 8)
        * smooth((76 - z) / 5)
    )
    outer = np.exp(-(((abs(x) - 54) / 5) ** 2) - ((y - 831) / 5) ** 2) * smooth(
        (z - 44) / 7
    )
    delta[:, 0] += 0.001 * np.sign(x) * (-0.48 * inner - 0.28 * outer)
    delta[:, 1] += 0.001 * (0.22 * inner - 0.26 * outer)
    return delta


def liner_shift(strip, roots):
    """보이는 높이만 줄이고 각 단면의 두 뿌리와 닫힌 눈의 위치를 보존한다."""
    grid = strip.reshape(len(roots), replay_canthus.LASH_RING_SIZE, 3)
    u = np.linspace(0, 1, len(roots))[:, None]
    shift = np.broadcast_to(roots[:, None], grid.shape).copy()
    shift[:, :, 1] -= (grid[:, :, 1] - grid[:, :1, 1]) * (0.19 + 0.14 * (1 - u) ** 2)
    shift[:, [0, -1]] = roots[:, None]
    return shift.reshape(strip.shape)


def apply_generated(blob, strength):
    if type(strength) not in (int, float) or not 0 <= strength <= 1:
        raise ValueError("얼굴 세부 강도는 0~1 범위입니다.")
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("r27.97 기준본을 확인하세요.")
    model = geometry.parse_binary_model(blob)
    _, _, p, f, _ = surface.read_part(model, 0)
    skin = skin_shift(p, f)
    model = geometry.parse_binary_model(
        replay_brow.build(blob, lambda a: a + skin * strength)
    )
    shift = lid_shift(p)
    stats = lip_profile.deformation_report(p, p + (skin + shift) * strength, f)
    replay_lid_fit.update_part(model, 0, shift * strength)
    for side, index in enumerate(replay_canthus.LASH_PARTS):
        strip = surface.read_part(model, index)[2]
        delta = liner_shift(strip, shift[lash.upper_indices(side)])
        replay_lid_fit.update_part(model, index, delta * strength)
    result = display_glb.compact_model(model) if strength else blob
    report = dict(
        deformation=stats,
        stages=[dict(reviewId=BASE, sha256=DIGEST)],
        blinkCheck=lash.verify_blink(result),
    )
    report[STRENGTH] = strength
    return result, report


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(BASE)
    if not item:
        raise ValueError("r27.97 검수본이 필요합니다.")
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength
    )


EYE_FIELDS = ("iou", "cornerIoU", "outerIoU", "noLashesIoU")
TRIAL_LIMITS = (0.0, 0.005, 0.01, 0.02)


def regressions(before, after):
    """원화 창별 퇴행을 모두 보존하고 실험 허용폭별 재검토 건수를 함께 센다."""
    changes = []
    for (slot, center), a, b in zip(
        eye.CROPS, before["eyes"], after["eyes"], strict=True
    ):
        if any((row["slot"], row["centerX"]) != (slot, center) for row in (a, b)):
            raise ValueError("같은 눈 검수 창을 비교하세요.")
        for name in EYE_FIELDS:
            if not all(0 <= v[name] <= 1 for v in (a, b)):
                raise ValueError("눈 윤곽 일치율이 유효하지 않습니다.")
            if b[name] < a[name]:
                changes.append(
                    dict(slot=slot, centerX=center, metric=name, loss=a[name] - b[name])
                )
    return dict(
        regressions=changes,
        sensitivity=[
            dict(limit=limit, count=sum(row["loss"] > limit + 1e-12 for row in changes))
            for limit in TRIAL_LIMITS
        ],
    )
