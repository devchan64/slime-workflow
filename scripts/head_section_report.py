"""동일한 원화와 절단 높이의 후보를 공통 표본으로 비교한다."""

import base64
import json
from pathlib import Path

import numpy as np

from scripts import head_section_fit as fit

TEMPLATE = "head_section_report.html"
OUTPUT = "comparison.html"


def encode(field):
    return base64.b64encode(np.ascontiguousarray(field, dtype="<u2").tobytes()).decode()


def compare(reviews, revisions):
    entries = []
    for rev in revisions:
        if not fit.p.overlay.REVISION.fullmatch(rev):
            raise ValueError("검수 번호 오류")
        folder = reviews / rev
        report = json.loads((folder / fit.p.REPORT).read_text())
        with np.load(folder / fit.HULL) as data:
            if not entries:
                front, side = data["front"], data["side"]
                reference, _ = fit.restore(reviews / fit.BASE, front.shape)
                rows = [v["y"] for v in report["cuts"]]
                entries.append((fit.BASE, reference, None))
            if (
                report["base"] != fit.BASE
                or not np.array_equal(front, data["front"])
                or not np.array_equal(side, data["side"])
                or rows != [v["y"] for v in report["cuts"]]
            ):
                raise ValueError("기준 또는 절단 높이 불일치")
            entries.append((rev, (data["depth"], data["width"]), report))
    depths = []
    widths = []
    for _, (depth, width), _ in entries:
        depths.append(abs(fit.full.overlap(width, side) - depth))
        inverse = fit.reverse_depth(depth, front)
        widths.append(np.where(inverse > 0, abs(inverse - width), np.nan))
    common = np.all(np.isfinite(depths), axis=0)
    shared = np.all(np.isfinite(widths), axis=0)
    zones = fit.weights(front, side)
    result = []
    for i, (rev, (d, w), report) in enumerate(entries):
        scores = []
        for q, s in zones:
            scores.append(
                [
                    float(depths[i][q & common].mean()),
                    float(widths[i][(s >= 0.5) & (fit.r.X >= 160) & shared].mean()),
                ]
            )
        cuts = report["cuts"] if report else entries[1][2]["cuts"]
        mean = np.mean([v["after" if report else "before"] for v in cuts])
        result.append(
            {
                "rev": rev,
                "d": encode(np.floor(d)),
                "w": encode(np.floor(2 * w)),
                "scores": scores,
                "mean": mean,
                "missing": sum(
                    int((q & ~np.isfinite(depths[i])).sum()) for q, _ in zones
                ),
            }
        )
        print(
            rev,
            round(mean * 100, 2),
            np.round(scores, 2).tolist(),
            result[-1]["missing"],
        )
    payload = {
        "front": encode(front),
        "side": encode(side),
        "rows": rows,
        "entries": result,
    }
    html = (
        Path(__file__)
        .with_name(TEMPLATE)
        .read_text()
        .replace("__PAYLOAD__", json.dumps(payload, allow_nan=False))
    )
    with (reviews / revisions[-1] / OUTPUT).open("x") as file:
        file.write(html)
