"""측면 폭을 고정하고 앞뒤 공유 이륜을 앞으로 말아 뒷면에 후방 극점을 만든다."""

import argparse
from pathlib import Path

import numpy as np

from scripts import ear_volume_review as review
from scripts.ear_side_volume import (
    BASE,
    FACES,
    FIRST,
    GRID,
    OUTPUT,
    SAMPLES,
    SECOND,
    shell,
)


def roll(points, ids, advance, spread):
    if not 0 < advance < 1 or not 0 < spread < 1:
        raise ValueError("이륜 이동량과 감쇠 폭을 확인하세요.")
    result = points.copy()
    for parts in ids:
        indices = np.unique(parts)
        z = points[indices, 2]
        # 원래 뒤쪽 극점이 있던 공유선을 앞으로 옮기고 뒷면에서 새 극점을 잡는다.
        front = parts[0]
        rear = parts[1]
        low = z.min()
        span = np.ptp(z)
        if span <= 0:
            raise ValueError("측면 폭이 없습니다.")
        a = (points[front, 2] - low) / span
        b = (points[rear, 2] - low) / span
        weight = np.clip((span - 10) / 30, 0, 1)
        offset = advance * weight
        t = np.clip(np.linspace(0, 1, len(rear)) / spread, 0, 1)
        upper = a + offset * (1 - a) * (1 - t) ** 3
        lower = b + offset * (1 - t) ** 3
        pivot = lower.argmin()
        if pivot in (0, len(rear) - 1) or np.array_equal(front, rear):
            continue
        # 후방 극점 양편을 별도 정규화하여 공유선과 뿌리를 보존한다.
        minimum = lower[pivot]
        lower[:pivot] = (lower[:pivot] - minimum) * upper[0] / (lower[0] - minimum)
        lower[pivot:] = (lower[pivot:] - minimum) * b[-1] / (lower[-1] - minimum)
        result[front, 2] = low + span * upper
        result[rear, 2] = low + span * lower
    return result


REVIEW = "review"


def run(root, source, candidate, out, advance, spread):
    with np.load(source / GRID) as grid, np.load(candidate / SAMPLES) as model:
        ids = np.stack([grid[FIRST], grid[SECOND]], axis=1)
        base, faces = model[BASE], model[FACES]
    points = roll(base, ids, advance, spread)
    blob, opened = shell.serialize(points, faces)
    if opened != 2 * (len(ids) - 1):
        raise ValueError("경계 오류")
    out.mkdir(exist_ok=False)
    (out / OUTPUT).write_bytes(blob)
    np.savez_compressed(
        out / SAMPLES, vertices=points, faces=faces, advance=advance, spread=spread
    )
    review.run(root, source, out, out / REVIEW)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "candidate", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--advance", type=float, default=0.65)
    parser.add_argument("--spread", type=float, default=0.85)
    run(**vars(parser.parse_args()))
