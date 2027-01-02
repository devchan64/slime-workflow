"""r27.28의 코와 귀 접촉선 고정 후 양 시점 연결선의 간격만 반복 정합한다."""

import argparse
import hashlib
import itertools
import json
import tempfile
from pathlib import Path

import numpy as np
from scipy.optimize import linprog
from scipy.spatial import cKDTree

from scripts import head_contour_sequence as sequence
from scripts import head_locked_spacing as lock
from scripts import head_panel_neck as neck
from scripts import head_peak_alignment as peak

p = lock.p
full = lock.full
KEYS = ("F105", "S063")
STEPS = 5
MIN_STEP = 0.01
RELAX = 0.55
EXCLUDED_MARGIN = 1.0


def bounds(line, mask, front, ear=()):
    """투영 구간의 모든 정수 행을 검사한다. 한 행보다 짧으면 최근접 행을 쓴다."""
    y = line.xy[:, 1]
    rows = np.arange(int(np.rint(y.min())), int(np.rint(y.max())) + 1)
    if front:
        left, right = p.limits(mask, p.SIDE)
        low = float(left[rows].max())
        high = float(right[rows].min())
        # 턱과 목 사이의 빈 공간으로 이어지는 상한은 실제 공통 셀까지 낮춘다.
        common = np.flatnonzero(mask[rows].all(axis=0))
        if not len(common):
            raise ValueError("공통 투영 구간이 없습니다.")
        high = min(high, float(common[-1]))
        gaps = np.flatnonzero(np.diff(common) > 1)
        if len(gaps):
            low = float(common[gaps[-1] + 1])
    else:
        low = 0.0
        high = float(peak.half_extent(mask)[rows].min())
        # 귀와 두상 사이의 빈 열은 통과할 수 없다. 최고선은 외측 섬에 접촉한다.
        common = mask[rows, : len(mask) // 2].all(axis=0)
        if line.name in ear:
            low, high = sequence.outer_interval(common)
        elif line.name not in KEYS and not common.all():
            high = min(high, full.MID - np.flatnonzero(~common)[-1] - 1)
        if not np.isfinite(high) or high < 0 or not common[round(full.MID - high)]:
            raise ValueError("정면 실루엣 안의 접촉점을 확인하세요.")
    if not np.isfinite(high) or high < low:
        raise ValueError("교차 실루엣이 비었습니다.")
    return low, high


def order(lines, z, front):
    """서로 다른 기준 높이의 순서를 유지하고 정면의 대칭 경로를 묶는다."""
    groups = [np.where(np.round(z, 7) == v)[0] for v in np.unique(np.round(z, 7))]
    for before, after in itertools.pairwise(groups):
        for i in before:
            for j in after:
                yield i, j, MIN_STEP
    if front:
        for i, j, low, high in lock.constraints(lines, z):
            if low == high == 0:
                yield i, j, 0
                yield j, i, 0
            elif np.isfinite(high):
                yield i, j, MIN_STEP


def validate_ear_contact(curves, evidence, mask):
    """정점 후보에서 탈락한 선의 재접촉을 독립적으로 검사한다."""
    selected = evidence["selected"]
    if set(peak.extremes(curves, peak.SIDE_KEY, 0)) != {selected}:
        raise ValueError("측면 최고선 변경 또는 중복")
    outer = peak.half_extent(mask)
    clearance = {}
    for name in [selected, *evidence["excluded"]]:
        curve = curves[name]
        y = np.rint(curve[:, 1]).astype(int)
        if y.min() < 0 or y.max() >= len(mask):
            raise ValueError("검사 범위 밖의 측면 경로")
        gap = float(outer[y.min() : y.max() + 1].min() - curve[0, 0])
        if not np.isfinite(gap):
            raise ValueError("대응 실루엣이 없습니다.")
        if name == selected:
            if abs(gap) > lock.EPS:
                raise ValueError("귀 최고선 접촉 누락")
        elif gap < EXCLUDED_MARGIN - lock.EPS:
            raise ValueError(f"{name} 제외선 외곽 재접촉")
        clearance[name] = gap
    return clearance


def problem(lines, z, mask, front, excluded=(), paths=None, ear=()):
    limits = [bounds(line, mask, front, ear) for line in lines]
    fixed = [
        (hi, hi)
        if line.name in KEYS
        else (lo, hi - EXCLUDED_MARGIN if line.name in excluded else hi)
        for line, (lo, hi) in zip(lines, limits, strict=True)
    ]
    pairs = list(order(lines, z, front))
    neighbors = p.neighbors(lines)
    if paths:
        # 분기한 가지 사이에는 높이 순서가 없다. 동일 가지의 모든 조상과 순서를 대조한다.
        def related(i, j):
            return sequence.related(paths[lines[i].name], paths[lines[j].name])

        pairs = [
            (i, j, MIN_STEP)
            for i in range(len(z))
            for j in range(len(z))
            if len(paths[lines[i].name]) < len(paths[lines[j].name]) and related(i, j)
        ]
        neighbors = [(i, j) for i, j in neighbors if related(i, j)]
        direct = [
            (i, j)
            for i, j, _ in pairs
            if len(paths[lines[j].name]) == len(paths[lines[i].name]) + 1
            and len([l for l in lines if paths[l.name] == paths[lines[i].name]]) == 1
            and len([l for l in lines if paths[l.name] == paths[lines[j].name]]) == 1
        ]
        neighbors = sorted(set(neighbors).union(direct))
    n = len(z)
    eye = np.eye(n)
    matrix = np.array([eye[i] - eye[j] for i, j, _ in pairs])
    rhs = -np.array([v for _, _, v in pairs])
    result = linprog(np.zeros(n), A_ub=matrix, b_ub=rhs, bounds=fixed)
    if not result.success:
        if result.status == 2 and ear and not paths:
            raise ValueError(
                "귀 외측 구간과 전체 높이 순서를 동시에 만족할 수 없습니다. --branch-review로 분기별 검수하세요."
            )
        raise ValueError(result.message)
    return fixed, matrix, rhs, neighbors


def optimize(lines, base, problem_data, target, front):
    """접촉과 순서를 강제하고, 인접 레이어 간격 변화와 대응 오차를 함께 줄인다."""
    from scipy.sparse import eye, hstack, vstack

    fixed, order_matrix, rhs, neighbors = problem_data
    identity = np.eye(len(lines))
    differences = np.array([identity[j] - identity[i] for i, j in neighbors])
    original = differences @ np.array([line.initial for line in lines])
    floor = 0.4 if front else lock.MIN_RATIO
    design = np.vstack([identity, identity, differences])
    goals = np.r_[target, base, differences @ base]
    weights = np.r_[
        np.ones(len(base)), np.full(len(base), 0.15), 0.3 / np.sqrt(original)
    ]
    slack = -eye(len(goals))
    matrix = vstack(
        [
            hstack([design, slack]),
            hstack([-design, slack]),
            np.hstack(
                [
                    np.vstack([order_matrix, -differences]),
                    np.zeros((len(rhs) + len(original), len(goals))),
                ]
            ),
        ]
    )
    limits = np.r_[goals, -goals, rhs, -floor * original]
    result = linprog(
        np.r_[np.zeros(len(lines)), weights],
        A_ub=matrix,
        b_ub=limits,
        bounds=fixed + [(0, None)] * len(goals),
    )
    if not result.success:
        raise ValueError(result.message)
    values = result.x[: len(lines)]
    if np.any(order_matrix @ values > rhs + lock.EPS):
        raise ValueError("등고선 순서 위반")
    return values


def points(lines, heights, front):
    group = p.FRONT if front else p.SIDE
    return [p.points(group, l, z) for l, z in zip(lines, heights, strict=True)]


def correspond(clouds, levels, front):
    """오른쪽 공통 전방만 비교한다. 뒤통수의 미관측 부분은 최적화에서 제외한다."""
    other = np.vstack(clouds[not front])
    other = other[(other[:, 0] >= 0) & (other[:, 2] >= full.MID)]
    tree = cKDTree(other)
    axis = 2 if front else 0
    targets = levels[front].copy()
    errors = []
    for i, cloud in enumerate(clouds[front]):
        sample = cloud[(cloud[:, 0] >= 0) & (cloud[:, 2] >= full.MID)]
        if not len(sample):
            continue
        distances, index = tree.query(sample)
        errors.extend(distances)
        targets[i] += RELAX * np.median(other[index, axis] - levels[front][i])
    return targets, float(np.mean(errors))


def panels(lines, heights):
    lateral = lines[False]
    mirror = [
        p.Line(full.MIRROR + l.name, "반대 측면", -l.raw, -l.initial, l.xy, None, None)
        for l in lateral
    ]
    groups = {p.FRONT: lines[True], p.SIDE: lateral + mirror}
    levels = {p.FRONT: heights[True], p.SIDE: np.r_[heights[False], -heights[False]]}
    curves = {
        l.name: p.points(key, l, z)
        for key, items in groups.items()
        for l, z in zip(items, levels[key], strict=True)
    }
    return groups, levels, curves


def check_masks(curves, front_mask, side_mask):
    for name, points3 in curves.items():
        front = name.startswith(lock.FRONT_KEY)
        mask = side_mask if front else front_mask
        col = points3[:, 2] if front else full.MID - points3[:, 0]
        y = np.rint(points3[:, 1]).astype(int)
        x = np.rint(col).astype(int)
        if (
            np.any((y < 0) | (y >= mask.shape[0]))
            or np.any((x < 0) | (x >= mask.shape[1]))
            or not mask[y, x].all()
        ):
            raise ValueError(f"{name} 실루엣 초과")


def validate(original, saved, problems, lines, heights):
    if lock.fingerprints(saved) != lock.fingerprints(original):
        raise ValueError("평면 형상 변경")
    for front in (True, False):
        fixed, matrix, rhs, _ = problems[front]
        values = heights[front]
        if np.any(matrix @ values > rhs + lock.EPS):
            raise ValueError("순서 역전")
        for l, z, (lo, hi) in zip(lines[front], values, fixed, strict=True):
            if not lo - lock.EPS <= z <= hi + lock.EPS:
                raise ValueError("외곽 또는 고정점 위반")
            if not np.all(saved[l.name][:, 2 if front else 0] == z):
                raise ValueError("저장 높이 변경")
            if not front and not np.all(saved[full.MIRROR + l.name][:, 0] == -z):
                raise ValueError("반사 높이 변경")


def save(folder, original, panels_data, report, problems, lines, heights):
    groups, levels, curves = panels_data
    validate(original, curves, problems, lines, heights)
    report["sideDepth"] = p.INPUTS[p.SIDE]
    report["neckCut"] = neck.neck.END
    report["neckEnds"] = neck.verify(curves)
    np.savez_compressed(folder / p.TRACES, **curves)
    with np.load(folder / p.TRACES) as archive:
        saved = dict(archive)
    validate(original, saved, problems, lines, heights)
    if neck.verify(saved) != report["neckEnds"] or any(
        not np.array_equal(saved[key], curve) for key, curve in curves.items()
    ):
        raise ValueError("목 연결부 저장 검증 실패")
    report["verifiedHash"] = lock.signature(lock.fingerprints(saved))
    write_review(folder, original, saved, groups, levels, report)


def write_review(folder, original, saved, groups, levels, report):
    rows = []
    for name, xyz in saved.items():
        front = name.startswith(lock.FRONT_KEY)
        axis = 2 if front else 0
        rows.append(
            {
                "id": name,
                "region": p.FRONT if front else p.SIDE,
                "xy": xyz[:, [2 - axis, 1]].tolist(),
                "base": original[name][0, axis],
                "height": xyz[0, axis],
            }
        )
    payload = {
        "rows": rows,
        "warnings": [],
        "whole": True,
        "profiles": True,
        "scale": 0.9,
        "center": full.CENTER.tolist(),
        "locked": True,
    }
    html = (
        Path(p.__file__)
        .with_name(p.TEMPLATE)
        .read_text()
        .replace(lock.SOURCE_TITLE, full.TITLE)
    )
    (folder / p.VIEWER).write_text(
        html.replace(lock.TEMPLATE_DATA, json.dumps(payload, allow_nan=False))
    )
    full.grid(groups, levels).save(folder / p.AFTER)
    full.grid(groups, levels, yaws=(-90, 90), pitches=(0,)).save(folder / lock.PROFILE)
    (folder / p.REPORT).write_text(json.dumps(report, indent=2, allow_nan=False))


def run(root, revision, *, branch_review=False):
    from scripts import head_raw_spacing as raw

    if branch_review:
        raise ValueError("가공 반폭의 분기 검수는 과거 실험입니다.")
    return raw.run(root, {raw.REVISION: revision})


def historical_run(root, revision, *, branch_review=False):
    reviews = root / p.head.REVIEWS
    if (
        root.name != p.head.PROJECT
        or not p.overlay.REVISION.fullmatch(revision)
        or reviews.is_symlink()
    ):
        raise ValueError("프로젝트 또는 검수 번호 오류")
    prefix, number = revision.rsplit(".", 1)
    destinations = [reviews / f"{prefix}.{int(number) + i}" for i in range(STEPS)]
    if any(d.exists() or d.is_symlink() for d in destinations):
        raise FileExistsError("미사용 연속 검수 번호가 필요합니다.")
    source = reviews / lock.BASE / p.TRACES
    if hashlib.sha256(source.read_bytes()).hexdigest() != lock.SOURCE_SHA:
        raise ValueError("기준 파일 변경")
    with np.load(source) as archive:
        original = dict(archive)
    neck.verify_source(root)
    masks, fields, hashes = p.source_masks(root, whole=True)
    if hashes != json.loads((source.parent / p.REPORT).read_text())["cacheHashes"]:
        raise ValueError("캐시 변경")
    f = masks[p.FRONT]
    f = f & f[:, ::-1]
    s = masks[p.SIDE]
    a = fields[p.FRONT]
    width = p.head.half_width(s, fields[p.SIDE], open_row=None)
    evidence = peak.inspect_ear(reviews, original, s, width)
    if evidence["selected"] not in KEYS:
        raise ValueError("원본과 다른 귀 최고선입니다.")
    lines = {
        True: full.traces((a + a[:, ::-1]) / 2, f, True),
        False: full.traces(width, s, False),
    }
    base = {
        k: np.array([original[l.name][0, 2 if k else 0] for l in items])
        for k, items in lines.items()
    }
    lock.verify(original, panels(lines, base)[2])
    paths, ear = sequence.side_sequence(
        width, s, lines[False], evidence["selected"], p.ear.helix()
    )
    problems = {
        True: problem(lines[True], base[True], s, True),
        False: problem(
            lines[False],
            base[False],
            f,
            False,
            evidence["excluded"],
            paths if branch_review else None,
            ear,
        ),
    }
    levels = {k: optimize(lines[k], base[k], problems[k], base[k], k) for k in lines}
    with tempfile.TemporaryDirectory(dir=reviews) as tmp:
        for i, dest in enumerate(destinations, 1):
            folder = Path(tmp) / dest.name
            folder.mkdir()
            clouds = {k: points(lines[k], levels[k], k) for k in lines}
            targets = {k: correspond(clouds, levels, k)[0] for k in lines}
            levels = {
                k: optimize(lines[k], base[k], problems[k], targets[k], k)
                for k in lines
            }
            clouds = {k: points(lines[k], levels[k], k) for k in lines}
            errors = [correspond(clouds, levels, k)[1] for k in lines]
            report = {
                "base": lock.BASE,
                "revision": dest.name,
                "trial": i,
                "cacheHashes": hashes,
                "shapeHash": lock.signature(lock.fingerprints(original)),
                "errors": errors,
            }
            report["branchReview"] = branch_review
            report["sideLineage"] = paths
            report["earBranch"] = sorted(ear)
            panel_data = panels(lines, levels)
            check_masks(panel_data[2], f, s)
            report["earEvidence"] = evidence
            report["clearancePx"] = validate_ear_contact(panel_data[2], evidence, f)
            report.update(
                outside=0,
                anchors={
                    key: float(
                        panel_data[2][key][
                            0, 2 if key.startswith(lock.FRONT_KEY) else 0
                        ]
                    )
                    for key in KEYS
                },
            )
            save(folder, original, panel_data, report, problems, lines, levels)
            # 임시 폴더에서 다시 읽고 독립 검사까지 끝낸 뒤에만 검수본을 공개한다.
            with np.load(folder / p.TRACES, allow_pickle=False) as archive:
                saved = dict(archive)
            check_masks(saved, f, s)
            if validate_ear_contact(saved, evidence, f) != report["clearancePx"]:
                raise ValueError("저장 후 외곽 여유 변경")
            print(dest.name, errors)
        for dest in destinations:
            (Path(tmp) / dest.name).rename(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--branch-review", action="store_true")
    args = parser.parse_args()
    run(
        p.head.contract.STUDIO_PROJECT_ROOT / p.head.PROJECT,
        args.revision,
        branch_review=args.branch_review,
    )


def spread_branch(
    lines, heights, problem_data, paths, start, pivot, tip, peak_name, weight
):
    """공통 조상은 레벨별로 같은 양만큼 이동하고 다른 가지와 최고선은 고정한다."""
    from scipy.optimize import LinearConstraint, minimize

    fixed, matrix, rhs, neighbors = problem_data
    names = [line.name for line in lines]
    first, last = len(paths[start]), len(paths[pivot])
    route = paths[peak_name]
    if not (
        first < last
        and len(paths[tip]) == last + 1
        and len(route) == last + 2
        and all(sequence.related(paths[key], route) for key in (start, pivot, tip))
    ):
        raise ValueError("연속된 조상과 최고선 경로를 확인하세요.")
    basis = np.zeros((len(lines), last - first + 2))
    for i, name in enumerate(names):
        step = len(paths[name])
        if first <= step <= last and sequence.related(paths[name], route):
            basis[i, step - first] = 1
    basis[names.index(tip), -1] = 1
    lower, upper = np.array(fixed).T
    identity = np.eye(len(lines))
    edge = np.array([identity[j] - identity[i] for i, j in neighbors])
    original = np.array([line.initial for line in lines])
    constraints = np.vstack([matrix, identity, -identity, -edge])
    limits = (
        np.r_[rhs, upper, -lower, -lock.MIN_RATIO * (edge @ original)]
        - constraints @ heights
    )
    active = constraints @ basis
    keep = np.any(active != 0, axis=1)
    bound = LinearConstraint(active[keep], -np.inf, limits[keep])
    ids = [names.index(key) for key in (pivot, tip, peak_name)]

    def loss(delta):
        gaps = np.diff(heights[ids] + basis[ids] @ delta)
        increments = np.diff(np.r_[0, delta[:-1]])
        return np.sum(increments**2) + weight * np.sum(gaps**2)

    result = minimize(
        loss,
        np.zeros(basis.shape[1]),
        method="SLSQP",
        constraints=[bound],
        options={"ftol": 1e-10},
    )
    if not result.success or np.any(active @ result.x > limits + lock.EPS):
        raise ValueError("분산 간격 제약 위반")
    return heights + basis @ result.x
