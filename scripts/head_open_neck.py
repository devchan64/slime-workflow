"""측면우선 두상의 둥근 목 마감부를 몸통 접합용 열린 경계로 교체한다."""

import argparse

import numpy as np

from scripts import head_stack_polish as polish

fit = polish.fit
OPEN_BASE = "r27.83"
BASE = "r27.79"
ANCHOR = 350
END = polish.a.NECK_ROW


def span(mask):
    indices = np.flatnonzero(mask)
    if len(indices) < 2 or np.any(np.diff(indices) != 1):
        raise ValueError("연속된 목 실루엣이 필요합니다.")
    return indices


def open_fields(fields, front, side):
    """Y350의 단면을 두 실루엣에 맞춰 연장한다. 입력 캐시와 상부는 유지한다."""
    depth, width = (field.copy() for field in fields)
    x0, z0 = span(front[ANCHOR]), span(side[ANCHOR])
    for y in range(ANCHOR + 1, END + 1):
        x, z = span(front[y]), span(side[y])
        depth[y] = width[y] = 0
        source = np.linspace(x0[0], x0[-1], len(x))
        profile = np.interp(source, x0, depth[ANCHOR, x0])
        depth[y, x] = np.interp(profile, z0[[0, -1]], z[[0, -1]]).round()
        # 중앙의 반 픽셀을 기준으로 양쪽 깊이를 동일하게 유지한다.
        depth[y, len(front) // 2:] = depth[y, :len(front) // 2][::-1]
        indices = np.linspace(z0[0], z0[-1], len(z)).round().astype(int)
        width[y, z] = width[ANCHOR, indices]
    for field in (depth, width):
        field[END + 1:] = 0
    return depth, width


def mapped_width(root, reference, side, front_limit):
    """측면 캐시에서 얻은 폭을 연결부 높이 범위와 기존 패널 레벨에 맞춘다."""
    masks, fields, _ = fit.p.source_masks(root, whole=True)
    rows = slice(ANCHOR, END + 1)
    if not np.array_equal(masks[fit.p.SIDE][rows], side[rows]):
        raise ValueError("측면 원화와 연결부 실루엣이 다릅니다.")
    measured = fit.p.head.half_width(masks[fit.p.SIDE], fields[fit.p.SIDE])
    result = reference.copy()
    levels = np.unique(reference[ANCHOR, side[ANCHOR]])
    midpoints = (levels[1:] + levels[:-1]) / 2
    for y in range(ANCHOR + 1, END + 1):
        idx = span(side[y])
        profile = measured[y, idx]
        if not np.isfinite(profile).all() or profile.max() <= 0:
            raise ValueError("측면 목 깊이를 확인하세요.")
        target = profile * levels[-1] / profile.max()
        weight = np.clip((idx - fit.MID + 16) / 24, 0, 1) * 0.55
        target += weight * (front_limit[y, idx] - target)
        blend = min(1, (y - ANCHOR) / 8)
        fitted = reference[y, idx] * (1 - blend) + target * blend
        result[y, idx] = levels[np.searchsorted(midpoints, fitted)]
    # 목을 통과하는 각 높이의 면적이 다음 행과 실제로 연결되는지 검사한다.
    for level in levels:
        cells = result[rows] >= level
        if not np.all(np.any(cells[1:] & cells[:-1], axis=1)):
            raise ValueError("목 연결부에서 측면 등고선이 끊겼습니다.")
    return result


def run(revision, *, use_cache=True):
    root = fit.p.head.contract.STUDIO_PROJECT_ROOT / fit.p.head.PROJECT
    reviews = root / fit.p.head.REVIEWS
    folder = reviews / revision
    if not fit.p.overlay.REVISION.fullmatch(revision) or folder.exists() or folder.is_symlink():
        raise ValueError("미사용 검수 번호가 필요합니다.")
    source = OPEN_BASE if use_cache else BASE
    with np.load(reviews / source / fit.HULL) as data:
        front, side = data["front"], data["side"]
        base = [data[key] for key in polish.stack.KEYS]
    fields = open_fields(base, front, side)
    if use_cache:
        limit = fit.reverse_depth(fields[0], front)
        fields = fields[0], mapped_width(root, fields[1], side, limit)
    for mask in (front, side):
        mask[END + 1:] = False
    levels = [np.unique(field[field > 0]) for field in fields]
    return polish.export(folder, source, 1, base, levels, front, side, fields,
                         editable_rows=range(ANCHOR + 1, len(front)), checks=(161, 263, 342, END - 1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--legacy", action="store_true")
    args = parser.parse_args()
    print(run(args.revision, use_cache=not args.legacy)["audit"])
