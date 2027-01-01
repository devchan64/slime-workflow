"""8방향에서 같은 피부 부위가 보이는 경우에 한해 귀 구조별 상대 깊이를 대조한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import binary_erosion

from scripts import ear_section_trace
from scripts.ear_tangent_review import tangent_rows
from scripts.ear_cross_section import compare_sections, posterior_sections
from scripts.ear_fold_angles import compare_angles
from scripts.ear_surface_tracks import track
from scripts.ear_view_limits import diagnose as posterior_limits
from scripts.review_ear_landmarks import (
    MATCH_ORDER,
    ONE_SIDE_FLAG,
    SIDE_SLOT,
    front_outline,
    side_posterior,
)
from scripts.review_modeling_iris import fixed_views
from workflow.domains.modeling_studio import (
    auricle_fold,
    auricle_section,
    concha_fit,
    depth_contours,
    facial_detail,
    geometry,
    head_sheet,
    surface,
    tragus_recess,
    trial_review,
    work_review,
)

REGIONS = ("helix", "antihelix", "tragus", "concha", "lobule", "earRoot")
MIN_PIXELS = 10


def visible(points, faces, slot, view, *, anchors=False):
    depth, mask, ids, weights = depth_contours.rasterize(points, faces, slot, view)
    xyz = np.full((*mask.shape, 3), np.inf)
    xyz[mask] = (points[ids] * weights[:, :, None]).sum(axis=1) * 1000
    xyz[:, :, 0] = abs(xyz[:, :, 0])
    start = (len(mask) - head_sheet.SIZE) // 2
    crop = slice(start, start + head_sheet.SIZE)
    frame = depth[crop], mask[crop], xyz[crop]
    if not anchors:
        return frame
    indices = np.zeros((*mask.shape, 3), dtype=ids.dtype)
    bary = np.zeros((*mask.shape, 3))
    indices[mask], bary[mask] = ids, weights
    return *frame, indices[crop], bary[crop]


def region_error(before, after, ref, valid, key):
    """고정 타원체는 구조 위치의 근사치다. 가림으로 사라진 화소는 별도로 센다."""
    center, radius = facial_detail.PATCHES[key]

    def area(frame):
        return (np.sum(((frame[2] - center) / radius) ** 2, axis=2) < 1) & valid

    a, b = area(before), area(after)
    common = a & b
    result = dict(
        count=int(common.sum()),
        lost=int((a & ~b).sum()),
        gained=int((~a & b).sum()),
        before=None,
        after=None,
    )
    if result["count"] >= MIN_PIXELS:
        bias = np.median((before[0] - ref)[common])
        for label, frame in (("before", before), ("after", after)):
            result[label] = float(np.mean(abs((frame[0] - ref)[common] - bias)))
    return result


SOURCES = {
    tool.SOURCE: tool.DIGEST
    for tool in (auricle_fold, auricle_section, tragus_recess, concha_fit)
}


def run(root, key, previous=auricle_fold.SOURCE, *, one_side=False, compare=None):
    """기존 폭 보정은 Y·Z 고정을 유지한다. 단면 조형은 같은 위상과 외피 밖 정점 불변을 검사한다."""
    entries = work_review.entries(root)
    base = entries[previous]
    candidate = entries[key]
    views = fixed_views(root, base)
    if (
        views != fixed_views(root, candidate)
        or base[work_review.MODEL]["sha256"] != SOURCES[previous]
    ):
        raise ValueError("귀 조형 기준과 카메라를 확인하세요.")

    def skin(item):
        raw = work_review.read_asset(root, item, work_review.MODEL)
        return surface.read_part(geometry.parse_binary_model(raw, readonly=True), 0)[
            2:4
        ]

    p, f = skin(base)
    if compare is not None:
        other = entries[compare]
        prior, prior_faces = skin(other)
        if (
            views != fixed_views(root, other)
            or prior.shape != p.shape
            or not np.array_equal(prior_faces, f)
        ):
            raise ValueError("비교본의 카메라와 위상이 다릅니다.")
    q, g = skin(candidate)
    if p.shape != q.shape or not np.array_equal(f, g):
        raise ValueError("같은 위상의 두상이 필요합니다.")
    if previous == auricle_fold.SOURCE and not np.array_equal(p[:, 1:], q[:, 1:]):
        raise ValueError("같은 위상과 높이·깊이 좌표가 필요합니다.")
    start = facial_detail.lash.SOCKET_START
    if not np.array_equal(p[start:], q[start:]):
        raise ValueError("귀 외피 밖 내부 정점이 변경됐습니다.")
    with np.load(
        root / trial_review.INPUTS / trial_review.DEPTH / head_sheet.ARCHIVE
    ) as data:
        masks = data[trial_review.MASK].astype(bool)
        depth = data[trial_review.DEPTH]
    rows = []
    side_frame = None
    tangents = None
    section = None
    rear = None
    for slot in MATCH_ORDER if one_side else range(len(views)):
        view = views[slot]
        a = visible(p, f, slot, view, anchors=True)
        b = visible(q, f, slot, view, anchors=slot == SIDE_SLOT)
        if slot == SIDE_SLOT:
            side_frame = b
            b = b[:3]
        projected = depth_contours.project(q, slot, view)
        projected[:, 1] -= (depth_contours.FRAME_IMAGE_SHAPE[0] - head_sheet.SIZE) // 2
        prior_projection = None
        if compare is not None:
            prior_projection = depth_contours.project(prior, slot, view)
            prior_projection[:, 1] -= (
                depth_contours.FRAME_IMAGE_SHAPE[0] - head_sheet.SIZE
            ) // 2
        outline = None
        posterior = None
        if slot == SIDE_SLOT:
            earlier = visible(prior, f, slot, view) if compare is not None else a
            posterior = {"before": side_posterior(earlier), "after": side_posterior(b)}
        if slot == 0:
            earlier = visible(prior, f, slot, view) if compare is not None else a
            outline = {
                "before": front_outline(earlier[1], masks[slot]),
                "after": front_outline(b[1], masks[slot]),
            }
        valid = binary_erosion(a[1] & b[1] & masks[slot], iterations=2)
        scale, offset = depth_contours.fit_relative_depth(
            depth[slot], a[0], valid & (abs(a[0] - b[0]) < 0.001)
        )
        ref = depth[slot] * scale + offset
        if slot == ear_section_trace.REAR_SLOT and side_frame is not None:
            earlier = visible(prior, f, slot, view) if compare is not None else a
            rear = dict(
                before=ear_section_trace.rear_width(earlier),
                after=ear_section_trace.rear_width(b),
            )
            tangents = tangent_rows(q, f, views, {SIDE_SLOT: side_frame, slot: b})
            section = ear_section_trace.trace(side_frame, projected, f, ref, valid)
            side_frame = None
        rows.append(
            dict(
                slot=slot,
                frontOutline=outline,
                sidePosterior=posterior,
                tracked=track(
                    a,
                    q,
                    projected,
                    f,
                    ref,
                    valid,
                    {k: facial_detail.PATCHES[k] for k in REGIONS},
                    MIN_PIXELS,
                    previous=prior_projection,
                ),
                regions={
                    name: region_error(a, b, ref, valid, name) for name in REGIONS
                },
            )
        )
    return dict(
        posteriorSection=section,
        posteriorTangents=tangents,
        posteriorChanges=compare_sections(
            posterior_sections(prior if compare is not None else p, f),
            posterior_sections(q, f),
        ),
        rearBand=rear,
        posteriorLimits=posterior_limits(views, masks),
        negativeXFoldAngles=compare_angles(
            prior if compare is not None else p,
            q,
            f,
            {k: facial_detail.PATCHES[k] for k in REGIONS},
        ),
        sourceHash=SOURCES[previous],
        comparisonHash=other[work_review.MODEL]["sha256"]
        if compare is not None
        else None,
        sha256=candidate[work_review.MODEL]["sha256"],
        views=rows,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("review")
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--previous", choices=tuple(SOURCES), default=auricle_fold.SOURCE
    )
    parser.add_argument(
        ONE_SIDE_FLAG,
        action="store_true",
        help="대칭 귀의 정면·측면·앞사선·뒤사선 순으로 검수",
    )
    parser.add_argument("--compare", help="기준본의 동일 표본으로 대조할 이전 후보 ID")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result = run(
        args.root.resolve(),
        args.review,
        args.previous,
        one_side=args.one_side,
        compare=args.compare,
    )
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
