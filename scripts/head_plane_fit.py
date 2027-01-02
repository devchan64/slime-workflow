"""독립 면별로 반대 실루엣 이탈을 줄인다. 면의 평면 좌표는 읽기 전용이다."""

import json

import numpy as np

from scripts import head_raw_spacing as raw
from scripts import head_volume_review as volume

BASE = "r27.153"
VOLUME_BASE = "r27.168"
REFINE_BASE = "r27.163"
FOREHEAD_END = 100
JOIN_START = 310
STEPS = 5
CROWN_END = 60
NECK_START = 350
TRAVEL = 9
MIN_GAP = 0.25
p = raw.p
head = raw.head


def counts(mask, rows, positions, front, refine=False):
    """각 투영 위치에서 두정부·목·나머지의 경계 표본 이탈 수를 동시에 센다."""
    columns = np.rint(positions if front else raw.lock.full.MID - positions).astype(int)
    allowed = mask[:, columns]
    if not front:
        allowed = allowed & mask[:, mask.shape[1] - 1 - columns]
    zones = (
        rows < CROWN_END,
        rows >= NECK_START,
        (rows >= CROWN_END) & (rows < NECK_START),
    )
    if refine:
        zones = (
            (rows >= CROWN_END) & (rows < FOREHEAD_END),
            (rows >= JOIN_START) & (rows < NECK_START),
            rows < CROWN_END,
            rows >= NECK_START,
            (rows >= FOREHEAD_END) & (rows < JOIN_START),
        )
    return np.stack([np.sum(~allowed[rows[zone]], axis=0) for zone in zones], axis=1)


def optimize(
    initial,
    positions,
    neighbors,
    masks,
    rows,
    levels,
    refine=False,
    radius=TRAVEL,
    section_costs=None,
):
    """접촉하는 상하 단계만 순서를 지키며 분기별 최소 비용을 아래 단계에 누적한다."""
    costs, options, parents, choice = {}, {}, {}, {}
    for n, start in initial.items():
        k = n[0]
        parents[n] = [m for m in neighbors[n] if initial[m] < start]
        if len(parents[n]) > 1:
            raise ValueError("상위 면의 부모가 유일하지 않습니다.")
        pos = positions[n]
        step = 0.125 if refine else 0.25
        offsets = np.arange(-radius, radius + step, step)
        if start in (levels[k][0], levels[k][-1]):
            offsets = np.array([0.0])
        values = pos + offsets
        values = values[(values >= levels[k][0]) & (values <= levels[k][-1])]
        scores = counts(masks[k], rows[n], values, k == raw.lock.FRONT_KEY, refine)
        good = np.all(scores <= scores[values == pos][0], axis=1)
        options[n] = values[good]
        costs[n] = scores[good, :2].sum(axis=1).astype(float) + 0.001 * np.abs(
            values[good] - start
        )
        if section_costs is not None:
            ticks, loss = section_costs[n]
            costs[n] = (
                0.03 * (values[good] - pos) ** 2
                + 0.001 * loss[np.searchsorted(ticks, values[good], side="right")]
            )
    order = sorted(initial, key=initial.get)
    for n in reversed(order):
        for parent in parents[n]:
            feasible = options[n][None, :] >= options[parent][:, None] + MIN_GAP - 1e-9
            matrix = np.where(feasible, costs[n], np.inf)
            if section_costs is not None:
                ratio = (options[n][None, :] - options[parent][:, None]) / (
                    initial[n] - initial[parent]
                )
                matrix += (
                    (ratio - 1) ** 2
                    + 8 * np.maximum(0.7 - ratio, 0) ** 2
                    + 4 * (ratio < 0.50)
                )
            choice[n] = matrix.argmin(axis=1)
            costs[parent] += matrix.min(axis=1)
    selected = {}
    for n in order:
        index = choice[n][selected[parents[n][0]]] if parents[n] else costs[n].argmin()
        if not np.isfinite(costs[n][index]):
            raise ValueError("간격 제약 충돌")
        selected[n] = index
        positions[n] = float(options[n][index])


def run(root, first, *, refine=False, preview=False, spread=False):
    refine = refine or spread
    base = VOLUME_BASE if spread else REFINE_BASE if refine else BASE
    reviews = root / head.REVIEWS
    src = reviews / base
    report = json.loads((src / p.REPORT).read_text())
    if any((reviews / f"r27.{first + i}").exists() for i in range(STEPS)):
        raise FileExistsError("검수 번호 중복")
    with np.load(src / raw.outline.OUTLINES) as archive:
        loops = dict(archive)
    with np.load(src / raw.AREAS) as archive:
        packed = dict(archive)
    with np.load(head.load_source(root)[0]) as archive:
        masks = {
            k: archive[head.MASK][
                head.SIDE if slot == head.FRONT else head.FRONT
            ].astype(bool)
            for k, slot in raw.VIEWS.items()
        }
    rows = {
        n: np.floor(np.vstack([loops[key] for key in keys])[:, 1] + 0.5).astype(int)
        for n, keys in report["outlineMap"].items()
    }
    initial = report["initialPlanesPx"]
    positions = initial.copy()
    if refine:
        positions = {
            n: z
            for view in report[raw.REVIEW_MODE].values()
            for n, z in view["planes"].items()
        }
    baseline = positions.copy()
    levels = report["initialLevelsPx"]
    # 비교하는 두 면이 실제로 겹치는 인접 단계일 때만 최소 간격을 지킨다.
    neighbors = {
        n: [
            m
            for m in initial
            if m[0] == n[0]
            and abs(initial[m] - z) <= 1.01 * (levels[n[0]][1] - levels[n[0]][0])
            and z != initial[m]
            and np.any(packed[n] & packed[m])
        ]
        for n, z in initial.items()
    }

    def measure():
        return {
            k: np.sum(
                [
                    counts(
                        masks[k],
                        rows[n],
                        np.array([v]),
                        k == raw.lock.FRONT_KEY,
                        refine,
                    )[0]
                    for n, v in positions.items()
                    if n.startswith(k)
                ],
                axis=0,
            ).tolist()
            for k in masks
        }

    print(base, measure(), flush=True)
    for step in range(STEPS):
        edits = {}
        optimize(
            initial,
            positions,
            neighbors,
            masks,
            rows,
            levels,
            refine,
            (step + 1) * 2 if spread else TRAVEL * (step + 1) if refine else TRAVEL,
            section_costs=volume.disagreement(packed, positions) if spread else None,
        )
        for n, z in initial.items():
            k = n[0]
            scale = levels[k]
            if refine or z != positions[n]:
                edits[n] = float(
                    np.interp(positions[n], scale, report["sourceDepths"][k])
                )
        revision = f"r27.{first + step}"
        if spread:
            stats, slices = volume.metrics(packed, positions, initial, neighbors)
            print(stats, flush=True)
        if preview:
            print(revision, measure())
            continue
        output = raw.run(
            root,
            {
                raw.BASE: base,
                raw.REVISION: revision,
                raw.EDITS: edits,
                raw.REVIEW_MODE: True,
            },
        )
        if (
            output["verifiedHash"] != report["verifiedHash"]
            or output["areaHash"] != report["areaHash"]
        ):
            raise ValueError("원본 평면 변경")
        if spread:
            volume.render_review(reviews / revision, output, slices)
        print(
            revision,
            sum(abs(positions[n] - baseline[n]) > 1e-6 for n in positions),
            measure(),
            flush=True,
        )
