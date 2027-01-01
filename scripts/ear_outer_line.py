"""분리 귀의 앞뒤 공통 실루엣에서 양면을 따라간다. 열린 절개선은 종점으로만 쓴다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from scripts.map_ear_pairs import MAX_SPREAD, camera
from workflow.domains.modeling_studio import surface
from workflow.domains.modeling_studio import trial_review as trial
from workflow.domains.modeling_studio import work_review as work

SHEET = "outer-line.png"
REPORT = "outer-line.json"
FRONT_COLOR = "#00ffee"
BACK_COLOR = "#ecaaff"
TIP_COLOR = "#fff200"
ROOT_COLOR = "#ff3167"


def section(projected, faces, y):
    """정면 화면 왼쪽 귀 전용. 한 삼각형에서 교차한 두 변을 이어 실제 단면 경로를 복원한다."""
    above = projected[:, 1] > y
    flags = above[faces]
    active = faces[flags.any(axis=1) & ~flags.all(axis=1)]
    graph = {}
    points = {}
    for face in active:
        cuts = []
        for a, b in zip(face, np.roll(face, -1), strict=True):
            if above[a] == above[b]:
                continue
            edge = tuple(sorted((int(a), int(b))))
            cuts.append(edge)
            if edge not in points:
                u, v = projected[list(edge)]
                points[edge] = u + (v - u) * ((y - u[1]) / (v[1] - u[1]))
        a, b = cuts
        graph.setdefault(a, []).append(b)
        graph.setdefault(b, []).append(a)
    if not graph:
        raise ValueError("귀 단면이 비었습니다.")
    tip = min(points, key=lambda e: points[e][0])
    if len(graph[tip]) != 2:
        raise ValueError("최외곽이 절개선과 겹칩니다.")
    paths = []
    for node in graph[tip]:
        path = [tip]
        seen = {tip}
        while node not in seen:
            seen.add(node)
            prev = path[-1]
            path.append(node)
            if len(graph[node]) == 1:
                break
            if len(graph[node]) != 2:
                raise ValueError("귀 단면이 갈라졌습니다.")
            node = next(n for n in graph[node] if n != prev)
        if len(graph[path[-1]]) != 1:
            raise ValueError("절개선으로 이어지지 않는 폐곡선입니다.")
        paths.append(np.array([points[e] for e in path]))
    paths.sort(key=lambda line: line[1, 2], reverse=True)
    return tip, paths


def trace(projected, faces, rows):
    result = []
    for row in rows:
        if abs(row["gapPx"]) > MAX_SPREAD:
            continue
        y = row["y"]
        edge, (front, back) = section(projected, faces, y)
        result.append(
            {
                "y": y,
                "edge": edge,
                "tip": front[0].tolist(),
                "front": front.tolist(),
                "back": back.tolist(),
                "target": row["midX"],
            }
        )
    return result


def fold_metrics(rows):
    """접힘은 단면 경로가 바깥으로 되돌아간 누적 픽셀 수다. 관통이나 결함 판정과 분리한다."""
    lengths = [
        float(np.maximum(0, -np.diff(np.asarray(r["back"])[:, 0])).sum()) for r in rows
    ]
    return {
        "rows": len(rows),
        "meanReturnPx": float(np.mean(lengths)),
        "maxReturnPx": max(lengths),
        "overOnePx": sum(v > 1 for v in lengths),
        "outerMaePx": float(np.mean([abs(r["tip"][0] - r["target"]) for r in rows])),
    }


def run(root, key, report, out, candidate=None):
    blob = work.read_asset(root, work.entries(root)[key], work.MODEL)
    if hashlib.sha256(blob).hexdigest() != report["sourceHash"]:
        raise ValueError("원본과 검수 자료가 다릅니다.")
    if candidate is not None:
        blob = candidate.read_bytes()
    model = surface.parse_binary_model(blob, readonly=True)
    p, f = surface.read_part(model, len(list(model.collect_mesh_parts())) - 2)[2:4]
    views = report["views"]
    origin, axes = camera(0, views)
    projected = (p * surface.REFLECTION * 1000) @ axes.T + origin
    rows = trace(projected, f, report["frontBack"]["rows"])
    inputs = root / trial.INPUTS
    with np.load(inputs / trial.DEPTH / trial.head_sheet.ARCHIVE) as data:
        rgb = data[trial.RGB]
    sheet = Image.new("RGB", (1200, 600), "#102231")
    for i in (0, 4):
        tile = rgb[i, 135:285, 35:135] if not i else rgb[i, 135:285, 280:380][:, ::-1]
        sheet.paste(Image.fromarray(tile).resize((400, 600)), (i * 100, 0))
    pen = ImageDraw.Draw(sheet)
    for row in rows:
        for point, color in [
            (row["tip"], TIP_COLOR),
            (row["front"][-1], ROOT_COLOR),
            (row["back"][-1], ROOT_COLOR),
        ]:
            x, y, _ = point
            bx, by, _ = (np.array(point) - origin) @ np.linalg.inv(axes).T @ camera(
                4, views
            )[1].T + camera(4, views)[0]
            for u, v in [
                ((x - 35) * 4, (y - 135) * 4),
                (400 + (379 - bx) * 4, (by - 135) * 4),
            ]:
                pen.ellipse((u - 2, v - 2, u + 2, v + 2), fill=color)
    for j, y in enumerate((185, 207, 235)):
        row = next(r for r in rows if r["y"] == y)
        for branch, color in (("front", FRONT_COLOR), ("back", BACK_COLOR)):
            line = [
                (835 + (x - row["tip"][0]) * 4, 45 + j * 195 + (10 - z) * 2.6)
                for x, _, z in row[branch]
            ]
            pen.line(line, fill=color, width=3)
            for (u, v), c in [(line[0], TIP_COLOR), (line[-1], ROOT_COLOR)]:
                pen.ellipse((u - 5, v - 5, u + 5, v + 5), fill=c)
        pen.text((820, 10 + j * 195), f"y = {y}", fill="white")
    out.mkdir(exist_ok=False)
    sheet.save(out / SHEET)
    (out / REPORT).write_text(json.dumps(rows, allow_nan=False))
    print(fold_metrics(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("key")
    parser.add_argument("pairs", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--candidate", type=Path)
    args = parser.parse_args()
    run(
        args.root,
        args.key,
        json.loads(args.pairs.read_text()),
        args.out,
        args.candidate,
    )
