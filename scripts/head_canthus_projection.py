"""r27.264와 복원본의 사선 내안각에서 안구 가시 한계와 피부 접합점 투영을 구별한다."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from scripts import head_corner_arc as arc
from scripts import head_corner_review as review
from scripts import head_eye_camera as camera
from scripts.head_canthus import measure
from scripts.head_corner_review import eye
from scripts.head_ear_repair import SOURCE_HASH as RESTORED_HASH
from scripts.head_socket_depth import RESTORED_EYE_HASH

SOURCE_HASH = "e9a9e3ea79d00f6fc5bfe6f6f42bbbd68bcdfc5d1acb4a5e7cdaa74027863815"
REPORT = "canthus-projection.json"
SHEET = "canthus-projection.png"
TIP_COLUMN = 102
SOCKET_HASH = "35bc55a2f742bf1006232ce721ff5c9c67242650dabe614595ddbbb504f9bff7"


def corner_bands(target, visible, index):
    """원화의 열별 개안 중점을 고정해 위아래 오차가 상쇄되지 않게 원화 px²로 집계한다."""
    if visible.shape != target.shape or target.ndim != 2:
        raise ValueError("동일한 크기의 두 눈 마스크가 필요합니다.")
    area = eye.inner_corner_area(target, index)
    valid = target.any(axis=0)
    upper = target.argmax(axis=0)
    lower = len(target) - 1 - target[::-1].argmax(axis=0)
    top = 2 * np.arange(len(target))[:, None] <= upper + lower

    def counts(region):
        return {
            "missing": float((region & target & ~visible).sum()) / eye.ZOOM**2,
            "excess": float((region & visible & ~target).sum()) / eye.ZOOM**2,
        }

    return {
        "upper": counts(area & valid & top),
        "lower": counts(area & valid & ~top),
        "pastTip": counts(area & ~valid),
    }


def mapped_tip(points, i, views, grid):
    slot, x = eye.CROPS[i]
    start = (eye.appearance.FRAME_IMAGE_SHAPE[0] - eye.head_sheet.SIZE) // 2
    pts = arc.rim(points)[:, arc.arc.BACK - 1, TIP_COLUMN]
    uv = eye.depth_contours.project(pts, slot, views[slot])[:, :2] - [
        x - eye.WIDTH // 2,
        start + eye.TOP,
    ]
    tip = (uv[np.argmin(abs(uv[:, 0] - eye.WIDTH / 2))] + 0.5) * eye.ZOOM - 0.5
    dist = ((grid - tip) ** 2).sum(2)
    y, u = np.unravel_index(dist.argmin(), dist.shape)
    if dist[y, u] > 4:
        raise ValueError("피부 접합점이 검수 창 밖에 있습니다.")
    return int(u), int(y)


def evaluate(folder, views, calibration, out):
    blob = (folder / review.MODEL).read_bytes()
    digest = sha256(blob).hexdigest()
    if (
        digest not in (SOURCE_HASH, RESTORED_HASH, RESTORED_EYE_HASH, SOCKET_HASH)
        or calibration["sourceHash"] != digest
    ):
        raise ValueError(
            "지원되는 내안각 후보와 동일한 카메라 검수 자료가 필요합니다."
        )
    model = review.geometry.parse_binary_model(blob, readonly=True)
    posed, _ = review.face_motion_review.pose(model, np.zeros(8))
    parts = [posed[j] for j in eye.PARTS]
    eyes = [(parts[0][0][:0], parts[0][1][:0]), *parts[1:3]]
    report = []
    panels = []
    for i, (slot, _) in enumerate(eye.CROPS):
        if not slot:
            continue
        control = calibration["warps"][str(slot)]
        warp, validation = camera.validated_warp(
            np.array(control["source"]),
            np.array(control["target"]),
            exclude_canthus=True,
        )
        if not validation["accepted"]:
            raise ValueError("내안각 제외 매핑 검증 실패")
        ref = eye.reference(i)
        grid, jac = camera.inverse_grid(i, ref.shape, warp)

        def mapped(items, i=i, grid=grid):
            raw = eye.visible_parts(items, i, views)
            return cv2.remap(
                raw.astype(np.float32), grid, None, cv2.INTER_NEAREST, borderValue=-1
            )

        labels = mapped(parts)
        actual = np.isin(labels, eye.PARTS[1:3])
        globe = mapped(eyes) > 0
        tip = mapped_tip(parts[0][0], i, views, grid)
        normal_x = ref.shape[1] - 1 - tip[0] if i % 2 else tip[0]
        rgb = np.zeros((*ref.shape, 3), np.uint8)
        rgb[actual & ref] = review.MATCH
        rgb[actual & ~ref] = review.EXTRA
        rgb[ref & ~actual] = review.MISSING
        rgb[ref & ~globe] = review.UNREACHABLE
        panel = Image.fromarray(rgb)
        draw = ImageDraw.Draw(panel)
        draw.ellipse(
            (tip[0] - 5, tip[1] - 5, tip[0] + 5, tip[1] + 5),
            outline=(255, 225, 30),
            width=2,
        )
        panels.append(panel.crop((0, 32, ref.shape[1], 212)))
        report.append(
            {
                "sourceHash": digest,
                "slot": slot,
                "index": i,
                "mapping": validation,
                "minJacobian": float(jac.min()),
                "target": measure(ref, i).tolist(),
                "visible": measure(actual, i).tolist(),
                "bare": measure(mapped(parts[:3]) > 0, i).tolist(),
                "skinTip": [normal_x / eye.ZOOM, tip[1] / eye.ZOOM],
                "bandsPx2": corner_bands(ref, actual, i),
                "samples": review.losses(labels, ref, globe, i),
            }
        )
    Image.fromarray(np.vstack([np.hstack(panels[:2]), np.hstack(panels[2:])])).save(
        out / SHEET
    )
    (out / REPORT).write_text(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "source", "candidate", "calibration", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    evaluate(
        args.candidate,
        review.ear.inputs(args.root, args.source)[0],
        json.loads(args.calibration.read_text()),
        args.out,
    )
