"""측면 가시 삼각형과 보간 계수를 재사용해 높이별 귀 조형 강도를 예비 선별한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_erosion

from scripts.head_mapped_ear import (
    DEPTH_KEY,
    MIN_FACE_COSINE,
    SIDE_ZONES,
    apply_profile,
    check_shell,
    compare,
    cut,
    geometry,
    inputs,
    move,
    refine_ear,
    render,
    review,
    stage,
    surface,
    unit_normals,
)


def search(root, source, count, subdivide=False):
    """가림 변화는 근사하지 않으므로 최종 결과는 head_mapped_ear에서 다시 검사한다."""
    views, archive, _ = inputs(root, source)
    aligned = cut.aligned_views(views)
    model = geometry.parse_binary_model(
        (source / stage.MODEL).read_bytes(), readonly=True
    )
    p, f = surface.read_part(model, 0)[2:4]
    check_shell(p, f)
    if subdivide:
        p, f = refine_ear(p, f, aligned)
    with np.load(archive) as archive_data:
        depth = archive_data[f"{DEPTH_KEY}{review.SIDE}"]
        mask = archive_data[f"{cut.MASK_KEY}{review.SIDE}"]
    d, m = render(p, f, aligned, review.SIDE)
    common = m & mask
    o, a = review.camera(review.SIDE, aligned)
    s = p * 1000 @ a.T + o
    idx, weights = review.visible_triangle_samples(s, f)
    base = move(p, f, aligned, depth, mask, 1.0, True) - p
    win = np.s_[:414, :414]
    ref = depth[win]
    area = common[win]
    inner = binary_erosion(area, iterations=2)
    bands = []
    for line in SIDE_ZONES.values():
        band = Image.new("L", (414, 414))
        ImageDraw.Draw(band).line(line, fill=1, width=7, joint="curve")
        bands.append(inner & np.asarray(band, dtype=bool)[win])

    def relief(z):
        return review.relief(z, area)

    b = d[win]
    target = relief(ref) * np.std(relief(b)[inner]) / np.std(relief(ref)[inner])

    def distances(z):
        e = abs(target - relief(z))
        return np.array([e[sel].mean() for sel in bands])

    initial = distances(b)
    start = np.array(compare(ref, b, area))
    rng = np.random.default_rng(166)
    accepted = []
    tri = f[idx[win]]
    faces = f[(base[f, 0] != 0).any(1)]
    orig = unit_normals(p, faces)
    for i in range(count):
        factors = rng.uniform(0, 0.45 if subdivide else 0.95, 5)
        trial = apply_profile(p, p + base, aligned, factors)
        off = trial[:, 0] - p[:, 0]
        if (orig * unit_normals(trial, faces)).sum(1).min() < MIN_FACE_COSINE:
            continue
        z = b + (off[tri] * weights[win]).sum(2) * a[2, 0] * 1000
        diff = initial - distances(z)
        if min(diff) < 0:
            continue
        metrics = np.array(compare(ref, z, area))
        if ((start - metrics) * [1, -1] >= 0).all():
            accepted.append(
                (
                    float(diff.sum() + 0.3 * (start - metrics)[1, 0]),
                    factors.tolist(),
                    metrics.tolist(),
                )
            )
    return {
        "tested": count,
        "accepted": len(accepted),
        "top": sorted(accepted, reverse=True)[:5],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("--subdivide", action="store_true")
    parser.add_argument("--count", type=int, default=500)
    print(json.dumps(search(**vars(parser.parse_args())), indent=2))
