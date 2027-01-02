"""독립 면별로 반대 실루엣 이탈을 줄인다. 면의 평면 좌표는 읽기 전용이다."""

import json

import numpy as np

from scripts import head_raw_spacing as raw

BASE = "r27.153"
STEPS = 5
CROWN_END = 60
NECK_START = 350
TRAVEL = 9
MIN_GAP = 0.25
p = raw.p
head = raw.head


def counts(mask, rows, positions, front):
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
    return np.stack([np.sum(~allowed[rows[zone]], axis=0) for zone in zones], axis=1)


def optimize(initial, positions, neighbors, masks, rows, levels):
    """접촉하는 상하 단계만 순서를 지키며 분기별 최소 비용을 아래 단계에 누적한다."""
    costs, options, parents, choice = {}, {}, {}, {}
    for n, start in initial.items():
        k = n[0]
        parents[n] = [m for m in neighbors[n] if initial[m] < start]
        if len(parents[n]) > 1:
            raise ValueError("상위 면의 부모가 유일하지 않습니다.")
        pos = positions[n]
        offsets = np.arange(-TRAVEL, TRAVEL + 0.25, 0.25)
        if start in (levels[k][0], levels[k][-1]):
            offsets = np.array([0.0])
        values = pos + offsets
        values = values[(values >= levels[k][0]) & (values <= levels[k][-1])]
        scores = counts(masks[k], rows[n], values, k == raw.lock.FRONT_KEY)
        good = np.all(scores <= scores[values == pos][0], axis=1)
        options[n] = values[good]
        costs[n] = scores[good, :2].sum(axis=1).astype(float) + 0.001 * np.abs(
            values[good] - start
        )
    order = sorted(initial, key=initial.get)
    for n in reversed(order):
        for parent in parents[n]:
            feasible = options[n][None, :] >= options[parent][:, None] + MIN_GAP - 1e-9
            matrix = np.where(feasible, costs[n], np.inf)
            choice[n] = matrix.argmin(axis=1)
            costs[parent] += matrix.min(axis=1)
    selected = {}
    for n in order:
        index = choice[n][selected[parents[n][0]]] if parents[n] else costs[n].argmin()
        if not np.isfinite(costs[n][index]):
            raise ValueError("간격 제약 충돌")
        selected[n] = index
        positions[n] = float(options[n][index])


def run(root, first):
    reviews = root / head.REVIEWS
    src = reviews / BASE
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
                    counts(masks[k], rows[n], np.array([v]), k == raw.lock.FRONT_KEY)[0]
                    for n, v in positions.items()
                    if n.startswith(k)
                ],
                axis=0,
            ).tolist()
            for k in masks
        }

    print(BASE, measure(), flush=True)
    for step in range(STEPS):
        edits = {}
        optimize(initial, positions, neighbors, masks, rows, levels)
        for n, z in initial.items():
            k = n[0]
            scale = levels[k]
            if z != positions[n]:
                edits[n] = float(
                    np.interp(positions[n], scale, report["sourceDepths"][k])
                )
        revision = f"r27.{first + step}"
        output = raw.run(
            root,
            {
                raw.BASE: BASE,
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
        print(revision, len(edits), measure(), flush=True)
