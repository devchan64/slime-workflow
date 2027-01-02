"""교점을 고정한 두상 등고선 반복 검수. 원본과 등록본은 수정하지 않는다."""

import csv
import json
import tempfile
from pathlib import Path

import numpy as np

from scripts import head_ear_panels as p
from scripts import head_full_panels as full
from scripts import head_panel_reach as reach

BASE = reach.BASE
LOCKED_RADII = (3,)
CSV = "recovered.csv"
RADII = (6, 14, 24)
ZONES = (reach.CROWN, reach.EAR)
ALL = "all"
EXISTING = "existing"


PROFILE_GRID = "profiles-90.png"
FOCUS_GRID = "focus-nine.png"


def highlight(old, new):
    """같은 좌표계의 두 검수본에서 이동한 선만 흰색과 금색으로 표시한다."""
    from PIL import ImageDraw

    sheet = full.grid(*new[:2]).point(lambda v: int(v * 0.55))
    draw = ImageDraw.Draw(sheet)
    for i, pitch in enumerate(p.overlay.PITCHES):
        for j, yaw in enumerate(p.overlay.YAWS):
            rot = full.Rotation.from_euler("yx", [yaw, pitch], degrees=True)
            center = full.SIZE * np.array([j + 0.5, i + 0.5])
            for curves, color in ((old[2], "white"), (new[2], p.GOLD)):
                for line in new[0][p.FRONT]:
                    name = line.name
                    if abs(old[2][name][0, 2] - new[2][name][0, 2]) < 1e-6:
                        continue
                    xyz = curves[name] - full.CENTER
                    xy = rot.apply(xyz * [-1, -1, 1])[:, :2] * [0.96, -0.96] + center
                    draw.line(list(map(tuple, xy)), fill=color, width=2)
    return sheet


def inputs(payload):
    source = payload.get("base", BASE)
    revision = payload.get("revision")
    radii = payload.get("radii", list(LOCKED_RADII if source == BASE else RADII))
    if not all(
        isinstance(v, str) and p.overlay.REVISION.fullmatch(v)
        for v in (source, revision)
    ):
        raise ValueError("검수 번호 확인 필요")
    if (
        not isinstance(radii, list)
        or not 1 <= len(radii) <= 5
        or any(type(v) is not int or not 1 <= v <= 50 for v in radii)
    ):
        raise ValueError("조정 폭은 1~50px 정수로 최대 5개입니다.")
    return source, revision, sorted(set(radii))


def measure(z, index, target, groups):
    delta = z[index] - target
    result = {}
    for key, q in groups.items():
        v = delta[q]
        result[key] = {
            "count": len(v),
            "ahead": int(sum(v > 0)),
            "mean": float(abs(v).mean()),
            "p90": float(np.percentile(abs(v), 90)),
        }
    return result


def regular_spacing(ratio):
    # 해법의 부동소수점 잔차로 경계값이 경고로 분류되는 것을 막는다.
    return p.SCALE_LOW - 1e-9 <= ratio <= p.SCALE_HIGH + 1e-9


def spacing_limits(payload):
    bounds = payload.get("spacingLimits", list(reach.DEFAULT_SPACING))
    if (
        not isinstance(bounds, list)
        or len(bounds) != 2
        or any(type(v) not in (int, float) for v in bounds)
        or not p.MIN_RATIO <= bounds[0] <= reach.DEFAULT_SPACING[0]
        or not reach.DEFAULT_SPACING[1] <= bounds[1] <= p.MAX_RATIO
    ):
        raise ValueError("간격 배율 하한과 상한을 확인하세요.")
    return tuple(bounds)


