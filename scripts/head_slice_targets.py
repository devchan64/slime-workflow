"""r27.69에서 부족한 국소 단면을 찾고 경계 기울기를 보호하며 맞춘다."""

import argparse

import numpy as np

from scripts import head_stack_polish as polish

fit = polish.fit
BASE = "r27.69"
GOAL = 0.90
GAINS = (0.49, 0.52, 0.54, 0.55, 0.58)
ROWS = slice(253, 270)


def profile(source, desired, choices, weights, penalty):
    """양쪽 두 행을 고정한 최소 비용 경로. 가림을 가로질러 기울기를 계산하지 않는다."""
    costs = np.zeros((1, 1))
    links = []
    for j in range(2, len(source)):
        a, b, c = choices[j - 2 : j + 1]
        bend = c - 2 * b[:, None] + a[:, None, None]
        valid = source[j - 2 : j + 1].min() > 0
        energy = costs[:, :, None] + (
            penalty * abs(bend) + 0.5 * bend**2 if valid else np.zeros_like(bend)
        )
        links.append(energy.argmin(axis=0))
        costs = (
            energy.min(axis=0)
            + weights[j] * (c - desired[j]) ** 2
            + 0.1 * (c - source[j]) ** 2
        )
        if source[j - 1 : j + 1].min() > 0:
            excess = abs(c - b[:, None]) - min(
                7, max(5, abs(source[j] - source[j - 1]))
            )
            costs += 100 * np.maximum(excess, 0) ** 2
    indices = [0] * len(source)
    for j in range(len(source) - 1, 1, -1):
        indices[j - 2] = links[j - 2][indices[j - 1], indices[j]]
    return np.array([values[i] for values, i in zip(choices, indices, strict=True)])


def adjust(base, front, side, gain, scores):
    depth, width = base
    weights = np.array(
        [0, 0, 12, 1.5, 1, 0.8, 0.8, 0.8, 0.8, 0.8, 1, 1, 1, 1.5, 12, 0, 0]
    )
    weights[2:-2] += np.maximum(GOAL - np.array(scores), 0) * 10
    goals = (fit.full.overlap(width, side), fit.reverse_depth(depth, front))
    output = []
    for axis, (field, goal, limit) in enumerate(
        zip(base, goals, (side, front), strict=True)
    ):
        result = field.copy()
        for x in range(140, 343) if axis else range(82, 192):
            if axis:
                blend = np.clip((x - 214) / 30, 0, 1) * np.clip((343 - x) / 10, 0, 1)
                strength = gain * (1 + 1.2 * np.clip((x - 297) / 16, 0, 1))
            else:
                blend = np.clip((x - 94) / 22, 0, 1) * np.clip((192 - x) / 16, 0, 1)
                strength = 0.20
            source = field[ROWS, x]
            delta = np.clip(np.nan_to_num(goal[ROWS, x] - source), -15, 15)
            desired = source + delta * strength * blend
            choices = []
            for j, v in enumerate(source):
                y = j + ROWS.start
                candidates = np.array([v])
                if v > 0 and y in polish.LOCAL:
                    grid = (
                        np.round(v)
                        + np.arange(-7, 7.1, 0.5 if axis and x < 297 else 1)
                        + (0.25 if axis else 0)
                    )
                    coord = fit.MID - grid if axis else grid
                    allowed = np.any(
                        abs(np.flatnonzero(limit[y])[:, None] - coord) <= 0.5, axis=0
                    )
                    candidates = np.unique(np.r_[v, grid[allowed & (grid > 0)]])
                choices.append(candidates)
            penalty = 160 if axis and x < 214 else (45 if axis and x < 297 else 29)
            result[ROWS, x] = profile(source, desired, choices, weights, penalty)
        if not axis:
            result[:, 207:] = result[:, :207][:, ::-1]
        output.append(result)
    return output


def variation(fields):
    """편집한 전체 가로 구간에서 경계 양쪽까지 수직 기울기 변화량을 측정한다."""
    scores = []
    for band in (fields[0][ROWS, 82:192], fields[1][ROWS, 140:343]):
        valid = (band[:-2] > 0) & (band[1:-1] > 0) & (band[2:] > 0)
        scores.append(float(abs(np.diff(band, n=2, axis=0)[valid]).mean()))
    return scores


def run(root, revision, trial):
    reviews = root / fit.p.head.REVIEWS
    if not fit.p.overlay.REVISION.fullmatch(revision) or trial not in range(1, 6):
        raise ValueError("검수 번호와 회차 확인 필요")
    folder = reviews / revision
    if folder.exists() or folder.is_symlink():
        raise FileExistsError(folder)
    base, _ = fit.restore(reviews / BASE, (414, 414))
    with np.load(reviews / BASE / fit.HULL) as data:
        front, side = data["front"], data["side"]
        if not all(
            np.array_equal(v, data[k])
            for k, v in zip(polish.stack.KEYS, base, strict=True)
        ):
            raise ValueError("기준 단면 불일치")
    scores = polish.measures(base, front, side)["localCuts"]
    fields = adjust(base, front, side, GAINS[trial - 1], scores)
    return polish.export(
        folder,
        BASE,
        trial,
        base,
        [np.unique(v[v > 0]) for v in fields],
        front,
        side,
        fields,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("trial", type=int)
    args = parser.parse_args()
    print(
        run(
            fit.p.head.contract.STUDIO_PROJECT_ROOT / fit.p.head.PROJECT,
            args.revision,
            args.trial,
        )
    )
