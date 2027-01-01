"""기준본과 입술 조형 시험본의 실제 시상 단면 및 8방향 비교를 저장한다. 등록하지 않는다."""

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from workflow.domains.modeling_studio import (
    lip_profile as lips,
    shape_evidence,
    work_review,
    trial_review,
)

FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
BASE = "#f6b756"
EDIT = "#27ddd4"
TEXT = "#edf6fc"
BG = "#10202c"
SECTION_FILE = "sections.png"
REPORT_FILE = "profile.json"
COMPARE_FILE = "comparison.png"
SCALE = 13
PANEL = 346


def draw_profiles(before, after):
    image = Image.new("RGB", (4 * PANEL, 520), BG)
    draw = ImageDraw.Draw(image)

    def label(x, y, text, color=TEXT, size=17):
        draw.text(
            (x, y), text, font=ImageFont.truetype(FONT, size, index=1), fill=color
        )

    label(24, 14, "입술 단면 비교", size=26)
    label(290, 22, "기준 r27.88", BASE)
    label(430, 22, "조형 시험", EDIT)
    label(
        720, 22, "오른쪽이 얼굴 앞쪽     /     격자 2 mm     /     X는 중심에서의 거리"
    )
    for i, ((x, old), (_, new)) in enumerate(zip(before, after, strict=True)):
        panel = Image.new("RGB", (PANEL - 16, 286), BG)
        chart = ImageDraw.Draw(panel)

        def xy(y, z):
            return ((z - 68) * SCALE, (780 - y) * SCALE)

        for y in range(758, 781, 2):
            chart.line([xy(y, 68), xy(y, 94)], "#27404e")
        for z in range(68, 94, 2):
            chart.line([xy(758, z), xy(780, z)], "#27404e")
        for segments, color, w in [(old, BASE, 5), (new, EDIT, 2)]:
            for a, b in segments:
                chart.line([xy(*a), xy(*b)], color, width=w)
        start = i * PANEL + 8
        image.paste(panel, (start, 108))
        label(start + 8, 68, f"X = {x} mm")
    return image


def run(root, options, output):
    base = work_review.read_asset(
        root, work_review.entries(root)[lips.SOURCE], work_review.MODEL
    )
    if hashlib.sha256(base).hexdigest() != lips.DIGEST:
        raise ValueError("단면 비교 기준본이 변경됐습니다.")
    blob, report = lips.from_reviews(root, profile=lips.Profile.parse(options))

    def lines(data):
        points, faces, _, _ = shape_evidence.bind_geometry(data, 0)
        return lips.sections(points, faces)

    image = draw_profiles(lines(base), lines(blob))
    draw = ImageDraw.Draw(image)
    metrics = report["deformation"]
    for i, (before, after) in enumerate(
        zip(metrics["before"], metrics["after"], strict=True)
    ):
        for j, (field, name) in enumerate(
            [("upperZmm", "윗입술"), ("lowerZmm", "아랫입술")]
        ):
            delta = after[field] - before[field]
            draw.text(
                (i * PANEL + 16, 405 + 32 * j),
                f"{name}  전방 변화  {delta:+.3f} mm",
                fill=TEXT,
                font=ImageFont.truetype(FONT, 17, index=1),
            )
    draw.text(
        (16, 478),
        "고정 높이 구간의 가장 앞쪽 지점을 측정했습니다. 입술 두께는 별도로 확인합니다.",
        fill=TEXT,
        font=ImageFont.truetype(FONT, 16, index=1),
    )
    scores, png = trial_review.compare(blob, root / trial_review.INPUTS)
    report.update(
        previewSha256=hashlib.sha256(blob).hexdigest(),
        iou=scores,
        meanIoU=sum(scores) / len(scores),
    )
    output.mkdir(parents=True, exist_ok=False)
    image.save(output / SECTION_FILE)
    (output / COMPARE_FILE).write_bytes(png)
    (output / REPORT_FILE).write_text(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("options", type=json.loads)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.project.resolve(), args.options, args.output)
