"""r27.48의 고정 측정 영역에서 r27.49의 미간 깊이를 두 반경으로 보정한다."""

import hashlib
import json
import numpy as np
from scipy.ndimage import binary_erosion, gaussian_filter
from . import (
    depth_contours,
    display_glb,
    geometry,
    head_sheet,
    replay_aperture,
    replay_glabella,
    replay_lashes,
    replay_nasion,
    surface,
    trial_review,
    work_review,
)

SOURCE = "replay-glabella-r27.49"
DIGEST = "3e48845173a5e1b9be8e66934fa062ebf99a68756eceef7eeb289c7362e54529"
SLOTS = (0, 1, 7)
CENTERS_MM = tuple((x, y) for x in (6, 13, 20, 27) for y in (820, 829, 838, 847, 856))
# 원화 3시점의 절대 깊이와 기울기 오차를 함께 최소화한 중심별 변위(mm).
WIDE = (
    -0.47151726639557295,
    0.6299145398865914,
    -0.1992913514466838,
    0.39581536881286056,
    -0.40753277449261766,
    -1.0271757251854858,
    0.6231885857780962,
    -0.5941901117904906,
    -0.043795614875086986,
    -0.07672626366801319,
    -0.4450101692890693,
    0.513735187480732,
    0.08402711154556532,
    0.0862774550695757,
    -0.34144788537965504,
    -0.03218634405321207,
    0.2647323667838647,
    0.7658912391183978,
    0.6945715049913035,
    0.04451809975462024,
)
NARROW = (
    -0.47498291096336254,
    0.7272953987252587,
    -0.10580171277232553,
    0.13573759267097127,
    -1.0544128221080322,
    -1.6532884768072944,
    0.6162418205938571,
    -0.5869626668817811,
    0.6841764447027543,
    -0.35525214166424585,
    -0.8537371861926881,
    1.0270861781961733,
    0.35906769257025933,
    -0.33896880042152616,
    0.21906558128926618,
    0.04515945832455798,
    0.45591434256660773,
    0.8499999999999999,
    1.1177119840220717,
    0.15797404637745666,
)


def adjust(reference, current):
    """원본 좌표로 가중치를 고정해 후보에 따라 보정 영역이 이동하지 않도록 한다."""
    x, y, z = reference.T * 1000
    use = (
        (np.arange(len(current)) < replay_lashes.SOCKET_START)
        & (abs(x) < 34)
        & (z > 70)
        & (y > 809)
        & (y < 866)
    )
    x, y, z = abs(x[use]), y[use], z[use]
    smooth = replay_aperture.smooth
    window = (
        smooth(x / 8)
        * smooth((34 - x) / 10)
        * smooth((z - 70) / 8)
        * smooth((y - 809) / 11)
        * smooth((866 - y) / 10)
    )

    def displacement(width, height, coefficients):
        fields = np.stack(
            [
                np.exp(-(((x - i) / width) ** 2) - ((y - j) / height) ** 2)
                for i, j in CENTERS_MM
            ],
            axis=1,
        )
        moved = current.copy()
        moved[use, 2] += ((window[:, None] * fields) @ coefficients) * 0.001
        return moved - current

    return current + 0.4 * displacement(11, 14, WIDE) + 0.3 * displacement(7, 9, NARROW)


def measure(reference, current, fitted, faces, views, archive, *, central=False):
    """조형에 사용한 3시점의 고정 피부 화소만 측정한다. AI 깊이는 실측치가 아니다."""
    return measure_regions(
        reference, current, fitted, faces, views, archive, regions=(central,)
    )[central]


def measure_regions(
    reference, current, fitted, faces, views, archive, *, regions=(False, True)
):
    """한 시점의 투영·보정·경사 계산을 공유하고 중앙과 바깥 피부는 따로 집계한다."""
    rows = {central: [] for central in regions}
    for slot in SLOTS:

        def render(points):
            return depth_contours.rasterize(points, faces, slot, views[slot])

        depth, mask, ids, weights = render(reference)
        start = (len(depth) - head_sheet.SIZE) // 2
        crop = slice(start, start + head_sheet.SIZE)
        xyz = np.zeros((*mask.shape, 3))
        xyz[mask] = (reference[ids] * weights[:, :, None]).sum(1) * 1000
        x, y, z = xyz[crop].transpose(2, 0, 1)
        reliable = archive[trial_review.MASK][slot].astype(bool) & mask[crop]
        calibration = reliable & ((y > 872) | (y < 810)) & (z > 35)
        raw = archive[trial_review.DEPTH][slot]
        scale, bias = depth_contours.fit_relative_depth(raw, depth[crop], calibration)
        skin = (
            reliable
            & (abs(x) < 23)
            & (y > 822)
            & (y < 853)
            & (z > 72)
            & (archive[trial_review.RGB][slot, :, :, 0] > 185)
        )

        def residual(actual):
            error = gaussian_filter(actual[crop] - (raw * scale + bias), 1.6)
            return np.abs(error), np.linalg.norm(np.array(np.gradient(error)), axis=0)

        baseline = residual(depth)
        before = baseline if current is reference else residual(render(current)[0])
        after = residual(render(fitted)[0])

        for central, records in rows.items():
            area = skin & ((abs(x) <= 6) if central else (abs(x) > 6))
            if not area.any():
                raise ValueError("미간 피부 표본을 찾지 못했습니다.")

            def score(values):
                error, slope = values
                return dict(
                    depthMm=float(error[area].mean()),
                    slopeMmPerPx=float(slope[area].mean()),
                )

            records.append(
                dict(
                    slot=slot,
                    pixels=int(area.sum()),
                    reference=score(baseline),
                    before=score(before),
                    after=score(after),
                )
            )
    return rows


