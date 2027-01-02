"""고정한 r27.7·기존 행별 조정·연결선 조정의 실루엣과 측면 수평 단차를 비교한다."""

import json

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter

from scripts import head_contour_passes as passes
from scripts import head_side_first as head

CHART = "compare.png"
REPORT = "comparison.json"
REGION = np.s_[114:304, 210:275]
SOURCES = ("r27.7", "r27.11", "r27.16")
LABELS = ("Base", "Row", "Contour")


def band_signal(depth, visible):
    """측면의 세로 2차 차분을 가로로 평균해 길게 이어지는 수평 단차를 측정한다."""
    if not visible[108:312, 204:281].all():
        raise ValueError("단차 검수 영역에 배경이 포함됐습니다.")
    return np.diff(gaussian_filter(depth, 1.5), n=2, axis=0)[REGION].mean(1)


def compare(reviews, views):
    results = []
    for n in range(7, 17):
        folder = reviews / f"r27.{n}"
        report = json.loads((folder / head.REPORT).read_text())
        if report["modelHash"] != head.cache.digest(folder / head.MODEL):
            raise ValueError("모델이 변경됐습니다.")
        if results and any(
            report[k] != results[0][k]
            for k in ("sideHash", "cacheHash", "registrationHash")
        ):
            raise ValueError("기준 캐시가 서로 다릅니다.")
        p, f = passes.mesh(folder)
        d, v = head.review.projected(p, f, views, head.SIDE, (head.SIZE, head.SIZE))
        signal = band_signal(d, v)
        if not results:
            base = signal
        results.append(
            {
                "revision": folder.name,
                "band": float(np.sqrt(np.mean(signal**2))),
                "added": float(np.sqrt(np.mean((signal - base) ** 2))),
                **report,
            }
        )
    return results


def render(reviews, results):
    size = head.SIZE
    sheet = Image.new("RGB", (size * 3, size * 3 + 38), "#101820")
    draw = ImageDraw.Draw(sheet)
    for i, (name, label) in enumerate(zip(SOURCES, LABELS, strict=True)):
        with Image.open(reviews / name / head.SHEET) as image:
            sheet.paste(image.crop((size, 0, 2 * size, 2 * size)), (size * i, 38))
            sheet.paste(
                image.crop((2 * size, size, 3 * size, 2 * size)),
                (size * i, 2 * size + 38),
            )
        score = next(item["iou"] for item in results if item["revision"] == name)
        draw.text(
            (size * i + 15, 11),
            f"{name}  {label}    {np.mean(score) * 100:.3f}%",
            fill="white",
        )
    return sheet


if __name__ == "__main__":
    root = head.contract.STUDIO_PROJECT_ROOT / head.PROJECT
    reviews = root / head.REVIEWS
    records = compare(reviews, head.load_source(root)[1])
    out = reviews / SOURCES[-1]
    if not (out / REPORT).exists():
        (out / REPORT).write_text(json.dumps(records, indent=2))
    if not (out / CHART).exists():
        render(reviews, records).save(out / CHART)
    for item in records:
        print(item["revision"], np.mean(item["iou"]), item["band"])