def sweep(
    lines, z, values, area, recovered, radii, ear_budget, spacing=reach.DEFAULT_SPACING
):
    index = np.repeat(np.arange(len(lines)), list(map(len, values)))
    target = np.concatenate(values)
    focus = recovered & np.isin(area, ZONES)
    existing = np.isfinite(target) & ~recovered
    protected = [
        np.where(mask, v, np.nan)
        for mask, v in zip(
            np.split(existing, np.cumsum(list(map(len, values)))[:-1]),
            values,
            strict=True,
        )
    ]
    groups = {name: recovered & (area == name) for name in (*ZONES, reach.BROW)}
    groups["existingEar"] = existing & (area == reach.EAR)
    groups.update({ALL: recovered, EXISTING: existing})
    if any(not q.any() for q in groups.values()):
        raise ValueError("교점 집합 확인 필요")
    trials = []
    best = z
    base = measure(z, index, target, groups)
    minimum = base[ALL]["mean"]
    selected = 0
    for radius in radii:
        candidate = reach.protected_fit(
            lines,
            z,
            protected,
            values,
            area,
            focus=focus,
            radius_limit=radius,
            ear_budget=ear_budget,
            spacing=spacing,
        )
        scores = measure(candidate, index, target, groups)
        safe = all(
            scores[k]["mean"]
            <= base[k]["mean"]
            + (ear_budget if k in ("existingEar", EXISTING) else 0)
            + 1e-6
            for k in groups
        )
        trials.append({"radius": radius, "scores": scores, "safe": safe})
        if safe and scores[ALL]["mean"] < minimum - 1e-6:
            selected = radius
            best = candidate
            minimum = scores[ALL]["mean"]
    return best, {
        "before": base,
        "trials": trials,
        "selected": selected,
        "after": measure(best, index, target, groups),
    }


