"""r27.57의 미간 중앙 세로 굴곡을 줄이고 측면 콧등의 돌출량을 보상한다."""

import hashlib
import json
import numpy as np
from scipy.ndimage import gaussian_filter1d, map_coordinates
from . import (
    replay_nasion as ns,
    replay_lashes,
    brow_lighting,
    replay_aperture as ap,
    replay_brow,
    replay_bridge_fit,
    geometry,
    surface,
    trial_review,
    head_sheet,
    work_review,
)

CENTER_ERRORS = "centerDepthErrors"
SOURCE = "replay-concha-r27.57"
DIGEST = "2fbba16b44e8a7f81132202577d86f9ba2d5ef87d79e3e89bb4f8b73eb7b9f01"


def shape(points):
    """중심에서 9mm 안쪽 외피만 0.25mm 단면으로 표본화하고 5mm 폭으로 평활화한다."""
    x, y, z = points.T * 1000
    use = (
        (abs(x) < 9)
        & (y > 809)
        & (y < 859)
        & (z > 73)
        & (np.arange(len(x)) < replay_lashes.SOCKET_START)
    )
    X, Y, Z = abs(x[use]), y[use], z[use]
    grid = ns.section(points)(
        np.arange(0, 20, 0.25)[:, None], np.arange(798, 871, 0.25)
    )
    grid = np.where(np.isfinite(grid), grid, 73)
    delta = gaussian_filter1d(grid, 20, axis=1) - grid
    smooth = ap.smooth
    window = (
        smooth((9 - X) / 6)
        * smooth((Y - 809) / 12)
        * smooth((859 - Y) / 14)
        * smooth((Z - 73) / 6)
    )
    result = points.copy()
    result[use, 2] += (
        0.00085
        * window
        * (
            map_coordinates(delta, [4 * X, 4 * (Y - 798)], order=1)
            - 0.64 * np.exp(-(((Y - 828) / 12) ** 2))
        )
    )
    return result


def from_reviews(root):
    return review_skin(root, SOURCE, DIGEST, shape)


def review_skin(
    root,
    key,
    digest,
    sculpt,
    *,
    lighting=False,
    central=False,
    ripple=False,
    split_brow=False,
):
    item = work_review.entries(root).get(key)
    if not item:
        raise ValueError(f"{key} 검수본이 필요합니다.")
    source = work_review.read_asset(root, item, work_review.MODEL)
    if hashlib.sha256(source).hexdigest() != digest:
        raise ValueError(f"{key} 원본을 확인하세요.")
    result = replay_brow.build(source, sculpt)
    inputs = root / trial_review.INPUTS
    views = json.loads((inputs / trial_review.VIEWS).read_text())

    def skin(blob):
        return surface.read_part(geometry.parse_binary_model(blob, readonly=True), 0)[
            2:4
        ]

    before, faces = skin(source)
    after, _ = skin(result)
    with np.load(inputs / trial_review.DEPTH / head_sheet.ARCHIVE) as data:
        masks = data[trial_review.MASK].astype(bool)
        regions = replay_bridge_fit.measure_regions(
            before,
            before,
            after,
            faces,
            views,
            data,
            regions=(False, True) if central else (False,),
        )
        if split_brow:
            sides = replay_bridge_fit.measure_brow_sides(
                before, after, faces, views, data
            )
    report = dict(
        stages=[dict(reviewId=key, sha256=digest)],
        bendBefore=ns.bend(before),
        bendAfter=ns.bend(after),
        depthErrors=regions[False],
        before=replay_brow.measure(source, views, masks),
        after=replay_brow.measure(result, views, masks),
        blinkCheck=replay_lashes.verify_blink(result),
    )
    if split_brow:
        report.update(browSides=sides)
    if central:
        report[CENTER_ERRORS] = regions[True]
        report.update(
            transverseBefore=ns.transverse_bend(before),
            transverseAfter=ns.transverse_bend(after),
        )
    if lighting:
        report[brow_lighting.REPORT], report[brow_lighting.SHEET_NAME] = (
            brow_lighting.compare(
                before, after, faces, views, central=central, ripple=ripple
            )
        )
    return result, report
