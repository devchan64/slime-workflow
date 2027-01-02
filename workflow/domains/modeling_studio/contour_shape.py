"""전체 두상의 정합된 상대 깊이에서 등고선 법선과 부호 있는 곡률을 비교한다."""

import hashlib

import numpy as np
from scipy.ndimage import binary_erosion, distance_transform_edt, gaussian_filter

from . import geometry, region_tools, region_transfer, surface, work_review

PREVIEW = "pathPreview"
HASH = "sourceHash"

SOURCE = "comparison-r27.174"
REVIEW = "reviewId"
PROJECT = "project"
SIGMA = 3
# r27.1의 정합된 측면 414px 좌표. 끝 좌표 제외.
REGIONS = {
    "belowEar": np.s_[263:306, 148:195],
    "jaw": np.s_[275:321, 195:296],
    "chin": np.s_[296:349, 296:340],
    "neck": np.s_[326:375, 165:206],
}


def normals(field, support):
    """배경이 필터에 들어가지 않도록 가중 평균을 쓰고 평탄부를 제외한다."""
    weights = gaussian_filter(support.astype(float), SIGMA)
    smooth = gaussian_filter(
        np.where(support, field, 0.0).astype(float), SIGMA
    ) / np.maximum(weights, 1e-12)
    dy, dx = np.gradient(smooth)
    length = np.hypot(dx, dy)
    span = np.ptp(np.percentile(field[support], [2, 98]))
    strong = length > span * 0.0002
    scale = np.where(strong, length, 1.0)
    nx, ny = dx / scale, dy / scale
    curvature = np.gradient(nx, axis=1) + np.gradient(ny, axis=0)
    return nx, ny, curvature, strong


def compare(reference, model, valid, coords, regions=REGIONS):
    """coords는 원화 픽셀에서 메시 렌더로 가는 역매핑이다. 접힘 주변은 집계하지 않는다."""
    yy, yx = np.gradient(coords[0])
    xy, xx = np.gradient(coords[1])
    jac = yy * xx - yx * xy
    support = valid & np.isfinite(reference) & np.isfinite(model) & (jac > 0)
    if not support.any():
        raise ValueError("정합된 깊이 표본이 없습니다.")
    ax, ay, ka, a = normals(reference, support)
    bx, by, kb, b = normals(model, support)
    keep = binary_erosion(a & b) & (distance_transform_edt(support) > 2 * SIGMA)
    angle = np.degrees(np.arctan2(abs(ax * by - ay * bx), ax * bx + ay * by))
    bend = abs(ka - kb)
    result = {}
    for name, area in regions.items():
        selected = keep[area]
        stats = {
            "samples": int(selected.sum()),
            "pixels": int(selected.size),
            "foldedPixels": int((valid & (jac <= 0))[area].sum()),
        }
        result[name] = stats
        if not selected.any():
            continue
        errors = angle[area][selected]
        row, col = np.unravel_index(
            np.argmax(np.where(selected, bend[area], -1)), selected.shape
        )
        y, x = int(row + area[0].start), int(col + area[1].start)
        stats.update(
            meanAngleDeg=float(errors.mean()),
            p90AngleDeg=float(np.percentile(errors, 90)),
            meanCurvatureErrorPerPx=float(bend[area][selected].mean()),
            worstBendReferenceXY=[x, y],
            worstBendModelXY=coords[::-1, y, x].tolist(),
            referenceCurvature=float(ka[y, x]),
            modelCurvature=float(kb[y, x]),
        )
    return result


def preview_stroke(skin, edit):
    """단일 패스도 일괄 검수와 같은 대칭·잠금·면 검사를 적용한다."""
    return next(preview_strokes(skin, (edit,)))


def preview_strokes(skin, edits):
    """같은 원본에 독립적으로 적용한다. 경로와 반경이 유지될 때만 거리장을 재사용한다."""
    points, faces = skin
    solver = None
    for edit in edits:
        validate_stroke(edit)
        if solver is None:
            solver = region_tools.DeformationBatch(points, surface.surface_data(points, faces))
        edited = surface.mirror_offsets(points, solver.stroke(edit))
        region_transfer.verify(points, edited, faces, edit.get(region_transfer.LOCKS, []))
        yield edited, faces


def validate_stroke(edit):
    allowed = {
        region_tools.CURVE,
        region_tools.HEIGHTS,
        region_tools.FEATHER,
        region_tools.RADII,
        region_transfer.LOCKS,
    }
    if (
        not isinstance(edit, dict)
        or edit.keys() - allowed
        or not allowed - {region_transfer.LOCKS, region_tools.FEATHER} <= edit.keys()
    ):
        raise ValueError("경로와 제어점별 높이·반경을 지정하세요.")


