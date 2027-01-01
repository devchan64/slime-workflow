"""같은 원화와 카메라로 두상 후보를 다시 렌더해 이름과 점수를 가린 비교표를 만든다."""

import argparse
import hashlib
import io
import json
from pathlib import Path
from random import SystemRandom

import numpy as np
from PIL import Image
from workflow.domains.modeling_studio import (
    head_sheet,
    trial_review as trial,
    work_review,
    replay_review,
    head_assessment,
)

KEY_FILE = "key.json"
MONO = "mono"
COLOR = "color"
IMAGE_FILE = "{kind}-{slot}.png"
SCORES = "iou"
VIEW_COUNT = trial.VIEW_COUNT


def panels(blob, inputs):
    scores, sheet = trial.compare(blob, inputs)
    size = head_sheet.SIZE
    pixels = np.asarray(Image.open(io.BytesIO(sheet))).reshape(
        VIEW_COUNT, size, 3, size, 3
    )
    return dict(sha256=hashlib.sha256(blob).hexdigest(), iou=scores), pixels


def blinded_rows(images, order):
    """무채색과 채색에 동일한 순서를 적용하고 원화는 첫 열에 둔다."""
    if sorted(order) != list(range(len(images))) or len(images) < 2:
        raise ValueError("기준본과 모든 후보가 한 번씩 필요합니다.")
    reference = images[0][:, :, 0]
    if any(not np.array_equal(reference, item[:, :, 0]) for item in images[1:]):
        raise ValueError("원화가 서로 다릅니다.")
    for slot, original in enumerate(reference):
        for kind, index in ((MONO, 1), (COLOR, 2)):
            row = np.hstack([original] + [images[i][slot, :, index] for i in order])
            yield IMAGE_FILE.format(kind=kind, slot=slot), row


# r27.1의 고정 시점별 검수 영역. 머리 윗부분, 얼굴, 턱과 귀를 방향에 따라 나눈다.
DETAILS = {
    "crown": (0, 98, 10, 316, 97),
    "eyes": (0, 103, 132, 311, 216),
    "mouth": (0, 154, 209, 260, 307),
    "jaw": (1, 120, 250, 311, 355),
    "profile": (2, 287, 126, 375, 350),
    "helix": (3, 205, 148, 322, 277),
    "occiput": (4, 73, 224, 341, 335),
    "root": (5, 87, 154, 210, 284),
    "concha": (6, 152, 145, 315, 287),
    "oblique": (7, 47, 140, 234, 259),
}
DETAIL_FILE = "detail-{name}-{kind}.png"


def detail_panels(folder):
    """원본 열 순서와 1픽셀 단위를 유지하며 두 배로 확대한다."""
    for name, (slot, left, top, right, bottom) in DETAILS.items():
        for kind in (MONO, COLOR):
            source = folder / IMAGE_FILE.format(kind=kind, slot=slot)
            with Image.open(source) as row:
                size = head_sheet.SIZE
                if row.height != size or row.width % size or row.width < 3 * size:
                    raise ValueError("같은 폭의 원화와 두 후보 이상이 필요합니다.")
                crops = [
                    np.asarray(row.crop((x + left, top, x + right, bottom)))
                    for x in range(0, row.width, size)
                ]
            panel = Image.fromarray(np.hstack(crops))
            yield (
                DETAIL_FILE.format(name=name, kind=kind),
                panel.resize(
                    (2 * panel.width, 2 * panel.height), Image.Resampling.NEAREST
                ),
            )


def run(root, baseline, keys, output, *, details=False):
    inputs = root / trial.INPUTS
    fingerprints = replay_review._fingerprints(inputs)
    records = work_review.entries(root)
    models = [baseline.read_bytes()] + [
        work_review.read_asset(root, records[key], work_review.MODEL) for key in keys
    ]
    if len({hashlib.sha256(blob).digest() for blob in models}) != len(models):
        raise ValueError("중복 모델을 제외하세요.")
    data, images = zip(*(panels(blob, inputs) for blob in models))
    if fingerprints != replay_review._fingerprints(inputs):
        raise ValueError("렌더 중 기준 자료가 변경됐습니다.")
    for name, item in zip([baseline.name, *keys], data, strict=True):
        item.update(name=name)
        errors = [
            {str(i): 1 - value for i, value in enumerate(entry[SCORES])}
            for entry in (data[0], item)
        ]
        item.update(vsBaseline=head_assessment.compare_errors(*errors))
    order = list(range(len(images)))
    SystemRandom().shuffle(order)
    output.mkdir(parents=True, exist_ok=False)
    for filename, row in blinded_rows(images, order):
        Image.fromarray(row).save(output / filename)
    if details:
        for name, panel in detail_panels(output):
            panel.save(output / name)
    report = dict(
        inputs=fingerprints,
        views=json.loads((inputs / trial.VIEWS).read_text()),
        columns=[data[i] for i in order],
    )
    (output / KEY_FILE).write_text(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("review_ids", nargs="+")
    parser.add_argument(
        "--details", action="store_true", help="r27.1 부위별 두 배 확대 비교표 생성"
    )
    args = parser.parse_args()
    run(
        args.project.resolve(),
        args.baseline,
        args.review_ids,
        args.output,
        details=args.details,
    )
