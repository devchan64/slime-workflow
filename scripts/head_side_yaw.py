"""r27.1의 측면 카메라 민감도 검사. 등록된 카메라 및 메시를 변경하지 않는다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import binary_erosion

from scripts import head_mapped_ear as ear

ANTIHELIX = "antihelix"
SIDE = ear.review.SIDE
YAW = "yaw"
OFFSETS = tuple(i / 4 for i in range(-20, 21))
SIDE_MASK = f"{ear.cut.MASK_KEY}{SIDE}"
SIDE_DEPTH = f"{ear.DEPTH_KEY}{SIDE}"
# r27.1 정합 좌표. 가림 경계와 귀를 제외하고 다른 부위에서 각도에 대한 반응을 확인한다.
REGIONS = {
    "forehead": (240, 350, 80, 155),
    "orbit": (240, 350, 155, 204),
    "nose": (310, 380, 200, 250),
    "jaw": (215, 340, 267, 334),
    "occiput": (40, 120, 95, 260),
}


def fixed_regions(mask, regions=REGIONS):
    inner = binary_erosion(mask, iterations=4)
    selections = {}
    for name, (left, right, top, bottom) in regions.items():
        selection = np.zeros_like(inner)
        selection[top:bottom, left:right] = inner[top:bottom, left:right]
        if selection.sum() < 50:
            raise ValueError(f"{name} 공통 측정 면적이 부족합니다.")
        selections[name] = selection
    return selections


def correlations(reference, actual, regions):
    scores = {}
    for name, mask in regions.items():
        a, b = reference[mask], actual[mask]
        if (
            not np.isfinite(a).all()
            or not np.isfinite(b).all()
            or min(a.std(), b.std()) <= 1e-10
        ):
            raise ValueError(f"{name} 깊이 변화가 부족합니다.")
        scores[name] = float(np.corrcoef(a, b)[0, 1])
    return scores


def spacing_errors(samples):
    """같은 높이의 두 능선 간격에서 원화 간격을 뺀다. 누락 행은 추정하지 않는다."""
    outer = {row["row"]: row for row in samples[ear.HELIX]}
    errors = {}
    for inner in samples[ANTIHELIX]:
        y = inner["row"]
        if y not in outer:
            continue
        a, b = outer[y]["positions"][0], inner["positions"][0]
        expected = inner["reference"] - outer[y]["reference"]
        errors[y] = None if a is None or b is None else b - a - expected
    return errors


def probe(root, source):
    views, archive, _ = ear.inputs(root, source)
    model = ear.geometry.parse_binary_model(
        (source / ear.stage.MODEL).read_bytes(), readonly=True
    )
    points, faces = ear.surface.read_part(model, 0)[2:4]
    aligned = ear.cut.aligned_views(views)
    with np.load(archive) as data:
        target, ref = data[SIDE_MASK], data[SIDE_DEPTH]
    renders = []
    for offset in OFFSETS:
        trial = list(aligned)
        trial[SIDE] = dict(aligned[SIDE], yaw=aligned[SIDE][YAW] + offset)
        renders.append(ear.render(points, faces, trial, SIDE))
    common = np.logical_and.reduce([target, *[mask for _, mask in renders]])
    regions = fixed_regions(common)
    reference = ear.review.relief(ref, common)
    results = []
    for offset, (depth, mask) in zip(OFFSETS, renders, strict=True):
        scores = correlations(reference, ear.review.relief(depth, common), regions)
        samples = {}
        errors = ear.ridge_errors((ref, depth), common, samples=samples)
        errors.update(ear.ridge_errors((ref.T, depth.T), common.T, ear.UPPER_SECTIONS))
        results.append(
            {
                "offsetDegrees": offset,
                "silhouetteIoU": float((target & mask).sum() / (target | mask).sum()),
                "regions": scores,
                "ridgeSpacingDeltaPx": spacing_errors(samples),
                "meanCorrelation": float(np.mean(list(scores.values()))),
                "ridgeErrorPx": {name: value[0] for name, value in errors.items()},
                "depthCorrelation": correlations(ref, depth, regions),
            }
        )
    return {
        "source": source.name,
        "baseYaw": aligned[SIDE][YAW],
        "samplePixels": {k: int(v.sum()) for k, v in regions.items()},
        "trials": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("source", type=Path)
    print(json.dumps(probe(**vars(parser.parse_args())), indent=2, allow_nan=False))
