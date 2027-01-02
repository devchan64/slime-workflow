"""r27.7 정면·측면 기본형의 연결된 등높이 선을 이동하고 저장 후 재측정한다."""

import argparse
import json
import shutil
from dataclasses import dataclass

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from scripts import head_side_first as head

BASE = "r27.7"
X_AXIS = 0
Z_AXIS = 2
TOLERANCE_MM = 0.00005
LOG = "contour-passes.json"


@dataclass(frozen=True)
class Stroke:
    label: str
    axis: int
    level: float
    reach: float
    amount: float


# r27.7 실루엣의 폭과 전후 위치 오차를 모델 단위(mm)로 환산한 조형 패스.
STROKES = (
    Stroke("중간 폭", X_AXIS, 53.5, 14, 0.87),
    Stroke("두개골 외측", X_AXIS, 69, 9, 0.56),
    Stroke("이마·코 전방", Z_AXIS, 95, 16, 0.56),
    Stroke("중심부 폭", X_AXIS, 27, 15, 1.18),
    Stroke("이륜 외측", X_AXIS, 88, 8, 1.15),
)


def contour_groups(height, faces, level):
    """기준면을 가로지르는 메시 변을 노드로 두고 삼각형 안의 두 교점을 연결한다."""
    above = height[faces] >= level
    sliced = faces[above.any(1) & ~above.all(1)]
    if not len(sliced):
        raise ValueError("기준면이 메시를 지나지 않습니다.")
    edges = np.stack((sliced, np.roll(sliced, -1, axis=1)), axis=-1)
    crossing = edges[
        (height[edges[:, :, 0]] >= level) != (height[edges[:, :, 1]] >= level)
    ]
    unique, idx = np.unique(np.sort(crossing, axis=1), axis=0, return_inverse=True)
    a, b = idx.reshape(-1, 2).T
    graph = coo_matrix((np.ones(len(a)), (a, b)), shape=(len(unique),) * 2)
    count, labels = connected_components(graph, directed=False)
    return [unique[labels == i] for i in range(count)]


def profile(height, groups, stroke):
    """교점 양끝은 같은 양으로 이동하고 영향권 양끝에서는 기울기를 0으로 둔다."""
    vertices = np.unique(np.vstack(groups))
    lo, hi = height[vertices].min(), height[vertices].max()
    lower, upper = stroke.level - stroke.reach, stroke.level + stroke.reach
    if min(lo - lower, upper - hi) <= 1.5 * abs(stroke.amount):
        raise ValueError("등고선이 역전되지 않도록 영향 폭을 늘리세요.")
    t = np.clip((height - lower) / (lo - lower), 0, 1) * np.clip(
        (upper - height) / (upper - hi), 0, 1
    )
    return stroke.amount * t * t * (3 - 2 * t)


def selected_support(height, faces, groups, indices, stroke):
    """영향권 안에서 연결된 정점만 선택한다. 두 선이 도중에 합쳐지면 더 좁은 폭을 요구한다."""
    active = abs(height - stroke.level) < stroke.reach
    edges = np.vstack((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]))
    edges = edges[active[edges].all(1)]
    graph = coo_matrix((np.ones(len(edges)), edges.T), shape=(len(height),) * 2)
    _, labels = connected_components(graph, directed=False)
    selected = np.unique(np.vstack([groups[i] for i in indices]))
    support = np.isin(labels, labels[selected]) & active
    for i, group in enumerate(groups):
        if i not in indices and support[group].any():
            raise ValueError("선택하지 않은 선과 연결됩니다. 영향 폭을 줄이세요.")
    return support


def move(points, faces, stroke, indices=None):
    result = points.copy()
    coord = points[:, stroke.axis]
    sign = np.sign(coord) if stroke.axis == X_AXIS else np.ones_like(coord)
    height = coord * sign
    groups = contour_groups(height, faces, stroke.level)
    if stroke.axis == X_AXIS and stroke.level <= stroke.reach:
        raise ValueError("좌우 대칭 중심선을 넘을 수 없습니다.")
    support = np.ones(len(points), bool)
    if indices is not None:
        if not indices or min(indices) < 0 or max(indices) >= len(groups):
            raise ValueError("연결선 번호를 확인하세요.")
        support = selected_support(height, faces, groups, indices, stroke)
        groups = [groups[i] for i in indices]
    result[:, stroke.axis] += sign * support * profile(height, groups, stroke)
    return result, groups


def verify(points, updated, groups, stroke):
    source = points[:, stroke.axis]
    actual = updated[:, stroke.axis]
    if stroke.axis == X_AXIS:
        source, actual = abs(source), abs(actual)
    deviations = []
    for edges in groups:
        a, b = edges.T
        t = (stroke.level - source[a]) / (source[b] - source[a])
        new = actual[a] + t * (actual[b] - actual[a])
        deviations.append(float(abs(new - stroke.level - stroke.amount).max()))
    if max(deviations) > TOLERANCE_MM:
        raise ValueError("저장한 등고선의 높이 이동량이 다릅니다.")
    return max(deviations)


def mesh(folder):
    model = head.geometry.parse_binary_model(
        (folder / head.MODEL).read_bytes(), readonly=True
    )
    return head.material.assemble(model, use_materials=True)[:2]


def generate(root, first):
    reviews = root / head.REVIEWS
    side = reviews / head.SIDE_REV
    base = reviews / BASE
    targets = {
        head.SIDE: head.read_stage(side, [head.SIDE]),
        head.FRONT: head.read_stage(base, list(head.ORDER)),
    }
    _, views = head.load_source(root)
    previous = base
    results = []
    for index, stroke in enumerate(STROKES):
        folder = reviews / f"r27.{first + index}"
        points, faces = mesh(previous)
        updated, groups = move(points, faces, stroke)
        output = head.geometry.StudioBinaryModel()
        head.modeling.append_mesh_geometry(
            output, head.NAME, updated * 0.001, faces, [0.75, 0.65, 0.55, 1]
        )
        blob = output.serialize_binary_model()
        folder.mkdir()
        shutil.copyfile(base / head.CACHE, folder / head.CACHE)
        (folder / head.MODEL).write_bytes(blob)
        saved, _ = mesh(folder)
        error = verify(points, saved, groups, stroke)
        entry = {
            "revision": folder.name,
            "source": previous.name,
            "stroke": vars(stroke),
            "groups": len(groups),
            "samples": sum(map(len, groups)),
            "maximumErrorMm": error,
        }
        try:
            report = head.inspect(blob, views, targets, folder, side)
            before = json.loads((previous / head.REPORT).read_text())
            entry.update(
                iou=report["iou"],
                ear=report["earDistancePx"],
                accepted=bool(
                    np.all(np.array(report["iou"]) >= before["iou"])
                    and sum(report["iou"]) > sum(before["iou"])
                ),
            )
        except ValueError as exc:
            entry.update(accepted=False, error=str(exc))
            entry["iou"] = []
            for slot, (mask, *_) in targets.items():
                seen = head.review.projected(saved, faces, views, slot, mask.shape)[1]
                entry["iou"].append(float((seen & mask).sum() / (seen | mask).sum()))
        results.append(entry)
        if entry["accepted"]:
            previous = folder
        (folder / LOG).write_text(json.dumps(results, ensure_ascii=False, indent=2))
        print(entry, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=int)
    generate(
        head.contract.STUDIO_PROJECT_ROOT / head.PROJECT, parser.parse_args().first
    )
