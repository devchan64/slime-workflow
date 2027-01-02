"""측면우선 두상의 둥근 목 마감부를 몸통 접합용 열린 경계로 교체한다."""

import argparse

import numpy as np

from scripts import head_stack_polish as polish

fit = polish.fit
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


def run(revision):
    root = fit.p.head.contract.STUDIO_PROJECT_ROOT / fit.p.head.PROJECT
    reviews = root / fit.p.head.REVIEWS
    folder = reviews / revision
    if not fit.p.overlay.REVISION.fullmatch(revision) or folder.exists() or folder.is_symlink():
        raise ValueError("미사용 검수 번호가 필요합니다.")
    with np.load(reviews / BASE / fit.HULL) as data:
        front, side = data["front"], data["side"]
        base = [data[key] for key in polish.stack.KEYS]
    fields = open_fields(base, front, side)
    for mask in (front, side):
        mask[END + 1:] = False
    levels = [np.unique(field[field > 0]) for field in fields]
    return polish.export(folder, BASE, 1, base, levels, front, side, fields,
                         editable_rows=range(ANCHOR + 1, len(front)), checks=(161, 263, 342, END - 1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    print(run(parser.parse_args().revision)["audit"])
