"""r27.229에서 정면 눈 개방과 아이라인을 우선해 양 사선의 공통 높이 오차를 탐색한다."""

import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from scripts import head_eye_balance as balance
from scripts import head_liner_fit as liner
from scripts import head_paired_eyes as paired
from workflow.domains.modeling_studio import eye_opening as eye

REPORT = "search.json"
VERIFIED = "verified.json"
CANDIDATES = "candidates"
COEFFICIENTS = "coefficients"
METRICS = "metrics"
BASE = "base"
PAIRED_MAE = "pairedMaePx"
WORKER = None
BATCH = 32
FRONT = 4
IOU_COUNT = 12
ACTIVE = np.delete(np.arange(30), [12, 18, 24])
SPREAD = np.repeat([0.115, 0.11, 0.08, 0.12], [5, 5, 2, 18])
PARAMETERS = np.r_[0:5, 10:15, 20, 22, 24:42]


def expand(values):
    c = np.zeros(42)
    c[PARAMETERS] = values
    c[21] = c[20]
    c[23] = c[22]
    c[24::6] = 0
    return c


def initialize(folder, views):
    global WORKER
    data = (folder / liner.MODEL).read_bytes()
    if hashlib.sha256(data).hexdigest() != balance.LINER_HASH:
        raise ValueError("r27.229 원본을 확인하세요.")
    model = liner.geometry.parse_binary_model(data, readonly=True)
    parts = [liner.surface.read_part(model, i)[2:4] for i in eye.PARTS]
    # 예비 탐색에만 눈 주변 삼각형을 사용하고 최종 후보는 전체 두상으로 재검사한다.
    p, f = parts[0]
    _, y, z = p.T * 1000
    ids, tri = np.unique(
        f[((y > 790) & (y < 868) & (z > 20))[f].any(1)], return_inverse=True
    )
    parts[0] = p[ids], tri.reshape(-1, 3)
    WORKER = (
        parts,
        views,
        [(eye.reference(i), liner.target(i)) for i in range(len(eye.CROPS))],
    )


def score(values):
    parts, views, targets = WORKER
    c = expand(values)
    moved = []
    for j, (p, f) in enumerate(parts):
        q = balance.move(j, p, c[:24], balance.EXPANDED_PIVOT)
        if eye.PARTS[j] in liner.LASH_PARTS:
            q = liner.reshape(q, c[24:])
        moved.append((q, f))
    overlap = []
    errors = []
    for i, (opening, line) in enumerate(targets):
        labels = eye.visible_parts(moved, i, views)
        actual = np.isin(labels, eye.PARTS[1:3]), np.isin(labels, liner.LASH_PARTS)
        for a, b in zip(actual, (opening, line), strict=True):
            overlap.append((a & b).sum() / (a | b).sum())
        slot, _ = eye.CROPS[i]
        args = (slot == paired.MIRROR_SLOT, views[slot], views[0]["scale"])
        errors.append(
            paired.profiles(*actual, *args) - paired.profiles(opening, line, *args)
        )
    heights = []
    for left, right in paired.PAIRS.values():
        pair = np.stack([errors[left], errors[right]])[:, :2]
        if not np.isfinite(pair).all():
            return None
        heights.extend(np.abs(pair).mean((0, 2)))
    return np.r_[overlap, heights]


def cost(row, base):
    if row is None:
        return np.inf
    gain = row[:IOU_COUNT] - base[:IOU_COUNT]
    delta = row[IOU_COUNT:] - base[IOU_COUNT:]
    return float(
        delta.sum()
        + 3 * np.maximum(delta, 0).sum()
        - gain.sum() * 2
        + np.maximum(-gain, 0).sum() * 10
        + np.maximum(-gain[:FRONT], 0).sum() * 80
    )


