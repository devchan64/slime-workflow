"""동일 위상의 두상 검수본 사이에서 이륜 변위를 일괄 비교한다. 프로젝트에 등록하지 않는다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import map_coordinates
from scipy.signal import find_peaks

from scripts import head_concha_fill as fill
from scripts import head_mapped_ear as ear

REPORT = "rim-sweep.json"
GAINS = (0, 0.25, 0.5, 0.75, 1)


def read_skin(folder):
    model = ear.geometry.parse_binary_model(
        (folder / ear.stage.MODEL).read_bytes(), readonly=True
    )
    return ear.surface.read_part(model, 0)[2:4]


def variants(start, end, gains):
    """정점 대응이 동일한 검수본만 사용하고 GLB 저장 정밀도로 비교한다."""
    points, faces = start
    target, other_faces = end
    if points.shape != target.shape or not np.array_equal(faces, other_faces):
        raise ValueError("두 검수본의 정점 수와 면 인덱스가 일치해야 합니다.")
    delta = target - points
    if not np.isfinite(delta).all() or np.any(delta[:, 1] != 0):
        raise ValueError("높이를 유지한 이륜 변형만 비교할 수 있습니다.")
    for gain in gains:
        if not 0 <= gain <= 1:
            raise ValueError("변형 강도는 0~1 범위여야 합니다.")
        yield gain, ((points + gain * delta).astype(np.float32).astype(float), faces)


def prepare_views(base, aligned, archive):
    """원화 깊이, 가시 영역, 원본 렌더와 기준 오차를 한 번만 구한다."""
    views = {}
    with np.load(archive) as data:
        for slot in ear.SLOTS:
            original, mask = ear.render(*base, aligned, slot)
            common = mask & data[f"{ear.cut.MASK_KEY}{slot}"]
            ref = data[f"{ear.DEPTH_KEY}{slot}"]
            views[slot] = (
                ref,
                original,
                mask,
                common,
                ear.compare(ref, original, common),
            )
    return views


def rear_requirement(side, rear, target_x, row, section, lateral_mm, tolerance_px):
    """측면 경계를 만족할 때 외측 피부 후면 깊이 최댓값이 늘어야 하는 최소량을 구한다."""
    origin, axes = side
    rear_origin, rear_axes = rear
    # 측면 화면의 (열, 행, 외측 깊이)를 후면 카메라 깊이로 변환한다.
    factors = np.linalg.solve(axes.T, rear_axes[2])
    if factors[0] >= 0 or tolerance_px < 0 or not np.isfinite(target_x):
        raise ValueError("측면에서 후면으로의 투영 방향과 허용 오차를 확인하세요.")
    endpoints = np.concatenate(section)
    outer = endpoints[endpoints[:, 2] >= lateral_mm]
    if not outer.size:
        raise ValueError("외측 피부 단면이 비어 있습니다.")
    first, last = section
    crossing = (first[:, 2] >= lateral_mm) != (last[:, 2] >= lateral_mm)
    a = first[crossing]
    delta = last[crossing] - a
    clipped = a + delta * ((lateral_mm - a[:, 2]) / delta[:, 2])[:, None]
    points = np.vstack((outer, clipped))
    offset = rear_origin[2] - factors @ origin
    current = np.max(points[:, [1, 0, 2]] @ factors + offset)
    # 정면 폭은 유지하므로 같은 높이에서 가능한 외측 깊이 범위만 사용한다.
    depth = lateral_mm if factors[2] >= 0 else points[:, 2].max()
    required = factors @ [target_x + tolerance_px, row, depth] + offset
    return max(0.0, float(required - current))


def rgb_outline(brightness):
    """깊이값 없이 외측부터 어두운 선을 찾는다. 대비 기준에 따라 후보가 바뀌면 미측정이다."""
    if not np.isfinite(brightness).all():
        return None
    positions = []
    for contrast in (6, 9, 12):
        peaks, _ = find_peaks(-brightness.astype(float), prominence=contrast)
        if not peaks.size:
            return None
        positions.append(int(peaks[0]))
    if len(set(positions)) != 1:
        return None
    return positions[0]


def mapped_brightness(root, archive):
    """검증된 두상 전체 셀에 깊이와 같은 측면 좌표 매핑만 적용한다."""
    trial = ear.review.trial
    slot = ear.review.SIDE
    with (
        np.load(root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE) as raw,
        np.load(archive) as mapped,
    ):
        brightness = raw[trial.RGB][slot, :, :, :3].mean(axis=2)
        _, _, xkey, ykey = ear.mapping.MAPPING_FIELDS
        return map_coordinates(
            brightness, [mapped[f"{ykey}{slot}"], mapped[f"{xkey}{slot}"]], order=1
        )


def rear_constraints(base, aligned, cache, brightness):
    """r27.174 중앙 36행에서 외측 피부 구분값에 따른 추정 민감도를 기록한다."""
    side = ear.review.camera(ear.review.SIDE, aligned)
    rear = ear.review.camera(ear.review.REAR, aligned)
    ref, original, _, common, _ = cache[ear.review.SIDE]
    curve = fill.rim_curve((ref, original), common)
    vertices, faces = base
    screen = (vertices * 1000 @ side[1].T + side[0])[:, [1, 0, 2]]
    low, high = screen[faces, 0].min(1), screen[faces, 0].max(1)
    rows = []
    for row in range(176, 251):
        selected = faces[(low <= row) & (high > row)]
        section = ear.section_segments(screen, selected, row)
        target = curve["edgePx"][0][row - curve["startRow"]]
        index = rgb_outline(brightness[row, 112:171])
        rgb = None if index is None else 112 + index
        if not 195 <= row <= 230:
            rows.append({"row": row, "targetPx": target, "rgbPx": rgb})
            continue
        rows.append(
            {
                "row": row,
                "targetPx": target,
                "rgbPx": rgb,
                "rgbMinimumIncreaseMm": None
                if rgb is None
                else rear_requirement(side, rear, rgb, row, section, 78, 1.0),
                "minimumIncreaseMm": {
                    lateral: rear_requirement(
                        side, rear, target, row, section, lateral, 1.0
                    )
                    for lateral in (76, 78, 80)
                },
            }
        )
    return rows


def measure(part, aligned, views):
    scores = {}
    for slot, (ref, original, mask, common, baseline) in views.items():
        depth, visible = ear.render(*part, aligned, slot)
        changed = int(np.count_nonzero(mask != visible))
        if changed:
            raise ValueError(f"시점 {slot}의 실루엣 변화 {changed} px")
        score = ear.compare(ref, depth, common)
        delta = depth - original
        rows, cols = np.where(mask & (np.abs(delta) > 2))
        scores[slot] = {
            "contourDeltaPx": score[0][0] - baseline[0][0],
            "reliefDeltaPx": score[1][0] - baseline[1][0],
            "overTwoMm": len(rows),
            "bounds": [
                int(cols.min()),
                int(rows.min()),
                int(cols.max()),
                int(rows.max()),
            ]
            if rows.size
            else None,
        }
        if slot == ear.review.SIDE:
            scores[slot].update(
                edgeErrorPx=fill.rim_curve((ref, depth), common)["meanErrorPx"][0],
                ripple=fill.rim_ripple(depth),
                ridges=ear.ridge_errors((ref, depth), common),
                zones=ear.side_errors((ref, original, depth), common),
            )
    return scores


def run(root, source, start, end, out):
    views, archive, _ = ear.inputs(root, source)
    aligned = ear.cut.aligned_views(views)
    base = read_skin(source)
    cache = prepare_views(base, aligned, archive)
    clearance = fill.rear_clearance(base, aligned)
    results = []
    for gain, part in variants(read_skin(start), read_skin(end), GAINS):
        entry = {"gain": gain}
        try:
            entry.update(fill.check_rebuilt(base, part))
            if fill.rear_clearance(part, aligned) != clearance:
                raise ValueError("귀 뒤 간격이 달라졌습니다.")
            entry.update(views=measure(part, aligned, cache))
        except ValueError as exc:
            entry.update(rejected=str(exc))
        results.append(entry)
        print(json.dumps(entry, ensure_ascii=False, allow_nan=False), flush=True)
    report = {
        "source": source.name,
        "start": start.name,
        "end": end.name,
        "results": results,
        "rearConstraints": rear_constraints(
            base, aligned, cache, mapped_brightness(root, archive)
        ),
    }
    payload = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
    out.mkdir(exist_ok=False)
    (out / REPORT).write_text(payload)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "source", "start", "end", "out"):
        parser.add_argument(name, type=Path)
    run(**vars(parser.parse_args()))
