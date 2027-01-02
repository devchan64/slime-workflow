"""r27.1 원화와 눈 밑 조형 전후를 고정 카메라와 두 조명에서 비교한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts import head_material_review as review
from scripts.ear_primary_stage import MODEL
from scripts.head_reference_eyes import ear, eye, geometry

CROPS = ((0, 132), (1, 199), (7, 214))
SHEET = "cheek-lights.png"
REPORT = "cheek-lights.json"


def contrast(image, x):
    """볼과 눈 밑의 녹색 채널 평균 차이. 양수면 눈 밑이 더 어둡다."""
    green = image[:, :, 1].astype(float)
    return float(
        green[233:247, x - 8 : x + 8].mean() - green[205:215, x - 8 : x + 8].mean()
    )


def compare(root, source, before, after, out):
    views, _, _ = ear.inputs(root, source)
    blobs = [(path / MODEL).read_bytes() for path in (before, after)]
    meshes = [
        review.assemble(geometry.parse_binary_model(blob, readonly=True))
        for blob in blobs
    ]
    sheet = np.asarray(Image.open(out / review.SHEET))
    rows = []
    scores = []
    for slot, x in CROPS:
        images = [sheet[slot * review.SIZE : (slot + 1) * review.SIZE, : review.SIZE]]
        for light in (review.KEY_LIGHT, review.FILL_LIGHT):
            images.extend(
                review.render(mesh, views, slot, light=light)[1] for mesh in meshes
            )
        rows.append(np.hstack([image[170:255, x - 52 : x + 52] for image in images]))
        scores.append(
            {"slot": slot, "contrast": [contrast(image, x) for image in images]}
        )
    result = {
        "views": scores,
        "closed": [eye.closed_exposure(blob, views) for blob in blobs],
        "opened": [eye.compare_openings(blob, views) for blob in blobs],
    }
    Image.fromarray(np.vstack(rows)).resize((1040, 510)).save(out / SHEET)
    (out / REPORT).write_text(json.dumps(result, indent=2))
    return scores


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "source", "before", "after", "out"):
        parser.add_argument(name, type=Path)
    print(compare(**vars(parser.parse_args())))