def search(folder, views, rounds, workers):
    rng = np.random.default_rng(232)
    seeds = [
        np.zeros(len(PARAMETERS)),
        liner.HEIGHT_FIT[PARAMETERS],
        liner.JOINT_FIT[PARAMETERS],
    ]
    with ProcessPoolExecutor(
        max_workers=workers, initializer=initialize, initargs=(folder, views)
    ) as pool:
        base = pool.submit(score, seeds[0]).result()
        if base is None:
            raise ValueError("기준본의 양쪽 사선 눈 경계가 부족합니다.")
        cache = {seeds[0].tobytes(): base}
        for step in range(rounds):
            guesses = [
                seeds[rng.integers(len(seeds))]
                + rng.normal(size=len(PARAMETERS)) * SPREAD * 0.85**step
                for _ in range(BATCH)
            ]
            # 첫 단계에는 각 축을 따로 검사해 작은 개선 방향도 놓치지 않는다.
            if step % 2 == 0:
                axes = np.eye(len(PARAMETERS))[ACTIVE] * SPREAD * (0.8**step)
                guesses = list(seeds[0] + np.vstack((axes, -axes)))
            batch = np.clip(seeds + guesses, -0.85, 0.85)
            batch[:, 10:12] = np.maximum(batch[:, 10:12], 0)
            batch[:, 12::6] = 0
            batch = np.unique(batch, axis=0)
            missing = [row for row in batch if row.tobytes() not in cache]
            for row, result in zip(missing, pool.map(score, missing), strict=True):
                cache[row.tobytes()] = result
            rows = [cache[row.tobytes()] for row in batch]
            order = sorted(range(len(rows)), key=lambda i: cost(rows[i], base))
            seeds = [batch[i] for i in order[:5]]
            print(step, rows[order[0]].round(4), flush=True)
    return {
        BASE: base.tolist(),
        "rounds": rounds,
        CANDIDATES: [
            {COEFFICIENTS: expand(batch[i]).tolist(), METRICS: rows[i].tolist()}
            for i in order[:5]
            if rows[i] is not None
        ],
    }


def full_metrics(blob, views):
    """전체 메시에서 피부 가림과 스킨 변형을 다시 적용한다."""
    openings, _ = liner.compare(blob, views)
    paired_rows, _ = paired.compare(blob, views)
    overlap = [
        value for row in openings for value in (row["openingIoU"], row["linerIoU"])
    ]
    errors = [
        paired_rows[side][band][PAIRED_MAE]
        for side in paired.PAIRS
        for band in paired.BANDS[:2]
    ]
    return np.array(overlap + errors)


def verify_best(folder, views, report, out):
    """원본보다 나은 예비 후보만 조형한다. 전체 검사에서 한 항목이라도 후퇴하면 파일로 내보내지 않는다."""
    data = (folder / liner.MODEL).read_bytes()
    base = full_metrics(data, views)
    for rank, item in enumerate(report[CANDIDATES], 1):
        if cost(np.array(item[METRICS]), np.array(report[BASE])) >= 0:
            continue
        try:
            blob = liner.joint_build(data, item[COEFFICIENTS])
        except ValueError as exc:
            print(f"{rank}위 조형 검증 제외 {exc}")
            continue
        actual = full_metrics(blob, views)
        if dominates(actual, base):
            (out / VERIFIED).write_text(
                json.dumps(
                    {
                        "rank": rank,
                        "before": base.tolist(),
                        "after": actual.tolist(),
                        "sha256": hashlib.sha256(blob).hexdigest(),
                    },
                    indent=2,
                )
            )
            (out / liner.MODEL).write_bytes(blob)
            return True
    return False


def dominates(row, base):
    if row.shape != base.shape or row.shape != (IOU_COUNT + 2 * len(paired.PAIRS),):
        raise ValueError("양쪽 눈의 검수 지표가 누락됐습니다.")
    gains = np.r_[
        row[:IOU_COUNT] - base[:IOU_COUNT], base[IOU_COUNT:] - row[IOU_COUNT:]
    ]
    return bool(np.all(np.isfinite(gains)) and np.all(gains >= 0) and np.any(gains > 0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "camera", "source", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--rounds", type=int, default=6)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if not 1 <= args.workers <= 8 or args.rounds < 1:
        parser.error("작업자 1~8개와 양수 반복 횟수가 필요합니다.")
    views = liner.ear.inputs(args.root, args.camera)[0]
    report = search(args.source, views, args.rounds, args.workers)
    args.out.mkdir()
    (args.out / REPORT).write_text(json.dumps(report, indent=2))
    verify_best(args.source, views, report, args.out)
