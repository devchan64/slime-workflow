"""r27.85의 측면 목 앞쪽을 정면 도달 깊이에 맞춘다."""

import argparse

import numpy as np

from scripts import head_open_neck as neck
from scripts.head_slice_targets import profile

BASE = "r27.85"
GAINS = (0.8, 0.85, 0.9, 0.95, 1.0)
START = neck.ANCHOR + 1
END = neck.END
ROWS = slice(START - 2, END + 3)
RAMP_START = 193
RAMP_LENGTH = 18
MAX_MOVE = 9
fit = neck.fit


def adjust(width, limit, gain):
    """고정된 위 두 행과 절단선 밖 빈 두 행 사이에서만 기존 높이를 선택한다."""
    result = width.copy()
    levels = np.unique(width[START - 1])
    levels = levels[levels > 0]
    columns = np.flatnonzero(width[START:END + 1].any(axis=0))
    for x in columns[columns > RAMP_START]:
        source = width[ROWS, x]
        weight = gain * min(1, (x - RAMP_START) / RAMP_LENGTH)
        delta = np.clip(limit[ROWS, x] - source, -MAX_MOVE, MAX_MOVE)
        choices = [
            levels[abs(levels - value) <= MAX_MOVE]
            if j >= 2 and value else np.array([value])
            for j, value in enumerate(source)
        ]
        weights = np.ones(len(source))
        weights[2] = 3
        result[ROWS, x] = profile(source, source + weight * delta, choices, weights, 6)
    for level in levels:
        cells = result[START - 1:END + 1] >= level
        runs = np.diff(cells.astype(int), axis=1, prepend=0)
        if not np.all((runs == 1).sum(axis=1) == 1) or not np.all(
            (cells[1:] & cells[:-1]).any(axis=1)
        ):
            raise ValueError("목 단면이 갈라지거나 끊겼습니다.")
    return result


def run(revision, trial):
    root = fit.p.head.contract.STUDIO_PROJECT_ROOT / fit.p.head.PROJECT
    reviews = root / fit.p.head.REVIEWS
    folder = reviews / revision
    if not fit.p.overlay.REVISION.fullmatch(revision) or folder.exists() or folder.is_symlink():
        raise ValueError("미사용 검수 번호가 필요합니다.")
    if trial not in range(1, len(GAINS) + 1):
        raise ValueError("회차를 확인하세요.")
    with np.load(reviews / BASE / fit.HULL) as data:
        front, side = data["front"], data["side"]
        depth, width = data["depth"], data["width"]
    adjusted = adjust(width, fit.reverse_depth(depth, front), GAINS[trial - 1])
    fields = depth, adjusted
    return neck.polish.export(
        folder, BASE, trial, (depth, width),
        [np.unique(v[v > 0]) for v in fields], front, side, fields,
        editable_rows=range(START, END + 1), checks=(342, START, 362, END - 1),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("trial", type=int)
    args = parser.parse_args()
    print(run(args.revision, args.trial)["audit"]["status"])
