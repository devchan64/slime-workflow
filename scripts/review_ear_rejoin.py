"""r27.136 절개선에 귀를 재접합하고 측면과 후면을 검증한다. 번호가 있을 때만 검수본으로 등록한다."""

import argparse
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts import ear_rear_contours as rear
from scripts import ear_rejoin, review_ear_root
from scripts.ear_section_trace import rising_edge
from scripts.review_ear_landmarks import (
    CENTERS,
    CROP_HALF,
    CROP_TOP,
    SIDE_POSTERIOR,
    SIDE_SLOT,
)
from workflow.domains.modeling_studio import (
    ear_cut,
    geometry,
    lip_profile,
    replay_review,
    section_review,
    surface,
    topology,
)
from workflow.domains.modeling_studio import trial_review as trial
from workflow.domains.modeling_studio import work_review as work

OPENED = "ear-cut-r27.136"
NAME = "rear-rejoin"
RIDGE_NAME = "rear-ridge"
RIDGE_SOURCE = "rear-rejoin-r27.137"
FOLD_FLAG = "--fold"
FOLD_NAME = "rear-fold"
FOLD_SOURCE = "rear-ridge-r27.138"
FOLD_PARAMS = {"shift_mm": 0.5, "relief_mm": 3.0, "outer_mm": 0.5}
RIDGE_FLAG = "--ridge"
RIDGE_PARAMS = {"shift_mm": 1.5, "relief_mm": 3.5}
PANEL = "posterior.png"
REGISTER = "--review-revision"
MINIMUM_IOU = 0.96
PARAMETERS = {"strength": 1.05, "shift_mm": -1.5, "gain": 0.15}


def side_offsets(points, faces, views):
    depth, mask, *_ = rear.dc.rasterize(points, faces, SIDE_SLOT, views[SIDE_SLOT])
    center = CENTERS[SIDE_SLOT]
    errors = []
    for y, x in SIDE_POSTERIOR:
        band = np.s_[rear.OFFSET + CROP_TOP + y, center - CROP_HALF : center]
        edge = rising_edge(depth[band], mask[band])
        if edge is None:
            raise ValueError("측면 이륜 후연이 누락되었습니다.")
        errors.append(int(edge[0] - x))
    return errors


def panel(rgb, mask, fields):
    crop = np.s_[138:282, 39:147]
    tiles = [rgb[crop]]
    for values in fields:
        valid = np.isfinite(values) & mask
        image = np.full((*mask.shape, 3), [17, 24, 34], np.uint8)
        image[valid] = [40, 57, 74]
        for step, color in ((rear.STEP_MM, [125, 211, 239]), (10, [255, 193, 70])):
            image[rear.dc.contour_lines(np.nan_to_num(values), valid, step)] = color
        tiles.append(image[crop])
    png = io.BytesIO()
    Image.fromarray(np.hstack(tiles)).resize(
        (1296, 432), Image.Resampling.NEAREST
    ).save(png, format="PNG")
    return png.getvalue()


def validate(data, blob):
    points, faces = surface.read_part(
        geometry.parse_binary_model(blob, readonly=True), 0
    )[2:4]
    fixed = np.ones(len(points), bool)
    fixed[np.flatnonzero(data[-1])] = False
    if not np.array_equal(faces, data[3]) or not np.array_equal(
        points[fixed], data[2][fixed]
    ):
        raise ValueError("귀 외부 또는 절개선이 바뀌었습니다.")
    symmetry = section_review.symmetry(
        points, faces, surface.REFLECTION, surface.PAIR_TOLERANCE
    )
    if any(
        symmetry[key]
        for key in (
            "unmatchedVertices",
            "uncheckedFaces",
            "missingReflectedFaces",
            "reversedFaces",
            "otherFaces",
        )
    ):
        raise ValueError("좌우 대칭이 맞지 않습니다.")
    old = surface.face_vectors(data[2], faces)
    new = surface.face_vectors(points, faces)
    if (
        np.any((old * new).sum(1) <= 0)
        or topology.self_intersections(points, faces)["count"]
    ):
        raise ValueError("면 뒤집힘 또는 자기 교차가 발생했습니다.")
    return points, faces


