"""추출 전 깊이의 상위 레벨 집합을 따라 연결 영역 부모를 추적한다."""

import numpy as np
from scipy.ndimage import label

from scripts import head_full_panels as full


def owner(labels, xy):
    """등고선과 맞닿은 높은 쪽의 4방향 영역을 찾는다. 모호한 경로는 추측하지 않는다."""
    owners = set()
    for x in (np.floor(xy[:, 0]), np.ceil(xy[:, 0])):
        for y in (np.floor(xy[:, 1]), np.ceil(xy[:, 1])):
            owners.update(labels[y.astype(int), x.astype(int)].tolist())
    owners.discard(0)
    if len(owners) != 1:
        raise ValueError("경계의 상위 연결 영역이 모호합니다.")
    return owners.pop()


def lineage(field, mask, lines, front, levels):
    """같은 영역의 여러 경계와 구멍을 합치지 않고 ID별 조상 목록을 보존한다."""
    paths = {}
    previous = None
    previous_paths = {}
    for step, level in enumerate(levels, 1):
        labels, count = label(mask & (field > level))
        current = {}
        for component in range(1, count + 1):
            parent = ()
            if previous is not None:
                ids = np.unique(previous[labels == component])
                if len(ids) != 1 or not ids[0]:
                    raise ValueError("연결 영역의 부모가 유일하지 않습니다.")
                parent = previous_paths[int(ids[0])]
            current[component] = parent + ((step, component),)
        for line in lines:
            if line.raw != level:
                continue
            xy = line.xy.copy()
            if front:
                xy[:, 0] = full.MID - xy[:, 0]
            paths[line.name] = current[owner(labels, xy)]
        previous, previous_paths = labels, current
    if len(paths) != len(lines):
        raise ValueError("누락된 등고선 경로")
    return paths


def related(first, second):
    length = min(len(first), len(second))
    return first[:length] == second[:length]


def side_sequence(width, mask, lines, selected, helix):
    levels = np.unique(np.percentile(width[mask], np.linspace(1, 99, full.COUNT)))
    paths = lineage(width, mask, lines, False, levels)
    ear = set()
    for line in lines:
        if not related(paths[line.name], paths[selected]):
            continue
        x, y = np.rint(line.xy).astype(int).T
        if helix[y, x].all():
            ear.add(line.name)
    return paths, ear


def outer_interval(common):
    """정면 왼쪽 절반에서 귀 가지가 차지할 수 있는 가장 바깥 연속 구간."""
    cells = np.flatnonzero(common)
    if not cells.size:
        raise ValueError("가용 실루엣 구간이 없습니다.")
    edge = np.split(cells, np.flatnonzero(np.diff(cells) > 1) + 1)[0]
    return float(full.MID - edge[-1]), float(full.MID - edge[0])
