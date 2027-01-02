"""정면과 측면의 독립 평면에서 공통 관측 구간의 수평 단면을 계산한다."""

import numpy as np

from scripts import head_raw_spacing as raw


def metrics(packed, positions, initial, neighbors):
    """정면 시작 깊이부터 관측된 각 축의 가장 먼 경계까지 채운 단면을 대조한다."""
    size = raw.head.SIZE
    start = int(raw.FRONT_START)
    front, side = np.full((2, size, size), -1.0)
    ratios = []
    for n, z in positions.items():
        cells = np.unpackbits(packed[n], axis=1, count=size).astype(bool)
        surface = front if n.startswith(raw.lock.FRONT_KEY) else side
        surface[cells] = np.maximum(surface[cells], z)
        for m in neighbors[n]:
            if initial[m] < initial[n]:
                ratios.append((z - positions[m]) / (initial[n] - initial[m]))
    # 행별 배열에 두 시점의 점유 여부를 각각 한 비트로 기록한다.
    slices = np.zeros((size, size, size - start), np.uint8)
    depth = np.arange(start, size)
    lateral = np.abs(np.arange(size) - raw.lock.full.MID)
    for y in range(size):
        slices[y] = (front[y, :, None] >= depth).astype(np.uint8) + 2 * (
            side[y, None, start:] >= lateral[:, None]
        )
    common = (slices == 3).sum(axis=(1, 2))
    union = (slices != 0).sum(axis=(1, 2))
    ratios = np.array(ratios)
    return {
        "compressed": int(sum(ratios < 0.5)),
        "wide": int(sum(ratios > 2)),
        "maxRatio": float(max(ratios)) if ratios.size else None,
        "iou": float(common.sum() / union.sum()),
        "common": int(common.sum()),
        "union": int(union.sum()),
    }, slices


def disagreement(packed, positions):
    """각 면이 외부에 노출된 셀에서 높이 후보별 반대 시점과의 단면 불일치 수를 구한다."""
    size = raw.head.SIZE
    start = int(raw.FRONT_START)
    keys = list(positions)
    heights = np.array(list(positions.values()))
    indices = np.full((2, size, size), -1, int)
    for i in np.argsort(heights):
        key = keys[i]
        view = int(not key.startswith(raw.lock.FRONT_KEY))
        mask = np.unpackbits(packed[key], axis=1, count=size).astype(bool)
        indices[view][mask] = i
    table = np.r_[heights, -1.0]
    front, side = indices
    lateral = np.abs(np.arange(size) - raw.lock.full.MID)
    depth = np.arange(start, size)
    scores = {}
    for i, key in enumerate(keys):
        if key.startswith(raw.lock.FRONT_KEY):
            y, x = np.where(front == i)
            target = table[side[y, start:]] >= lateral[x, None]
            ticks = depth
        else:
            y, z = np.where(side[:, start:] == i)
            order = np.argsort(lateral)
            target = table[front[y, :]][:, order] >= (z + start)[:, None]
            ticks = lateral[order]
        delta = len(y) - 2 * target.sum(axis=0)
        scores[key] = (ticks, np.r_[0, delta.cumsum()])
    return scores


ANGLES = (-90, -45, 0, 45, 90)
GRID = "grid25.png"
ATLAS = "slices.png"


def render_review(folder, report, slices):
    """위아래 90도를 포함하고 양 끝과 8단계 간격의 면 경계만 표시한다."""
    from PIL import Image

    full = raw.lock.full
    p = raw.p
    selected = {}
    positions = {}
    with np.load(folder / raw.outline.OUTLINES) as archive:
        for prefix, slot in raw.VIEWS.items():
            view = p.FRONT if slot == raw.head.FRONT else p.SIDE
            selected[view] = []
            positions[view] = []
            for plane, z in report[raw.REVIEW_MODE][view]["planes"].items():
                index = report["initialLevelsPx"][prefix].index(
                    report["initialPlanesPx"][plane]
                )
                if index and (index + 1) % raw.outline.DISPLAY_STEP:
                    continue
                for key in report["outlineMap"][plane]:
                    v = archive[key]
                    xy = v[:, [2 - raw.axis(key), 1]]
                    if view == p.FRONT:
                        xy[:, 0] = full.MID - xy[:, 0]
                    for height in [z] if view == p.FRONT else [z, -z]:
                        selected[view].append(
                            p.Line(key, view, height, height, xy, None, None)
                        )
                        positions[view].append(height)
    full.grid(selected, positions, yaws=ANGLES, pitches=ANGLES[::-1]).save(
        folder / GRID
    )
    # Y행 순서대로 한 줄에 18개 단층을 저장한다.
    atlas = (
        slices.transpose(0, 2, 1)[:, ::-1]
        .reshape(23, 18, 259, 414)
        .transpose(0, 2, 1, 3)
        .reshape(23 * 259, 18 * 414)
    )
    im = Image.fromarray(atlas)
    im.putpalette([*p.DARK, *p.COLORS[p.FRONT], *p.COLORS[p.SIDE], 245, 245, 230])
    im.save(folder / ATLAS)


def volume_guard(reference, candidate, tolerance=0.0005):
    """공통 점유량을 두정부·목 연결부·목 하단으로 나눠 검사한다. 형상 채택 판정과 구분한다."""
    if reference.shape != candidate.shape or reference.ndim != 3:
        raise ValueError("동일한 단층 좌표계가 필요합니다.")
    changes = {}
    for name, rows in {
        "crown": slice(0, 60),
        "join": slice(310, 350),
        "neck": slice(350, None),
    }.items():
        before = int(np.count_nonzero(reference[rows] == 3))
        after = int(np.count_nonzero(candidate[rows] == 3))
        if abs(after - before) > before * tolerance:
            raise ValueError(f"{name} 공통 부피 허용 범위 초과")
        changes[name] = after - before
    return changes