def run(root, revision=None, *, ridge=False, fold=False):
    if revision is not None and not trial.REVISION.fullmatch(revision):
        raise ValueError("검수 번호를 확인하세요.")
    inputs = root / trial.INPUTS
    hashes = replay_review._fingerprints(inputs)
    entries = work.entries(root)
    source = work.read_asset(root, entries[ear_cut.SOURCE], work.MODEL)
    data = ear_rejoin.join(source, work.read_asset(root, entries[OPENED], work.MODEL))
    views = json.loads((inputs / trial.VIEWS).read_text())
    with np.load(inputs / trial.DEPTH / trial.head_sheet.ARCHIVE) as sheet:
        rgb = sheet[trial.RGB][rear.REAR]
        mask = sheet[trial.MASK][rear.REAR].astype(bool)
        relative = sheet[review_ear_root.DEPTH][rear.REAR]
    p, f = data[1][2:4]
    base = rear.render(p, f, views)
    target, roi = rear.calibrate(base, mask, relative)
    if ridge and fold:
        raise ValueError("보정 단계는 하나만 지정하세요.")
    name = FOLD_NAME if fold else RIDGE_NAME if ridge else NAME
    params = FOLD_PARAMS if fold else RIDGE_PARAMS if ridge else PARAMETERS
    if ridge or fold:
        source = work.read_asset(
            root, entries[FOLD_SOURCE if fold else RIDGE_SOURCE], work.MODEL
        )
        fitted, prior_faces = surface.read_part(
            geometry.parse_binary_model(source, readonly=True), 0
        )[2:4]
        if not np.array_equal(prior_faces, data[3]):
            raise ValueError("재접합 원본의 면 구성이 달라졌습니다.")
        adjust = rear.refine_fold if fold else rear.shape_ridge
        candidate = adjust(fitted, np.flatnonzero(data[-1]), **params)
    else:
        guides = review_ear_root.measure(root, OPENED, strip=True)
        fitted = ear_rejoin.fit(
            data,
            guides["stripGrid"][1],
            PARAMETERS["strength"],
            sections=guides["sections"],
        )
        candidate = rear.adjust(
            fitted,
            np.flatnonzero(data[-1]),
            views,
            target,
            PARAMETERS["shift_mm"],
            PARAMETERS["gain"],
        )
    blob = ear_rejoin.encode(data, candidate)
    points, faces = validate(data, blob)
    before = rear.render(fitted, faces, views)
    after = rear.render(points, faces, views)
    scores, png = trial.compare(blob, inputs)
    initial, _ = trial.compare(source, inputs)
    offsets = [
        side_offsets(v, g, views) for v, g in ((p, f), (fitted, faces), (points, faces))
    ]
    report = {
        "inputs": hashes,
        "parameters": params,
        "source": hashlib.sha256(source).hexdigest(),
        "opened": ear_rejoin.CUT_HASH,
        "candidate": hashlib.sha256(blob).hexdigest(),
        "sideOffsetsPx": offsets,
        "rear": rear.compare(target, roi, before, after),
        "iou": scores,
        "originalIoU": initial,
        "deltaIoU": (np.array(scores) - initial).tolist(),
        "meanIoU": float(np.mean(scores)),
        "selfHits": 0,
    }
    if ridge or fold:
        if fold:
            report.update(
                deformation=lip_profile.deformation_report(fitted, points, faces)
            )
        centers = [
            rear.ridge_center_error(target, roi, field) for field in (before, after)
        ]
        report.update(ridgeCenterMaePx=centers)
        if centers[1] >= centers[0]:
            raise ValueError("후면 돌출부 중심 오차가 감소하지 않았습니다.")
    if hashes != replay_review._fingerprints(inputs):
        raise ValueError("검수 도중 원화 입력이 변경됐습니다.")
    if revision is None:
        return report
    if (
        report["meanIoU"] < MINIMUM_IOU
        or np.abs(offsets[-1]).sum() > np.abs(offsets[1]).sum()
        or report["rear"]["after"]["levelMae"] >= report["rear"]["before"]["levelMae"]
    ):
        raise ValueError("측면 또는 후면 검수 기준에 미달했습니다.")
    folder = root / (trial.GROUP + revision) / name
    key = f"{name}-{revision}"
    label = (
        "귀 후면 골과 바깥 경사"
        if fold
        else "귀 후면 돌출부"
        if ridge
        else "귀 재접합 · 측면과 후면 등고선"
    )
    entry = {
        "label": f"{label} · {revision}",
        "meanIoU": report["meanIoU"],
        work.MODEL: trial.store_file(root, folder / ear_cut.MODEL_FILE, blob),
        work.COMPARISON: trial.store_file(root, folder / ear_cut.COMPARISON_FILE, png),
        work.EAR_VOLUME: trial.store_file(
            root, folder / PANEL, panel(rgb, mask, (target, before, after))
        ),
    }
    trial.store_file(
        root,
        folder / trial.REPORT,
        json.dumps(report, allow_nan=False, sort_keys=True).encode(),
    )
    work.register(root, {key: entry})
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument(REGISTER)
    stage = parser.add_mutually_exclusive_group()
    stage.add_argument(FOLD_FLAG, action="store_true")
    stage.add_argument(RIDGE_FLAG, action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            run(
                args.root.resolve(),
                args.review_revision,
                ridge=args.ridge,
                fold=args.fold,
            ),
            indent=2,
        )
    )
