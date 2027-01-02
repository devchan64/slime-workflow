"""고정 카메라에서 윗눈꺼풀·아이라인과 아래 눈꺼풀의 높이 오차를 분리한다."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from scripts import head_liner_fit as liner
from scripts import head_material_review as material
from workflow.domains.modeling_studio import eye_opening as eye
from workflow.domains.modeling_studio import face_motion_review

REPORT = "liner-alignment.json"
SHEET = "liner-alignment.png"


def bands(opening, line):
    """두 마스크의 수직 경계. 선이 없는 열은 비교에서 빠지도록 유효 여부를 반환한다."""
    return (
        opening.any(0) & line.any(0),
        line.argmax(0),
        len(line) - 1 - line[::-1].argmax(0),
        opening.argmax(0),
        len(opening) - 1 - opening[::-1].argmax(0),
    )


def shift_test(reference, actual, shift):
    """상단 오차만큼 두 마스크를 함께 평행 이동한 진단값이다. 점수와 카메라에는 반영하지 않는다."""

    def iou(a, b):
        return float((a & b).sum() / (a | b).sum())

    result = []
    for target, mask in zip(reference, actual, strict=True):
        shifted = np.zeros_like(mask)
        if shift >= 0:
            shifted[shift:] = mask[: max(0, len(mask) - shift)]
        else:
            shifted[:shift] = mask[-shift:]
        result.append({"fixed": iou(target, mask), "translated": iou(target, shifted)})
    return {"dyPx": shift / eye.ZOOM, "opening": result[0], "liner": result[1]}


def measure(reference, actual):
    ref, top, bottom, upper, lower = bands(*reference)
    seen, a, b, u, l = bands(*actual)
    if not ref.any() or not (seen & ref).any():
        raise ValueError("공통 눈꺼풀 구간이 없습니다.")
    keep = ref & seen

    def median(delta):
        return float(np.median(delta[keep]) / eye.ZOOM)

    shift = round(-median(u - upper) * eye.ZOOM)
    return {
        "diagnostic": shift_test(reference, actual, shift),
        "coverage": float(keep.sum() / ref.sum()),
        "linerTopPx": median(a - top),
        "linerBottomPx": median(b - bottom),
        "linerWidthPx": median((b - a) - (bottom - top)),
        "upperLidPx": median(u - upper),
        "lowerLidPx": median(l - lower),
        "openingHeightPx": median((l - u) - (lower - upper)),
    }


def roll_check(mask, reference, near_x, far_x, dy):
    """가까운 눈을 고정한 채 먼 눈의 높이를 맞추는 회전이 두상 외곽도 개선하는지 확인한다."""
    pivot = (near_x, eye.TOP + eye.HEIGHT // 2)
    angle = float(np.degrees(np.arcsin(dy / (near_x - far_x))))
    transform = cv2.getRotationMatrix2D(pivot, angle, 1)
    rotated = (
        cv2.warpAffine(
            mask.astype(np.uint8), transform, mask.shape[::-1], flags=cv2.INTER_NEAREST
        )
        > 0
    )

    def overlap(a):
        return float((a & reference).sum() / (a | reference).sum())

    return {"angleDeg": angle, "fixed": overlap(mask), "rotated": overlap(rotated)}


def inspect_roll(root, model, views, rows):
    trial = material.blink.ear.review.trial
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        masks = archive[trial.MASK].astype(bool)
    mesh = material.assemble(model)
    for slot in material.SLOTS[1:]:
        # 앞 사선의 먼 눈은 투영된 원화 개방 폭이 짧다.
        pair = [i for i, row in enumerate(rows) if row["slot"] == slot]
        far, near = sorted(pair, key=lambda i: eye.reference(i).any(0).sum())
        gray = material.render(mesh, views, slot)[0]
        rows[far]["rollDiagnostic"] = roll_check(
            gray[:, :, 0] > 0,
            masks[slot],
            rows[near]["centerX"],
            rows[far]["centerX"],
            rows[far]["diagnostic"]["dyPx"],
        )


def panel(ref, actual):
    image = np.zeros((*ref[0].shape, 3), np.uint8)
    image[actual[0]] = (60, 80, 96)
    image[actual[1]] = (50, 175, 208)
    for mask, color in zip(ref, [(255, 185, 63), (255, 110, 65)], strict=True):
        edge = mask & ~(
            np.roll(mask, 1, 0)
            & np.roll(mask, -1, 0)
            & np.roll(mask, 1, 1)
            & np.roll(mask, -1, 1)
        )
        image[edge] = color
    return image


def run(root, source, folder, out):
    views = liner.ear.inputs(root, source)[0]
    model = liner.geometry.parse_binary_model(
        (folder / liner.MODEL).read_bytes(), readonly=True
    )
    posed, _ = face_motion_review.pose(model, np.zeros(8))
    parts = [posed[i] for i in eye.PARTS]
    rows = []
    images = []
    for i, (slot, x) in enumerate(eye.CROPS):
        labels = eye.visible_parts(parts, i, views)
        actual = np.isin(labels, eye.PARTS[1:3]), np.isin(labels, liner.LASH_PARTS)
        ref = eye.reference(i), liner.target(i)
        rows.append({"slot": slot, "centerX": x, **measure(ref, actual)})
        images.append(panel(ref, actual))
    inspect_roll(root, model, views, rows)
    out.mkdir()
    (out / REPORT).write_text(json.dumps(rows, indent=2))
    Image.fromarray(
        np.vstack([np.hstack(images[i : i + 2]) for i in range(0, len(images), 2)])
    ).save(out / SHEET)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "folder", "out"):
        parser.add_argument(key, type=Path)
    run(**vars(parser.parse_args()))