def run(root, payload):
    from scripts import head_locked_spacing

    if head_locked_spacing.SCALE_KEY in payload and payload.get("base", BASE) != BASE:
        raise ValueError("정면 균일 배율은 r27.28에서만 지원합니다.")
    if "areaTrial" in payload:
        from scripts import head_area_panels

        if payload.get("base") != head_area_panels.BASE:
            raise ValueError("면적 실험 기준은 r27.45입니다.")
        return head_area_panels.run(root, payload.get("revision"), payload["areaTrial"])
    source, revision, radii = inputs(payload)
    reviews = root / p.head.REVIEWS
    base = reviews / source
    dest = reviews / revision
    if (
        root.name != p.head.PROJECT
        or reviews.is_symlink()
        or dest.exists()
        or dest.is_symlink()
    ):
        raise ValueError("측면우선 두상 프로젝트와 새 검수 번호를 확인하세요.")
    for folder in (base, *(reviews / r for r in p.INPUTS.values())):
        if folder.is_symlink() or any(
            (folder / name).is_symlink() for name in (p.TRACES, p.REPORT, p.head.CACHE)
        ):
            raise ValueError("연결된 자료는 지원하지 않습니다.")
    masks, fields, hashes = p.source_masks(root, whole=True)
    if hashes != json.loads((base / p.REPORT).read_text())["cacheHashes"]:
        raise ValueError("원화 캐시 변경")
    side = masks[p.SIDE]
    field = fields[p.FRONT]
    mask = masks[p.FRONT]
    front = full.traces((field + field[:, ::-1]) / 2, mask & mask[:, ::-1], True)
    # 기존 고정 패널을 재현하는 실험에서만 이전 하단 처리 방식을 사용한다.
    width = p.head.half_width(side, fields[p.SIDE], open_row=None)
    if source == reach.BASE:
        if len(radii) != 1:
            raise ValueError("r27.28은 후보마다 조정 폭 한 개를 지정하세요.")
        return head_locked_spacing.run(
            base,
            dest,
            hashes,
            front,
            width,
            side,
            radii[0],
            payload.get(head_locked_spacing.SCALE_KEY, 1),
        )
    expanded = reach.widen(width, side, mask, 1)
    with np.load(base / p.TRACES) as curves:
        z = np.array([curves[line.name][0, 2] for line in front])
        old = reach.panels(front, expanded, side, z)
        if set(old[2]) != set(curves.files) or any(
            not np.array_equal(curves[k], v) for k, v in old[2].items()
        ):
            raise ValueError("r27.30과 동일한 측면 패널이 필요합니다.")
    u, y = np.vstack([l.xy for l in front]).T
    area = reach.regions(y, u)
    prior = np.concatenate(reach.distances(front, full.overlap(width, side)))
    values = reach.distances(front, full.overlap(expanded, side))
    target = np.concatenate(values)
    recovered = np.isnan(prior) & np.isfinite(target)
    ear_budget = payload.get("earBudget", 0)
    if type(ear_budget) not in (int, float) or not 0 <= ear_budget <= 1:
        raise ValueError("귀 교점 허용량은 0~1px입니다.")
    spacing = spacing_limits(payload)
    fitted, report = sweep(
        front, z, values, area, recovered, radii, ear_budget, spacing
    )
    report["spacingLimits"] = spacing

    report["earBudget"] = ear_budget
    new = reach.panels(front, expanded, side, fitted)
    index = np.repeat(np.arange(len(front)), list(map(len, values)))
    edge = np.where(side, reach.X, 0).max(1)[y.round().astype(int)]
    ratios = [
        (fitted[j] - fitted[i]) / (front[j].initial - front[i].initial)
        for i, j in p.neighbors(front)
    ]
    warnings = [
        {"from": front[i].name, "to": front[j].name, "ratio": v}
        for (i, j), v in zip(p.neighbors(front), ratios, strict=True)
        if not regular_spacing(v)
    ]
    report["warnings"] = len(warnings)
    report.update(
        base=source,
        revision=revision,
        cacheHashes=hashes,
        changed=int(sum(abs(fitted - z) > 1e-6)),
        spacing=[min(ratios), max(ratios)],
        outside=[
            int(sum((heights[index] > edge) & recovered)) for heights in (z, fitted)
        ],
    )
    for row, prev in zip(new[3][: len(front)], z, strict=True):
        row["base"] = prev
    data = {
        "rows": new[3],
        "previous": old[3],
        "warnings": warnings,
        "center": full.CENTER.tolist(),
        "scale": 0.9,
        "whole": True,
        "profiles": True,
    }
    html = (
        Path(p.__file__)
        .with_name(p.TEMPLATE)
        .read_text()
        .replace("귀 등고선 검수", full.TITLE)
        .replace("__PANEL_DATA__", json.dumps(data, allow_nan=False))
    )
    with tempfile.TemporaryDirectory(dir=reviews) as tmp:
        folder = Path(tmp)
        with (folder / CSV).open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["line", "zone", "x", "y", "side", "before", "after"])
            for i in np.flatnonzero(recovered):
                j = index[i]
                writer.writerow(
                    [
                        front[j].name,
                        area[i],
                        full.MID - u[i],
                        y[i],
                        target[i],
                        z[j],
                        fitted[j],
                    ]
                )
        full.grid(*old[:2]).save(folder / p.BEFORE)
        full.grid(*new[:2]).save(folder / p.AFTER)
        profiles = full.Image.new("RGB", (full.SIZE * 2, full.SIZE * 2), p.DARK)
        for i, panels in enumerate((old, new)):
            profiles.paste(
                full.grid(*panels[:2], yaws=(-90, 90), pitches=(0,)), (0, i * full.SIZE)
            )
        profiles.save(folder / PROFILE_GRID)
        highlight(old, new).save(folder / FOCUS_GRID)
        np.savez_compressed(folder / p.TRACES, **new[2])
        (folder / p.VIEWER).write_text(html)
        (folder / p.REPORT).write_text(json.dumps(report, indent=2, allow_nan=False))
        folder.rename(dest)
    return report


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--base", default=BASE)
    parser.add_argument("--front-scale", type=float)
    parser.add_argument("--radii", nargs="+", type=int)
    parser.add_argument("--ear-budget", type=float, default=0)
    parser.add_argument(
        "--spacing-limits", type=float, nargs=2, default=list(reach.DEFAULT_SPACING)
    )
    args = parser.parse_args()
    print(
        json.dumps(
            run(
                p.head.contract.STUDIO_PROJECT_ROOT / p.head.PROJECT,
                {
                    "base": args.base,
                    **(
                        {"frontScale": args.front_scale}
                        if args.front_scale is not None
                        else {}
                    ),
                    "revision": args.revision,
                    "radii": args.radii
                    or list(LOCKED_RADII if args.base == BASE else RADII),
                    "earBudget": args.ear_budget,
                    "spacingLimits": args.spacing_limits,
                },
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
