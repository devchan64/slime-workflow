"""r27.54의 귀 하단 단차만 조정하고 보존 구간과 국소 단층을 함께 검사한다."""

import argparse
import json
import tempfile
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d

from scripts import head_section_fit as fit
from scripts import head_section_stack as stack

BASE = "r27.54"
CHECKS = (161, 263, 342, 386)
LOCAL = tuple(range(255, 268))
GAIN = (0.2, 0.4, 0.6, 0.8, 1.0)
DETAIL = "local-stack.png"
a = fit.a
p = fit.p
r = fit.r


def adjust(base, prior, levels, front, gain):
    output = []
    y = r.Y
    taper = np.clip((y - 254) / 8, 0, 1) * np.clip((268 - y) / 4, 0, 1)
    weight = taper * taper * (3 - 2 * taper)
    for i, (field, ref) in enumerate(zip(base, prior, strict=True)):
        axis = abs(r.X - fit.MID) if i == 0 else r.X
        band = (axis > 93) & (axis < 122) if i == 0 else (axis >= 140) & (axis <= 195)
        valid = (field > 0) & (ref > 0)
        # 빈 공간을 깊이 0인 표면으로 평균하지 않는다.
        target = gaussian_filter1d(np.where(valid, ref, 0), 1.4, axis=0) / np.maximum(
            gaussian_filter1d(valid.astype(float), 1.4, axis=0), 1e-9
        )
        mixed = field + weight * gain * (target - field)
        region = band & valid & (weight > 0)
        result = field.copy()
        for row in LOCAL:
            allowed = levels[i]
            if i:
                allowed = allowed[
                    np.any(
                        abs(
                            np.arange(len(front))[front[row], None]
                            - (fit.MID - allowed)
                        )
                        <= 0.5,
                        axis=0,
                    )
                ]
            result[row, region[row]] = fit.snap(mixed[row, region[row]], allowed)
        output.append(result)
    # 귀 아래 볼 쪽 반폭은 같은 높이의 정면 깊이로 제한적인 상호 정합을 한다.
    depth, width = output
    inverse = fit.reverse_depth(depth, front)
    blend = (
        np.clip((r.X - 197) / 23, 0, 1)
        * np.clip((310 - r.X) / 40, 0, 1)
        * np.sin(np.pi * np.clip((y - 254) / 14, 0, 1)) ** 2
    )
    active = (width > 0) & (inverse > 0) & (blend > 0) & (y > 254) & (y < 268)
    width[active] = fit.snap(
        (width + 0.32 * gain * blend * np.clip(inverse - width, -12, 12))[active],
        levels[1],
    )
    return output


def measures(fields, front, side, checks=CHECKS):
    rows, scan = stack.inspect(fields, list(checks))
    neighborhood = [v for v in scan if v["y"] in range(254, 268)]
    peaks = {key: max(v[key]["max"] for v in neighborhood) for key in stack.KEYS}

    def score(y):
        _, f, s = fit.cut(fields, front, side, y)
        start = len(front) // 2
        return float((f & s)[start:].sum() / (f | s)[start:].sum())

    return {
        "jumps": rows,
        "peaks": peaks,
        "mean": float(np.mean([score(y) for y in fit.DEFAULT_ROWS])),
        "local": float(np.mean([score(y) for y in LOCAL])),
        "localCuts": [score(y) for y in LOCAL],
    }


def run(root, revision, trial):
    reviews = root / p.head.REVIEWS
    if not p.overlay.REVISION.fullmatch(revision) or trial not in range(1, 6):
        raise ValueError("새 검수 번호와 회차를 확인하세요.")
    folder = reviews / revision
    if folder.exists() or folder.is_symlink():
        raise FileExistsError(folder)
    base, levels = fit.restore(reviews / BASE, (414, 414))
    prior, _ = fit.restore(reviews / fit.BASE, (414, 414))
    with np.load(reviews / BASE / fit.HULL) as data:
        front, side = data["front"], data["side"]
        for key, v in zip(stack.KEYS, base, strict=True):
            if not np.array_equal(data[key], v):
                raise ValueError("기준 단면 불일치")
    fitted = adjust(base, prior, levels, front, GAIN[trial - 1])
    return export(folder, BASE, trial, base, levels, front, side, fitted)


def export(folder, source, trial, base, levels, front, side, fitted, *, editable_rows=LOCAL, checks=CHECKS,
           slices=(258, 261, 262, 263, 264, 265), detail=(259, 261, 263, 265), extra_arrays=None):
    fr, fp, fl, _ = fit.project_sections(fitted[0], front, levels[0], p.FRONT, side)
    sr, sp, sl, _ = fit.project_sections(fitted[1], side, levels[1], p.SIDE, front)
    rows = fr + sr
    bits = {**fp, **sp}
    actual = fit.visible(rows, bits, front.shape)
    for original, new in zip(base, actual, strict=True):
        if not np.array_equal(
            original[~np.isin(np.arange(len(front)), editable_rows)],
            new[~np.isin(np.arange(len(front)), editable_rows)],
        ):
            raise ValueError("보호 행 변경")
    report = {
        "base": source,
        "revision": folder.name,
        "trial": trial,
        "before": measures(base, front, side, checks),
        "after": measures(actual, front, side, checks),
    }
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        dest = Path(tmp)
        report["audit"] = a.audit(rows, bits, front, side, dest)
        np.savez_compressed(
            dest / fit.HULL, front=front, side=side, depth=actual[0], width=actual[1]
        )
        np.savez_compressed(dest / a.AREAS, **bits)
        fit.sheet(base, actual, front, side, slices)[0].save(
            dest / fit.SLICES
        )
        stack.draw_stack(actual, checks).save(dest / stack.STACK)
        stack.draw_stack(actual, detail).save(dest / DETAIL)
        a.plot(fl, sl).save(dest / p.AFTER)
        a.plot(fl, sl, True).save(dest / a.PROFILES)
        html = (
            Path(a.__file__)
            .with_name(a.TEMPLATE)
            .read_text()
            .replace("__DATA__", json.dumps(rows, separators=(",", ":")))
        )
        (dest / p.VIEWER).write_text(html)
        (dest / p.REPORT).write_text(json.dumps(report, indent=2, allow_nan=False))
        for name, arrays in (extra_arrays or {}).items():
            if Path(name).name != name or (dest / name).exists():
                raise ValueError("부가 자료 이름을 확인하세요.")
            np.savez_compressed(dest / name, **arrays)
        dest.rename(folder)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("trial", type=int)
    args = parser.parse_args()
    print(
        run(
            p.head.contract.STUDIO_PROJECT_ROOT / p.head.PROJECT,
            args.revision,
            args.trial,
        )["after"]
    )
