"""r27.89 측면 반폭을 고정하고 정면의 턱·목 가림을 분리해 비교한다."""

import argparse

import numpy as np

from scripts import head_stack_polish as polish

fit = polish.fit
BASE = "r27.89"
ROWS = range(268, 351)
GAINS = (0.76, 0.84, 0.90, 0.95, 1.0)
CHECKS = (268, 310, 335, 342)
OCCLUSION = "occlusion.npz"


def split_ray(occupied):
    """전방은 큰 Z다. 최전방 연결 구간과 그 뒤에 가려진 마지막 셀을 반환한다."""
    z = np.flatnonzero(occupied)
    if not len(z):
        return None
    gaps = np.flatnonzero(np.diff(z) > 1)
    if not len(gaps):
        return int(z[0]), int(z[-1]), -1
    end = gaps[-1]
    return int(z[end + 1]), int(z[-1]), int(z[end])


def adjust(depth, width, front, side, gain):
    result = depth.copy()
    near_start, near_end, hidden_end = np.full((3, *depth.shape), -1, dtype=int)
    for y in ROWS:
        strength = gain * min(1, (y - ROWS.start + 1) / 7, (ROWS.stop - y) / 4)
        for x in np.flatnonzero(front[y]):
            ray = split_ray(side[y] & (width[y] >= abs(x - fit.MID)))
            if ray is None:
                continue
            start, end, hidden = ray
            near_start[y, x], near_end[y, x], hidden_end[y, x] = ray
            target = depth[y, x] + strength * (end - depth[y, x])
            # 분리된 목과 턱 사이에 가짜 깊이를 생성하지 않는다.
            result[y, x] = round(max(start, target) if hidden >= 0 else target)
    return result, (near_start, near_end, hidden_end)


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
    adjusted, rays = adjust(depth, width, front, side, GAINS[trial - 1])
    fields = adjusted, width
    return polish.export(
        folder, BASE, trial, (depth, width),
        [np.unique(v[v > 0]) for v in fields], front, side, fields,
        editable_rows=ROWS, checks=CHECKS, detail=CHECKS,
        slices=(268, 290, 310, 335, 342, 350),
        extra_arrays={OCCLUSION: dict(near_start=rays[0], near_end=rays[1], hidden_end=rays[2])},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("trial", type=int)
    args = parser.parse_args()
    print(run(args.revision, args.trial)["audit"]["status"])
