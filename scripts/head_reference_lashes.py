"""r27.195의 실제 접촉선을 따라 눈꺼풀과 함께 움직이는 독립 속눈썹을 생성한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from scripts import head_expression_preview as expression
from scripts import head_reference_eyes as eyes
from workflow.domains.modeling_studio import (
    display_glb,
    geometry,
    ocular_rig,
    surface,
)
from workflow.domains.modeling_studio import replay_lashes as lashes

DIGEST = "332c5502c0f5831efe0a9ed582de467c2f3d4bdffd2bcacf1ae332d13dbb8da2"
REPORT = "lashes.json"
STYLE = lashes.LashStyle(length=1.1, curl=0.61, wing=2.7)


def upper_path(ring, points, faces):
    """정점 번호 대신 연결된 두 경로 중 더 높은 쪽을 선택한다."""
    a, b = faces.ravel(), np.roll(faces, 1, 1).ravel()
    keep = np.isin(a, ring) & np.isin(b, ring)
    graph = {i: set() for i in ring}
    for i, j in zip(a[keep], b[keep], strict=True):
        graph[i].add(j)
        graph[j].add(i)
    if any(len(v) != 2 for v in graph.values()):
        raise ValueError("눈꺼풀 경계가 닫힌 고리가 아닙니다.")
    x = abs(points[ring, 0])
    start, end = ring[x.argmin()], ring[x.argmax()]
    paths = []
    for first in graph[start]:
        row = [start, first]
        while row[-1] != end:
            if len(row) >= len(ring):
                raise ValueError("눈꼬리까지 연결되지 않았습니다.")
            row.append(next(iter(graph[row[-1]] - {row[-2]})))
        paths.append(np.array(row))
    return max(paths, key=lambda path: points[path, 1].mean())


def bind_tracks(model):
    """기존 클립의 두상 눈 감기 채널을 각 속눈썹의 단일 모프 채널로 분리한다."""
    for clip in model.document[ocular_rig.ANIMATIONS]:
        for channel in list(clip["channels"]):
            if channel["target"] != {
                "node": model.names[expression.HEAD],
                "path": expression.WEIGHTS,
            }:
                continue
            sampler = clip["samplers"][channel["sampler"]]
            keys = model.read_accessor_values(sampler["output"]).reshape(
                -1, len(expression.motion.HEAD_TARGETS)
            )
            for side, label in enumerate(lashes.LABELS):
                output = model.append_accessor_values(
                    keys[:, side].copy(), geometry.GLB_SCALAR_FORMAT
                )
                clip["channels"].append(
                    {
                        "sampler": len(clip["samplers"]),
                        "target": {
                            "node": model.names[label],
                            "path": expression.WEIGHTS,
                        },
                    }
                )
                clip["samplers"].append({**sampler, "output": output})


def contour_strip(rim, closed, sign, style):
    """뿌리 위치와 말림을 유지하며 사선에서 튀어나오는 길이를 줄인다."""
    points, faces = lashes.strip(rim, closed, sign, style)
    rows = points.reshape(len(rim), 12, 3)
    rows[:, :, 2] = rows[:, :1, 2] + 0.55 * (rows[:, :, 2] - rows[:, :1, 2])
    reach = np.r_[np.linspace(0, 1, 6), np.linspace(1, 0, 6)]
    u = np.linspace(0, 1, len(rim))[:, None]
    rows[:, :, 1] += 0.001 * reach * (0.95 * u**3 + 0.32 * np.sin(u * np.pi))
    return points, faces


WING_OPTION = "--wing-profile"


def wing_strip(rim, closed, sign, style):
    """뿌리 중심은 고정하고 눈꼬리의 하단을 넓힌다. 눈을 감으면 기본 단면으로 돌아간다."""
    points, faces = contour_strip(rim, closed, sign, style)
    if closed:
        return points, faces
    rows = points.reshape(-1, 12, 3)
    u = np.linspace(0, 1, len(rows))[:, None]
    t = np.r_[np.linspace(0, 1, 6), np.linspace(1, 0, 6)]
    rows[:, :, 1] += 0.001 * (
        0.65 * t * np.exp(-(((u - 0.35) / 0.21) ** 2))
        - 1.5 * np.sin(t * np.pi) ** 2 * u**5
        + 0.75 * t * u**9
    )
    rows[:, :, 0] += sign * 0.001 * 1.2 * t * u**5
    rows[:, :, 1] += (rows[:, ::-1, 1] - rows[:, :, 1]) * 0.25 * (1 - t) ** 3
    return points, faces


def build(data, wing_profile=False):
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("r27.195 원본이 필요합니다.")
    model = geometry.parse_binary_model(data)
    _, prim, p, f, _ = surface.read_part(model, 0)
    paths = [upper_path(ring, p, f)[2:-2] for ring in eyes.LID_GRID[:, 15]]
    lashes.append_strips(
        model,
        prim,
        p,
        STYLE,
        paths.__getitem__,
        wing_strip if wing_profile else contour_strip,
    )
    model = geometry.parse_binary_model(model.serialize_binary_model())
    bind_tracks(model)
    blob = display_glb.compact(model.serialize_binary_model())
    return blob, lashes.verify_blink(blob, paths.__getitem__)


LINE_RED_LIMIT = 112
LINE_BAND_PX = 11


def reference_line(rgb, index):
    """개구부 위 11px 띠에서 어두운 선만 추정한다. 홍채·눈썹과의 혼입 가능성이 있는 보조 지표다."""
    eye = eyes.eye
    target = eye.reference(index)
    cols = np.flatnonzero(target.any(0))
    upper = np.interp(np.arange(target.shape[1]), cols, target.argmax(0)[cols])
    y = np.arange(target.shape[0])[:, None]
    dark = rgb[:, :, 0] < LINE_RED_LIMIT
    mask = np.repeat(np.repeat(dark, eye.ZOOM, axis=0), eye.ZOOM, axis=1)
    return mask & (y < upper) & (y >= upper - LINE_BAND_PX * eye.ZOOM)


def coverage(blob, views, references=None):
    """동일한 눈꺼풀과 안구에서 속눈썹으로 가려지는 픽셀 면적만 측정한다."""
    model = geometry.parse_binary_model(blob, readonly=True)
    parts = [surface.read_part(model, i)[2:4] for i in eyes.eye.PARTS]
    rows = []
    for i, (slot, x) in enumerate(eyes.eye.CROPS):
        target = eyes.eye.reference(i)
        bare = eyes.eye.exposure(parts[:3], i, views)
        visible = eyes.eye.visible_parts(parts, i, views)
        styled = np.isin(visible, eyes.eye.PARTS[1:3])
        rows.append(
            {
                "slot": slot,
                "centerX": x,
                "hiddenPx": float((bare & ~styled).sum() / eyes.eye.ZOOM**2),
                "bareIoU": eyes.eye.score(bare, target)["iou"],
                "styledIoU": eyes.eye.score(styled, target)["iou"],
            }
        )
        if references is not None:
            eye = eyes.eye
            left = x - eye.WIDTH // 2
            line = reference_line(
                references[slot][
                    eye.TOP : eye.TOP + eye.HEIGHT, left : left + eye.WIDTH
                ],
                i,
            )
            actual = np.isin(visible, eye.PARTS[3:])
            if not line.any():
                raise ValueError("원화에서 윗눈꺼풀 선을 확인하세요.")
            rows[-1]["lineIoU"] = float((line & actual).sum() / (line | actual).sum())
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("before", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument(WING_OPTION, action="store_true")
    args = parser.parse_args()
    blob, report = build(
        (args.before / eyes.ear.stage.MODEL).read_bytes(), args.wing_profile
    )
    args.out.mkdir()
    (args.out / eyes.ear.stage.MODEL).write_bytes(blob)
    (args.out / REPORT).write_text(json.dumps(report, indent=2))
    print(report)
