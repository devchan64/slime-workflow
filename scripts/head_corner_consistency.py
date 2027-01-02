"""동일한 사선 렌더를 기준본 고정 맵과 각 모델별 독립 맵으로 교차 검수한다."""

from hashlib import sha256

import cv2
import numpy as np

from scripts import head_eye_camera as camera
from scripts.head_canthus_projection import RESTORED_HASH, corner_bands, eye, review

BASE_FOLDER = "comparison-r27.265"


def direction(before, after):
    """정합 방식별 부호가 바뀌거나 한쪽만 동률인 경우를 구분한다."""
    delta = np.asarray(after, float) - np.asarray(before, float)
    if delta.shape != (2,) or not np.isfinite(delta).all():
        raise ValueError("고정 및 독립 정합 점수가 필요합니다.")
    return {
        "fixedDeltaPp": float(delta[0] * 100),
        "independentDeltaPp": float(delta[1] * 100),
        "opposite": bool(delta[0] * delta[1] < 0),
        "sameDirection": bool(np.sign(delta[0]) == np.sign(delta[1])),
        "bothImproved": bool((delta > 0).all()),
    }


def neutral(blob):
    model = review.geometry.parse_binary_model(blob, readonly=True)
    return review.face_motion_review.pose(model, np.zeros(8))[0]


def fit(parts, views, slot, indices, target):
    head = camera.blink.fresh.render(parts, views, slot) > 0
    openings = [eye.exposure(parts[:3], i, views) for i in indices]
    source = camera.controls(head, openings, indices)
    warp, validation = camera.validated_warp(source, target, exclude_canthus=True)
    if not validation["accepted"]:
        raise ValueError("내안각 제외 정합 검증에 실패했습니다.")
    return warp


def mapped_score(mask, ref, index, grid):
    coords, jac = grid
    actual = cv2.remap(mask.astype(np.uint8), coords, None, cv2.INTER_NEAREST) > 0
    return {
        "iou": eye.inner_corner_iou(actual, ref, index),
        "bandsPx2": corner_bands(ref, actual, index),
        "minJacobian": float(jac.min()),
    }


def compare(root, views, before, after):
    """시점별로 두상의 외곽과 맨눈 경계로 정합한다. 정면은 기존 무왜곡 검사에서 다룬다."""
    baseline = (root / BASE_FOLDER / review.MODEL).read_bytes()
    if sha256(baseline).hexdigest() != RESTORED_HASH:
        raise ValueError("r27.265 고정 정합 기준을 확인하세요.")
    trial = camera.liner.ear.review.trial
    with np.load(root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE) as data:
        masks = data[trial.MASK].astype(bool)
    blobs = (baseline, before, after)
    parts = {blob: neutral(blob) for blob in dict.fromkeys(blobs)}
    rows = []
    for slot in camera.SLOTS:
        indices = [i for i, (s, _) in enumerate(eye.CROPS) if s == slot]
        target = camera.controls(
            masks[slot], [eye.reference(i) for i in indices], indices
        )
        warps = {b: fit(p, views, slot, indices, target) for b, p in parts.items()}
        for i in indices:
            ref = eye.reference(i)
            grids = {b: camera.inverse_grid(i, ref.shape, w) for b, w in warps.items()}
            samples = []
            for b in (before, after):
                mask = eye.exposure([parts[b][j] for j in eye.PARTS], i, views)
                samples.append(
                    [mapped_score(mask, ref, i, grids[k]) for k in (baseline, b)]
                )
            change = direction(*[[s["iou"] for s in pair] for pair in samples])
            rows.append(
                {
                    "index": i,
                    "slot": slot,
                    "before": samples[0],
                    "after": samples[1],
                    **change,
                }
            )
    return {
        "hashes": [sha256(b).hexdigest() for b in blobs],
        "order": ["fixed", "independent"],
        "eyes": rows,
    }
