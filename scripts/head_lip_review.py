"""입술의 정면·양 사선을 원화와 비교하고 측면 외곽과 치아 노출을 별도로 확인한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts import head_material_review as material
from scripts import head_reference_muzzle as muzzle
from scripts.head_lower_lip import MODEL, geometry

SHEET = "lip-volume.png"
REPORT = "lip-volume.json"
WIDTH = 100
HEIGHT = 40
TOP = 264
ZOOM = muzzle.ZOOM


def run(root, camera, before, after, out):
    trial = material.blink.ear.review.trial
    views = material.blink.ear.inputs(root, camera)[0]
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        refs = archive[trial.RGB]
        masks = archive[trial.MASK].astype(bool)
    chart = []
    for slot, x in muzzle.MOUTH_CROPS:
        crop = refs[slot, TOP : TOP + HEIGHT, x - WIDTH // 2 : x + WIDTH // 2]
        chart.append(
            [np.asarray(Image.fromarray(crop).resize((WIDTH * ZOOM, HEIGHT * ZOOM)))]
        )
    reports = []
    for folder in (before, after):
        data = (folder / MODEL).read_bytes()
        mesh = material.assemble(geometry.parse_binary_model(data, readonly=True))
        scores = []
        chroma = []
        fill_scores = []
        fill_chroma = []
        for row, (slot, x) in zip(chart, muzzle.MOUTH_CROPS, strict=True):
            gray, tint, *_ = material.render(
                mesh, views, slot, window=(x - WIDTH // 2, TOP, ZOOM)
            )
            crop = tint[: HEIGHT * ZOOM, : WIDTH * ZOOM]
            row.extend([crop, gray[: HEIGHT * ZOOM, : WIDTH * ZOOM]])
            diff = crop.astype(float) - row[0]
            chroma.append(float(np.abs(diff[:, :, 1:] - diff[:, :, :1]).mean()))
            scores.append(float(np.abs(diff).mean()))
            _, fill, *_ = material.render(
                mesh,
                views,
                slot,
                window=(x - WIDTH // 2, TOP, ZOOM),
                light=material.FILL_LIGHT,
            )
            residual = fill[: HEIGHT * ZOOM, : WIDTH * ZOOM].astype(float) - row[0]
            fill_scores.append(float(np.abs(residual).mean()))
            fill_chroma.append(
                float(np.abs(residual[:, :, 1:] - residual[:, :, :1]).mean())
            )
        profiles = []
        for slot in (2, 6):
            gray = material.render(mesh, views, slot)[0]
            profiles.append(
                muzzle.profile_errors(masks[slot], gray[:, :, 0] > 0, slot == 2)
            )
        reports.append(
            {
                "source": folder.name,
                "rgbMae": scores,
                "redRelativeMae": chroma,
                "fillRgbMae": fill_scores,
                "fillRedRelativeMae": fill_chroma,
                "profileMaePx": profiles,
                "teeth": muzzle.tooth_exposure(data, views),
            }
        )
    Image.fromarray(np.vstack([np.hstack(row) for row in chart])).save(out / SHEET)
    (out / REPORT).write_text(json.dumps(reports, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "camera", "before", "after", "out"):
        parser.add_argument(key, type=Path)
    run(**vars(parser.parse_args()))