def from_reviews(root, *, smooth_nasion=False, fit_profile=False):
    items = work_review.entries(root)
    stages = []

    def read(key, digest):
        if key not in items:
            raise ValueError(f"미간 기준본이 필요합니다. {key}")
        data = work_review.read_asset(root, items[key], work_review.MODEL)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("미간 검수본의 원본 해시를 확인하세요.")
        stages.append(dict(reviewId=key, sha256=digest))
        return geometry.parse_binary_model(data)

    base = read(replay_glabella.SOURCE, replay_glabella.DIGEST)
    reference = surface.read_part(base, 0)[2]
    model = (
        read(replay_nasion.SOURCE, replay_nasion.DIGEST)
        if smooth_nasion
        else read(SOURCE, DIGEST)
    )
    _, primitive, current, faces, _ = surface.read_part(model, 0)
    fitted = (
        replay_nasion.adjust(current) if smooth_nasion else adjust(reference, current)
    )

    if fit_profile:
        fitted = replay_nasion.fit_profile(current, fitted)

    def vector(values):
        return model.append_accessor_values(
            values, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    normal = surface.calculate_vertex_normals(fitted, faces)
    primitive[display_glb.ATTRIBUTES].update(
        POSITION=vector(fitted), NORMAL=vector(normal)
    )
    for target in primitive[display_glb.TARGETS]:
        end = fitted + model.read_accessor_values(
            target[geometry.VERTEX_POSITION_FIELD]
        )
        target[geometry.VERTEX_NORMAL_FIELD] = vector(
            surface.calculate_vertex_normals(end, faces) - normal
        )
    blob = display_glb.compact(model.serialize_binary_model())
    result = surface.read_part(geometry.parse_binary_model(blob, readonly=True), 0)[2]
    inputs = root / trial_review.INPUTS
    views = json.loads((inputs / trial_review.VIEWS).read_text())
    with np.load(inputs / trial_review.DEPTH / head_sheet.ARCHIVE) as data:
        metrics = measure(reference, current, result, faces, views, dict(data))
    extra = {}
    if smooth_nasion:
        before, after = replay_nasion.bend(current), replay_nasion.bend(result)
        if after >= before:
            raise ValueError("콧등 단면 굴곡이 개선되지 않았습니다.")
        peak_before = replay_nasion.bend(current, 100)
        peak_after = replay_nasion.bend(result, 100)
        if peak_after > peak_before:
            raise ValueError("콧등의 단일 단면 최대 굴곡이 증가했습니다.")
        extra.update(nasionPeakMm=dict(before=peak_before, after=peak_after))
        extra.update(nasionBendMm=dict(before=before, after=after))
    return blob, dict(
        **extra,
        stages=stages,
        bridgeFit=metrics,
        blinkCheck=replay_lashes.verify_blink(blob),
    )


def _skin_projection(points, faces, slot, view):
    depth, mask, corners, weights = depth_contours.rasterize(points, faces, slot, view)
    skin = np.zeros_like(mask)
    skin[mask] = (corners < replay_lashes.SOCKET_START).all(axis=1)
    xyz = np.zeros((*mask.shape, 3))
    xyz[mask] = (points[corners] * weights[:, :, None]).sum(axis=1) * 1000
    crop_start = (len(mask) - head_sheet.SIZE) // 2
    crop = slice(crop_start, crop_start + head_sheet.SIZE)
    return depth[crop], mask[crop], skin[crop], xyz[crop].transpose(2, 0, 1)


def _skin_residual(delta, valid):
    """안와·눈썹 경계에서 제외한 표본이 평활값에 섞이지 않게 가중치를 정규화한다."""
    weight = gaussian_filter(valid.astype(float), 1.6)
    error = gaussian_filter(np.where(valid, delta, 0), 1.6) / np.maximum(weight, 1e-6)
    return np.abs(error), np.hypot(*np.gradient(error))


def measure_brow_sides(before, after, faces, views, archive):
    """r27.82 계열의 고정 피부와 카메라에서 좌우를 분리한다. 가려진 쪽을 0점으로 대체하지 않는다."""
    rows = []
    for slot in SLOTS:
        depth, visible, skin, (x, y, z) = _skin_projection(
            before, faces, slot, views[slot]
        )
        fitted, _, other_skin, _ = _skin_projection(after, faces, slot, views[slot])
        reliable = visible & archive[trial_review.MASK][slot].astype(bool)
        calibration = reliable & ((y > 872) | (y < 810)) & (z > 35)
        raw = archive[trial_review.DEPTH][slot]
        scale, bias = depth_contours.fit_relative_depth(raw, depth, calibration)
        valid = (
            reliable
            & skin
            & other_skin
            & (archive[trial_review.RGB][slot, :, :, 0] > 185)
            & (z > 69)
        )
        region = (
            binary_erosion(valid)
            & (abs(x) > 13)
            & (abs(x) < 30)
            & (y > 820)
            & (y < 856)
        )
        old, new = [
            _skin_residual(d - raw * scale - bias, valid) for d in (depth, fitted)
        ]
        for side in (-1, 1):
            area = region & (x * side > 0)
            if not area.any():
                raise ValueError(
                    f"시점 {slot}의 X 부호 {side} 눈두덩 피부 표본이 없습니다."
                )
            scores = [
                dict(depthMm=float(e[area].mean()), slopeMmPerPx=float(g[area].mean()))
                for e, g in (old, new)
            ]
            rows.append(
                dict(
                    slot=slot,
                    side=side,
                    pixels=int(area.sum()),
                    before=scores[0],
                    after=scores[1],
                )
            )
    return rows
