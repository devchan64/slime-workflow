"""원화·단색·실제 메시 등고선·채색을 같은 카메라로 나열하고 귀 판정 누락을 확인한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.ear_rear_contours import OFFSET
from scripts.review_ear_landmarks import CENTERS, CROP_HALF, CROP_TOP
from scripts.review_jaw_depth import DEPTH_HASH, MESH
from workflow.domains.modeling_studio import depth_contours as dc
from workflow.domains.modeling_studio import ear_assessment as ear
from workflow.domains.modeling_studio import trial_review as trial
from workflow.domains.modeling_studio import work_review as work

ORDER = {0: 82, 2: CENTERS[2], 1: CENTERS[1], 3: CENTERS[3], 4: 331}
SHEET = "ear-evidence.png"
REPORT = "ear-evidence.json"
INTERVAL = 3


def run(root, key, out, judgement, candidate=None):
    item = work.entries(root)[key]
    blob = candidate.read_bytes() if candidate else work.read_asset(root, item, work.MODEL)
    digest = hashlib.sha256(blob).hexdigest()
    if judgement and judgement.get("sourceHash") != digest:
        raise ValueError("판정과 모델 해시가 다릅니다.")
    evidence = judgement.get(ear.FIELD, {})
    result = ear.assess(evidence)
    inputs = root / trial.INPUTS
    views = json.loads((inputs / trial.VIEWS).read_text())
    archive = inputs / trial.DEPTH / trial.head_sheet.ARCHIVE
    if hashlib.sha256(archive.read_bytes()).hexdigest() != DEPTH_HASH or [
        v[trial.SLOT] for v in views
    ] != list(range(8)):
        raise ValueError("원화와 카메라를 확인하세요.")
    p, f, _ = trial.assembled(blob)
    scores, png = trial.compare(blob, inputs)
    import io

    image = np.asarray(Image.open(io.BytesIO(png)))
    size = trial.head_sheet.SIZE
    rows = []
    for slot, center in ORDER.items():
        d, m, *_ = dc.rasterize(p, f, slot, views[slot])
        crop = np.s_[OFFSET : OFFSET + size]
        panel = np.full((size, size, 3), 22, np.uint8)
        panel[m[crop]] = 52
        panel[dc.contour_lines(d[crop], m[crop], INTERVAL)] = MESH
        row = image[slot * size : (slot + 1) * size]
        tiles = np.split(row, 3, axis=1)
        tiles.insert(2, panel)
        rows.append(
            np.hstack(
                [
                    tile[
                        CROP_TOP : CROP_TOP + 160,
                        center - CROP_HALF : center + CROP_HALF,
                    ]
                    for tile in tiles
                ]
            )
        )
    out.mkdir(exist_ok=False)
    Image.fromarray(np.vstack(rows)).save(out / SHEET)
    (out / REPORT).write_text(
        json.dumps(
            {
                "sourceHash": digest,
                "views": [views[i] for i in ORDER],
                "intervalMm": INTERVAL,
                "iou": scores,
                ear.FIELD: evidence,
                "assessment": result,
            },
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("key")
    parser.add_argument("out", type=Path)
    parser.add_argument("--judgement", type=Path)
    parser.add_argument("--candidate", type=Path)
    args = parser.parse_args()
    run(
        args.root.resolve(),
        args.key,
        args.out,
        json.loads(args.judgement.read_text()) if args.judgement else {},
        args.candidate,
    )
