"""양 눈의 개안 윤곽만으로 사선 카메라를 탐색하고 아이라인과 두상으로 교차 검증한다."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

from scripts import head_blink_views as blink
from scripts import head_liner_fit as liner
from workflow.domains.modeling_studio import eye_opening as eye

RADIUS = 8 * eye.ZOOM
ANGLES = (-2, -1, 0, 1, 2)
SLOTS = (1, 7)
HEAD_ROWS = 25
REPORT = "camera-eye.json"
CHART = "camera-eye.png"


def overlay(actual, target):
    image = np.zeros((*target.shape, 3), np.uint8)
    image[actual & target] = [212, 222, 230]
    image[target & ~actual] = [255, 155, 45]
    image[actual & ~target] = [22, 198, 205]
    return image[:150]


def boundary(mask, count):
    """두상 외곽과 눈꺼풀 상하단을 폭에 대한 같은 비율에서 짝짓는다."""
    columns = np.flatnonzero(mask.any(axis=0))
    if columns.size < count:
        raise ValueError("윤곽을 추출할 폭이 부족합니다.")
    points = []
    for x in np.linspace(columns[0], columns[-1], count).round().astype(int):
        rows = np.flatnonzero(mask[:, x])
        if not rows.size:
            raise ValueError("실루엣에 빈 열이 있습니다.")
        points.extend([(x, rows[0]), (x, rows[-1])])
    return np.asarray(points, float)


LID_COLUMNS = 9
SMOOTHING = (12.0, 100.0, 500.0, 2000.0, 10000.0)


def validated_warp(src, dst, *, exclude_canthus=False):
    """양 눈의 홀수 열은 최종 검사용으로 남기고 짝수 열로만 강도를 선택한다."""
    from scipy.interpolate import RBFInterpolator

    first = 2 * HEAD_ROWS
    if (
        src.shape != dst.shape
        or src.shape != (first + 4 * LID_COLUMNS, 2)
        or not np.isfinite([src, dst]).all()
    ):
        raise ValueError("두상과 양쪽 눈의 대응점을 확인하세요.")
    columns = np.full(len(src), -1)
    columns[first:] = np.tile(np.repeat(np.arange(LID_COLUMNS), 2), 2)
    excluded = np.zeros(len(src), dtype=bool)
    if exclude_canthus:
        # 각 눈의 열 번호를 눈꼬리에서 코 방향으로 정렬한다.
        second = first + 2 * LID_COLUMNS
        columns[second:] = LID_COLUMNS - 1 - columns[second:]
        excluded = columns >= LID_COLUMNS - 2
    held = (columns % 2 == 1) & ~excluded
    held[:first] = False
    displacement = src - dst

    def fit_subset(mask, smoothing):
        return RBFInterpolator(dst[mask], displacement[mask], smoothing=smoothing)

    def errors(mask, warp):
        delta = displacement[mask]
        if warp is not None:
            delta = delta - warp(dst[mask])
        return np.linalg.norm(delta, axis=1).reshape(2, -1).mean(axis=1)

    def cv_error(smoothing):
        folds = []
        for col in range(0, LID_COLUMNS, 2):
            test = (columns == col) & ~excluded
            if not test.any():
                continue
            folds.append(errors(test, fit_subset(~(held | test | excluded), smoothing)))
        return float(np.mean(folds))

    best = min(SMOOTHING, key=cv_error)
    warp = fit_subset(~(held | excluded), best)
    before = errors(held, None)
    after = errors(held, warp)
    accepted = bool(np.all(after < before))
    return (warp if accepted else np.zeros_like), {
        "smoothing": best,
        "beforePx": before.tolist(),
        "afterPx": after.tolist(),
        "excludedIndices": np.flatnonzero(excluded).tolist(),
        "heldIndices": np.flatnonzero(held).tolist(),
        "accepted": accepted,
    }


def controls(head, eyes, indices):
    outer = boundary(head.T, HEAD_ROWS)[:, ::-1]
    anchors = [outer]
    for mask, i in zip(eyes, indices, strict=True):
        points = (boundary(mask, LID_COLUMNS) + 0.5) / eye.ZOOM - 0.5
        anchors.append(points + [eye.CROPS[i][1] - eye.WIDTH // 2, eye.TOP])
    return np.vstack(anchors)


def inverse_grid(i, shape, warp):
    y, x = np.indices(shape, dtype=float)
    grid = np.stack((x, y), axis=-1)
    origin = [eye.CROPS[i][1] - eye.WIDTH // 2, eye.TOP]
    nodes = (grid[::4, ::4] + 0.5) / eye.ZOOM - 0.5 + origin
    shifts = warp(nodes.reshape(-1, 2)).reshape(nodes.shape)
    coords = grid + eye.ZOOM * cv2.remap(
        shifts,
        (grid / 4).astype(np.float32),
        None,
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REPLICATE,
    )
    dy, dx = np.gradient(coords, axis=(0, 1))
    jac = dx[:, :, 0] * dy[:, :, 1] - dx[:, :, 1] * dy[:, :, 0]

    if jac.min() <= 0:
        raise ValueError("눈 주변의 왜곡 매핑이 접혔습니다.")
    return coords.astype(np.float32), jac


def warp_review(parts, views, slot, indices, target):
    """원화에서 모델로 역매핑한다. 속눈썹 자체는 제어점에서 제외한다."""
    from scipy.interpolate import RBFInterpolator

    head = blink.fresh.render(parts, views, slot) > 0
    selected = [parts[j] for j in eye.PARTS]
    bare = [eye.exposure(selected[:3], i, views) for i in indices]
    ref = [eye.reference(i) for i in indices]
    src = controls(head, bare, indices)
    dst = controls(target, ref, indices)
    rows = []
    panels = []
    validated, validation = validated_warp(src, dst)
    for size in (2 * HEAD_ROWS, len(dst), None):
        column = []
        warp = (
            validated
            if size is None
            else RBFInterpolator(dst[:size], src[:size] - dst[:size], smoothing=12.0)
        )
        samples = []
        for i, opening in zip(indices, bare, strict=True):
            labels = eye.visible_parts(selected, i, views)
            lash = np.isin(labels, liner.LASH_PARTS)
            coords, jac = inverse_grid(i, opening.shape, warp)

            def mapped(mask, coords=coords):
                return (
                    cv2.remap(
                        mask.astype(np.uint8),
                        coords.astype(np.float32),
                        None,
                        cv2.INTER_NEAREST,
                    )
                    > 0
                )

            actual = mapped(lash)
            if not panels:
                column.append(overlay(lash, liner.target(i)))
            column.append(overlay(actual, liner.target(i)))
            samples.append(
                {
                    "bare": eye.score(mapped(opening), eye.reference(i))["iou"],
                    "liner": eye.score(actual, liner.target(i))["iou"],
                    "minJacobian": float(jac.min()),
                    "dyPx": float(
                        np.where(actual)[0].mean() - np.where(liner.target(i))[0].mean()
                    )
                    / eye.ZOOM,
                }
            )
        panels.append(
            np.vstack([np.hstack(pair) for pair in np.split(np.asarray(column), 2)])
        )
        rows.append(samples)
    return np.hstack(panels), {
        "headOnly": rows[0],
        "headAndLids": rows[1],
        "validated": rows[2],
        "validation": validation,
        "source": src.tolist(),
        "target": dst.tolist(),
    }


def translation_scores(actual, target):
    """원화 마스크에 여백을 붙여 모델의 이동에 따른 교집합을 구한다."""
    if not actual.any() or not target.any() or actual.shape != target.shape:
        raise ValueError("비어 있지 않은 동일 크기 마스크가 필요합니다.")
    overlap = np.rint(
        cv2.matchTemplate(
            np.pad(target.astype(np.float32), RADIUS),
            actual.astype(np.float32),
            cv2.TM_CCORR,
        )
    )
    return overlap / (actual.sum() + target.sum() - overlap)


def fit(parts, views, slot, indices):
    candidates = []
    for yaw in ANGLES:
        for elevation in ANGLES:
            trial = [v.copy() for v in views]
            camera = trial[slot]
            camera["yaw"] += yaw
            camera["elevation"] += elevation
            maps = [
                translation_scores(eye.exposure(parts[:3], i, trial), eye.reference(i))
                for i in indices
            ]
            scores = np.mean(maps, axis=0)
            y, x = np.unravel_index(scores.argmax(), scores.shape)
            dx, dy = float(x - RADIUS) / eye.ZOOM, float(y - RADIUS) / eye.ZOOM
            camera["offsetX"] += dx
            camera["offsetY"] += dy
            candidates.append(
                (scores[y, x], -abs(yaw) - abs(elevation) - abs(dx) - abs(dy), trial)
            )
    return max(candidates, key=lambda item: item[:2])[2]


def measure(parts, views, slot, indices, target):
    visible = blink.fresh.render(parts, views, slot) > 0
    rows = []
    selected = [parts[j] for j in eye.PARTS]
    for i in indices:
        labels = eye.visible_parts(selected, i, views)
        lash = np.isin(labels, liner.LASH_PARTS)
        ref = liner.target(i)
        rows.append(
            {
                "bare": eye.score(
                    eye.exposure(selected[:3], i, views), eye.reference(i)
                )["iou"],
                "liner": eye.score(lash, ref)["iou"],
                "dyPx": float(np.where(lash)[0].mean() - np.where(ref)[0].mean())
                / eye.ZOOM,
            }
        )
    return {
        "camera": views[slot],
        "head": float((target & visible).sum() / (target | visible).sum()),
        "eyes": rows,
    }


def run(root, source, candidate):
    views, _, _ = liner.ear.inputs(root, source)
    blob = (candidate / liner.MODEL).read_bytes()
    model = liner.geometry.parse_binary_model(blob, readonly=True)
    parts = [
        liner.surface.read_part(model, i)[2:4]
        for i, _ in enumerate(model.collect_mesh_parts())
    ]
    result = {}
    warps = {}
    charts = []
    trial = liner.ear.review.trial
    with np.load(root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE) as data:
        masks = data[liner.ear.review.trial.MASK].astype(bool)
    for slot in SLOTS:
        indices = [i for i, (s, _) in enumerate(eye.CROPS) if s == slot]
        fitted = fit(parts, views, slot, indices)
        result[slot] = [
            measure(parts, v, slot, indices, masks[slot]) for v in (views, fitted)
        ]
        chart, warps[slot] = warp_review(parts, views, slot, indices, masks[slot])
        charts.append(chart)
    return np.vstack(charts), {
        "sourceHash": hashlib.sha256(blob).hexdigest(),
        "originalAndFitted": result,
        "warps": warps,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "source", "candidate", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    chart, report = run(args.root, args.source, args.candidate)
    liner.Image.fromarray(chart).save(args.out / CHART)
    (args.out / REPORT).write_text(json.dumps(report, indent=2))