def level_skin(skin, edit, *, report=None):
    """표정 타깃은 유지하고 +X 피부의 국소 이동만 반대편에 복사한다."""
    if not isinstance(edit, dict) or edit.keys() - surface.LEVEL_FIELDS:
        raise ValueError("평탄화 브러시 입력을 확인하세요.")
    points, faces = skin
    result, _ = surface.patch(
        points,
        faces,
        dict(edit, operation=surface.LEVEL),
        surface.surface_data(points, faces),
        level_report=report,
    )
    edited = surface.mirror_offsets(points, result)
    locked = edit.get("locked", [])
    if not np.array_equal(edited[locked], points[locked]):
        raise ValueError("반대편 잠금 정점이 이동했습니다.")
    region_transfer.verify(points, edited, faces, edit.get(region_transfer.LOCKS, []))
    return edited, faces


def preview_level(root, payload):
    return _inspect(root, payload, brush=surface.LEVEL)


def run(root, payload):
    return _inspect(root, payload, brush=None)


def preview(root, payload):
    return _inspect(root, payload, brush=PREVIEW)


def _inspect(root, payload, *, brush):
    """등록된 피부 메시만 읽고 원화와 카메라 해시가 일치하는 전용 좌표에서 진단한다."""
    from scripts import head_mapped_ear as ear

    key = payload.get(REVIEW)
    if (
        set(payload) != ({PROJECT, REVIEW, brush, HASH} if brush else {PROJECT, REVIEW})
        or not isinstance(key, str)
        or key not in (items := work_review.entries(root))
    ):
        raise ValueError("등록된 검수 ID와 브러시 미리보기의 원본 해시를 확인하세요.")
    source = root / SOURCE
    if source.is_symlink() or not source.is_dir():
        raise ValueError("r27.1 정합 자료가 필요합니다.")
    views, archive, _ = ear.inputs(root, source)
    data = work_review.read_asset(root, items[key], work_review.MODEL)
    skin = surface.read_part(geometry.parse_binary_model(data, readonly=True), 0)[2:4]
    digest = hashlib.sha256(data).hexdigest()
    if brush and digest != payload[HASH]:
        raise ValueError("브러시 기준 모델 해시가 다릅니다.")
    slot = ear.review.SIDE
    aligned = ear.cut.aligned_views(views)
    with np.load(archive) as fields:
        reference = fields[f"{ear.DEPTH_KEY}{slot}"]
        mask = fields[f"{ear.cut.MASK_KEY}{slot}"].astype(bool)
    info = {REVIEW: key, HASH: digest, "mapping": SOURCE}
    samples = []
    before = _metrics(skin, aligned, reference, mask, samples)
    if not brush:
        return {**info, **before}
    from scripts import head_profile_plate as plate

    if brush == surface.LEVEL:
        report = {}
        edited = level_skin(skin, payload[brush], report=report)
        info["heightFit"] = report
    else:
        edited = preview_stroke(skin, payload[brush])
    after = _metrics(edited, aligned, reference, mask, samples)
    common = mask & samples[0][1] & samples[1][1]
    normalized = plate.warp.side.normalize(
        [reference, samples[0][0], samples[1][0]], common
    )
    before["mandibleContrast"], after["mandibleContrast"] = plate.mandible_sections(
        normalized, common
    )
    displacement = np.linalg.norm(edited[0] - skin[0], axis=1)
    return {
        **info,
        "before": before,
        "after": after,
        "moved": int(np.count_nonzero(displacement > 1e-8)),
        "maxMoveMm": float(displacement.max() * 1000),
        "safeToApply": False,
    }


def _metrics(skin, aligned, reference, mask, samples=None):
    from scripts import head_helix_distort as warp
    from scripts import head_mapped_ear as ear
    from scripts import head_profile_plate as plate

    depth, visible = ear.render(*skin, aligned, ear.review.SIDE)
    mapped, valid, coords, stats = warp.align(
        reference, mask, depth, visible, facial=True
    )
    if samples is not None:
        samples.append((mapped, valid))
    return {
        "jawBendP95": plate.bend(depth)["jaw"],
        "rawLinesPx": stats["rawLinesPx"],
        "mappedLinesPx": stats["mappedLinesPx"],
        "regions": compare(reference, mapped, valid & mask, coords),
        "neckReboundMm": [
            plate.neck_section(depth, visible, c)["reboundMm"]
            for c in plate.NECK_COLUMNS
        ],
    }
