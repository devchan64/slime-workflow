"""귀 아래와 볼이 이어지는 단면을 기준 단면과 참고 굴곡에 맞춰 조정한다."""

import numpy as np
from scipy.ndimage import gaussian_filter

from scripts import head_section_fit as fit

BASE = "r27.61"
GUIDED_BASE="r27.67"
REFERENCE="r27.64"
GUIDED_STRENGTHS=(.45,.55,.65,.75,.85)
STRENGTHS = (0.15, 0.25, 0.35, 0.45, 0.55)
START = 255
STOP = 268


def path(source, desired, choices, reference=None):
    """두 행을 상태로 보존해 이산 2차 차분과 목표 변위의 합을 최소화한다."""
    cost = np.zeros((1, 1))
    links = []
    for i in range(2, len(source)):
        a, b, c = choices[i - 2 : i + 1]
        curvature = c - 2 * b[:, None] + a[:, None, None]
        valid = source[i - 2 : i + 1].min() > 0
        energy = cost[:, :, None] + (
            1.7 * curvature**2 if valid else np.zeros_like(curvature)
        )
        if valid and reference is not None and reference[i-2:i+1].min()>0:
            # 기준의 절대 위치는 복사하지 않고 기울기 변화만 참고한다.
            bend=reference[i]-2*reference[i-1]+reference[i-2]
            energy+=10*(curvature-.25*bend)**2
        links.append(energy.argmin(axis=0))
        cost = energy.min(axis=0) + (c - desired[i]) ** 2 + 0.16 * (c - source[i]) ** 2
        if min(source[i - 1 : i + 1]) > 0:
            excess = abs(c - b[:, None]) - max(3.5, abs(source[i] - source[i - 1]))
            cost += 15 * np.maximum(excess, 0) ** 2
    indices = [0] * len(source)
    for i in range(len(source) - 1, 1, -1):
        indices[i - 2] = links[i - 2][indices[i - 1], indices[i]]
    return np.array([v[j] for v, j in zip(choices, indices, strict=True)])


def adjust(base, levels, front, side, strength, reference=None):
    depth, width = base
    target = fit.full.overlap(width, side)
    inverse = fit.reverse_depth(depth, front)
    result = []
    for axis, (field, other, limit) in enumerate(
        ((depth, target, side), (width, inverse, front))
    ):
        delta = np.where(
            np.isfinite(other) & (other > 0) & (field > 0), other - field, 0
        )
        guide = gaussian_filter(np.clip(delta, -16, 16), 1.4)
        out = field.copy()
        horizontal = np.arange(len(front))
        allowed = {}
        for y in range(START, STOP):
            grid = levels[axis]
            coord = fit.MID - grid if axis else grid
            allowed[y] = grid[
                np.any(abs(horizontal[limit[y], None] - coord) <= 0.5, axis=0)
            ]
        end=(322 if axis else 163) if reference is None else (334 if axis else 178)
        for x in range(140 if axis else 82,end):
            # 볼 쪽 정합이 귀 뒤 가림 영역까지 퍼지지 않게 한다.
            blend = (
                np.clip((x - 190) / 28, 0, 1) if axis else np.clip((x - 98) / 25, 0, 1)
            )
            blend *= np.clip((end - x) / 18, 0, 1)
            source = field[START - 2 : STOP + 2, x]
            desired = source.copy()
            choices = []
            for i, v in enumerate(source):
                y = START - 2 + i
                if y not in allowed or v <= 0:
                    choices.append(np.array([v]))
                    continue
                taper = np.sin(np.pi * (y - START + 1) / (STOP - START + 1)) ** 2
                if reference is not None:
                    taper=np.sqrt(taper)
                desired[i] += strength * blend * taper * guide[y, x]
                choices.append(allowed[y][abs(allowed[y] - v) <= 9])
            curve=None if reference is None else reference[axis][START-2:STOP+2,x]
            out[START:STOP, x] = path(source, desired, choices,curve)[2:-2]
        if not axis:
            out[:, len(front) // 2 :] = out[:, : len(front) // 2][:, ::-1]
        result.append(out)
    return result


def variation(fields):
    values = []
    for axis, field in enumerate(fields):
        band = (
            field[START - 2 : STOP + 2, 82:163]
            if axis == 0
            else field[START - 2 : STOP + 2, 140:322]
        )
        valid = (band[:-2] > 0) & (band[1:-1] > 0) & (band[2:] > 0)
        values.append(float(abs(np.diff(band, n=2, axis=0)[valid]).mean()))
    return values


def run(root, revision, trial, *, guided=False):
    from scripts import head_stack_polish as polish

    if not fit.p.overlay.REVISION.fullmatch(revision) or trial not in range(1, 6):
        raise ValueError("검수 번호와 회차를 확인하세요.")
    reviews = root / fit.p.head.REVIEWS
    folder = reviews / revision
    if folder.exists() or folder.is_symlink():
        raise FileExistsError(folder)
    source=GUIDED_BASE if guided else BASE
    base, levels = fit.restore(reviews / source, (414, 414))
    with np.load(reviews / source / fit.HULL) as data:
        front, side = data["front"], data["side"]
        for key, field in zip(polish.stack.KEYS, base, strict=True):
            if not np.array_equal(data[key], field):
                raise ValueError("기준 단면 불일치")
    reference=None
    strengths=STRENGTHS
    if guided:
        reference,_=fit.restore(reviews/REFERENCE,front.shape)
        strengths=GUIDED_STRENGTHS
        levels=[np.unique(np.r_[levels[0],np.arange(196,336)]),np.unique(np.r_[levels[1],np.arange(18,123)])]
    fields = adjust(base, levels, front, side, strengths[trial - 1],reference)
    if guided:
        levels=[np.unique(v[v>0]) for v in fields]
    return polish.export(folder, source, trial, base, levels, front, side, fields)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("trial", type=int)
    parser.add_argument("--guided",action="store_true")
    args = parser.parse_args()
    print(
        run(
            fit.p.head.contract.STUDIO_PROJECT_ROOT / fit.p.head.PROJECT,
            args.revision,
            args.trial, guided=args.guided,
        )
    )
