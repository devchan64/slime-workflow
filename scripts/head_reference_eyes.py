"""r27.1 원화의 실제 눈 개방 높이에 맞춰 양쪽 피부와 눈 감기 타깃을 같이 변환한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from scripts import head_profile_fit as fit
from scripts.head_profile_fit import display_glb, ear, geometry, surface
from workflow.domains.modeling_studio import (
    blink_clearance,
    modeling,
    ocular_rig,
    replay_lids,
)
from workflow.domains.modeling_studio import eye_opening as eye

REPORT = "opening.json"
EYE_HEIGHT_MM = 829.8
GAIN = 0.34
SOURCE_HASH = "5597dcff5b8e430cceea16b7eac1eb68b66c3d6ad25de8e7a396c9e82dabf583"


def widen(points):
    """구형 안구 중심에서 세로로 벌리고 코 중심선과 관자놀이·하관을 고정한다."""
    x, y, z = points.T * 1000
    dy = y - EYE_HEIGHT_MM
    s = fit.smooth
    weight = (
        s((abs(x) - 6) / 12)
        * s((56 - abs(x)) / 12)
        * s((z - 42) / 18)
        * s((32 - abs(dy)) / 21)
    )
    q = points.copy()
    q[:, 1] += 0.001 * GAIN * weight * dy
    return q


CANTHUS_OPTION = "--canthus"


def shape_canthus(points):
    """중앙선과 안구를 고정하고 내안각의 가로 위치와 코 옆 깊이를 함께 조절한다."""
    x, y, z = points.T * 1000
    side = abs(x)
    dy = y - EYE_HEIGHT_MM
    s = fit.smooth
    opening = (
        s((side - 4) / 14)
        * s((59 - side) / 15)
        * s((z - 42) / 18)
        * np.exp(-0.5 * (dy / 21) ** 2)
        * s((45 - abs(dy)) / 14)
    )
    corner = (
        s((side - 4) / 13)
        * s((42 - side) / 17)
        * s((z - 55) / 14)
        * np.exp(-0.5 * (dy / 13) ** 2)
        * s((38 - abs(dy)) / 15)
    )
    bridge = (
        s((side - 5) / 13)
        * s((34 - side) / 18)
        * s((z - 54) / 17)
        * np.exp(-0.5 * (dy / 8) ** 2)
        * s((38 - abs(dy)) / 15)
    )
    q = points.copy()
    q[:, 1] += 0.00035 * opening * dy
    q[:, 0] -= 0.00125 * np.sign(x) * corner
    q[:, 2] -= 0.0043 * bridge
    return q


def arch_error(actual, target):
    """동시에 열린 열에서 윗눈꺼풀 안쪽 경계의 평균 절대 오차를 원화 픽셀로 반환한다."""
    valid = actual.any(axis=0) & target.any(axis=0)
    if not valid.any():
        raise ValueError("눈 개방 영역에 공통 열이 없습니다.")
    return float(np.abs(actual.argmax(0) - target.argmax(0))[valid].mean() / eye.ZOOM)


def measure(model, views):
    parts = [surface.read_part(model, i)[2:4] for i in range(3)]
    result = []
    for index, (slot, x) in enumerate(eye.CROPS):
        target = eye.reference(index)
        actual = eye.exposure(parts, index, views)
        result.append(
            {
                "slot": slot,
                "centerX": x,
                "upperMaePx": arch_error(actual, target),
                "lowerMaePx": arch_error(actual[::-1], target[::-1]),
                "innerIoU": eye.inner_corner_iou(actual, target, index),
                **eye.score(actual, target),
            }
        )
    return result


SOCKET_OPTION = "--fit-contact"
SOCKET_SOURCE_HASH = "832991c5a3e43c008fabbb75533d4ab04673a6e51a801a8fb46ba7e90f2ed2a4"


def fit_contact(points, faces):
    """r27.190의 내안각 안쪽 면을 고정된 구면 쪽으로 당긴 뒤 여유를 복원한다."""
    s = fit.smooth
    x, y, z = points.T * 1000
    h = abs(x)
    weight = (
        s((h - 1) / 19)
        * s((45 - h) / 19)
        * s((24 - abs(y - EYE_HEIGHT_MM)) / 18)
        * s((z - 44) / 33)
    )
    q = points.copy()
    q[:, 2] -= 0.008 * weight
    q[:, 0] += 0.00085 * np.sign(x) * weight
    q[:, 1] += 0.00098 * weight
    return ocular_rig.fit_socket(q, faces, np.array([0.0345, 0.8298, 0.051]), 0.019)


CORNER_OPTION = "--refine-corner"
CORNER_SOURCE_HASH = "a8790f759541281f4357d22e50019838488279809dcde4118d44a9f05492811c"


def refine_corner(points, faces):
    """r27.191의 내안각 끝을 낮추고 안쪽 눈꺼풀의 굴곡을 원화에 맞춘다."""
    x, y, z = points.T * 1000
    h = abs(x)
    s = fit.smooth
    weight = (
        s((z - 44) / 14)
        * s((22 - abs(y - EYE_HEIGHT_MM)) / 12)
        * s((h - 6) / 10)
        * s((39 - h) / 10)
    )
    q = points.copy()
    q[:, 1] += (
        weight
        * 0.001
        * (
            0.28 * np.exp(-(((h - 26) / 6) ** 2))
            - 1.5 * np.exp(-(((h - 18) / 3.8) ** 2))
        )
    )
    q[:, 0] += weight * 0.00065 * np.sign(x) * np.exp(-(((h - 18) / 4) ** 2))
    return ocular_rig.fit_socket(q, faces, np.array([0.0345, 0.8298, 0.051]), 0.019)


def clearance(model):
    """저장된 각 구면을 포괄하는 구와 피부 사이의 독립 폐안 구간 하한을 검사한다."""
    blink_clearance.check_binding(model)
    _, primitive, points, faces, _ = surface.read_part(model, 0)
    changes = [
        model.read_accessor_values(t[geometry.VERTEX_POSITION_FIELD])
        for t in primitive[display_glb.TARGETS][:2]
    ]
    result = {}
    for index, name in enumerate(ocular_rig.BONES, 1):
        pivot = np.array(model.nodes[model.names[name]][geometry.NODE_POSITION_FIELD])
        radius = np.linalg.norm(
            surface.read_part(model, index)[2] - pivot, axis=1
        ).max()
        low, pending = blink_clearance.separation(
            points[faces] - pivot, changes[0][faces], changes[1][faces], radius
        )
        if pending or not np.isfinite(low) or low <= 0:
            raise ValueError("눈 감기 구간의 안구 여유를 검증할 수 없습니다.")
        result[name] = float(low * 1000)
    return result


WALL_OPTION = "--fit-wall"
WALL_SOURCE_HASH = "509920f7d123f837e24f2fa812ff2099b04ff345a1a26888627f372848eebb3e"
LID_START = 89547
LID_END = 96491
WALL_VERTICES = 4060


def socket_mask(points, faces):
    """r27.192의 두 눈꺼풀 띠를 그래프에서 제외하고 안와 내부의 두 연결 성분을 찾는다."""
    a, b = faces.ravel(), np.roll(faces, 1, 1).ravel()
    keep = ((a < LID_START) | (a >= LID_END)) & ((b < LID_START) | (b >= LID_END))
    graph = coo_matrix(
        (np.ones(keep.sum()), (a[keep], b[keep])), shape=(len(points), len(points))
    )
    _, labels = connected_components(graph, directed=False)
    walls = np.flatnonzero(np.bincount(labels) == WALL_VERTICES)
    if len(walls) != 2:
        raise ValueError("안와 내부의 연결 구조가 다릅니다.")
    mask = np.isin(labels, walls)
    if (points[mask, 0] > 0).sum() != WALL_VERTICES:
        raise ValueError("안와 좌우 정점 수가 다릅니다.")
    return mask


def fit_wall(points, mask):
    """안와 내부만 구면 쪽으로 당긴다. 반지름의 순서를 남겨 안쪽 벽이 겹치지 않도록 한다."""
    q = points.copy()
    center = np.tile([0.0345, 0.8298, 0.051], (mask.sum(), 1))
    center[:, 0] *= np.sign(points[mask, 0])
    delta = points[mask] - center
    radius = np.linalg.norm(delta, axis=1)
    if np.any(radius <= 0):
        raise ValueError("안구 중심의 정점을 확인하세요.")
    q[mask] -= 0.85 * delta * (1 - 0.0196 / radius)[:, None]
    return q


UPPER_OPTION = "--upper-lid"
UPPER_HASH = "fb7cd8d6da0486f47e9436bda61410852912a9de247bd2392ee3d1e8aa5db31f"
LID_GRID = np.arange(LID_START, LID_END).reshape(2, 31, 112)


def upper_lid(points):
    """r27.193의 앞쪽 16개 루프에 볼륨을 주고 양쪽 접합선과 아래 눈꺼풀은 유지한다."""
    x, y, _ = (points[LID_GRID[:, 15]] * 1000).transpose(2, 0, 1)
    h = abs(x)
    s = fit.smooth
    weight = s((y - 827) / 7) * s((h - 19) / 9) * s((55 - h) / 9)
    height = (
        0.34 * np.exp(-(((h - 27.5) / 4) ** 2))
        + 0.22 * np.exp(-(((h - 44) / 4) ** 2))
        - 0.09 * np.exp(-(((h - 38) / 3.5) ** 2))
    )
    front = np.linspace(0, 1, 16)
    profile = 0.67 * s(front) + 0.36 * np.sin(np.pi * front) ** 2
    both = np.concatenate((front, np.linspace(1, 0, 15)))
    result = points.copy()
    result[LID_GRID[:, :16], 2] += 0.001 * weight[:, None, :] * profile[None, :, None]
    result[LID_GRID, 1] += (
        0.001 * (weight * height)[:, None, :] * s(both)[None, :, None]
    )
    return result


ARCH_OPTION = "--fit-arch"
ARCH_HASH = "03c4509563850499fc8c8bb2f57594205ed0a19e6aba032b31b893551778d492"
ARCH_CENTERS_MM = np.arange(20, 51, 6)
ARCH_OFFSETS_MM = np.array(
    [
        [0.03638, 0.01078, 0.09517],
        [0.10003, 0.01501, -0.05918],
        [0.10671, 0.10465, -0.06326],
        [-0.08841, -0.06068, 0.21028],
        [0.10181, 0.16643, 0.0147],
        [-0.10327, -0.13678, -0.23451],
    ]
)


def fit_arch(points, offsets=ARCH_OFFSETS_MM):
    """정면·사선 6개 눈에서 맞춘 6개의 대칭 제어점으로 윗눈꺼풀과 눈두덩을 함께 이동한다."""
    x, y, z = points.T * 1000
    h = abs(x)
    s = fit.smooth
    weight = (
        s((y - 825) / 10)
        * s((856 - y) / 14)
        * s((z - 45) / 14)
        * s((h - 12) / 9)
        * s((65 - h) / 12)
    )
    basis = weight[:, None] * np.exp(-(((h[:, None] - ARCH_CENTERS_MM) / 5) ** 2))
    change = basis @ offsets
    change[:, 0] *= np.sign(x)
    return points + 0.001 * change


LOWER_OPTION = "--lower-lid"
LOWER_HASH = "5b8ac7f32c36c31a53df10a16a39f21be9703002748c9af52a9a345b2ef46574"


def lower_lid(points):
    """아래 눈꺼풀의 안쪽을 올리고 외측을 낮춘다. 안구 근처는 구면 여유로 이동량을 제한한다."""
    x, y, z = points.T * 1000
    h = abs(x)
    s = fit.smooth
    weight = (
        s((826 - y) / 5)
        * s((y - 802) / 12)
        * s((z - 46) / 16)
        * s((h - 14) / 7)
        * s((58 - h) / 8)
    )
    delta = np.zeros_like(points)
    delta[:, 1] = (
        0.001
        * weight
        * (
            0.30 * np.exp(-(((h - 26) / 9) ** 2))
            - 0.28 * np.exp(-(((h - 46) / 7) ** 2))
        )
    )
    delta[:, 2] = -0.0026 * weight * np.exp(-(((h - 28) / 12) ** 2))
    gap = (
        np.linalg.norm(np.column_stack([h, y, z]) - [34.5, EYE_HEIGHT_MM, 51], axis=1)
        * 0.001
        - 0.019
    )
    scale = np.minimum(
        1,
        np.maximum(0, gap - 0.00035) / np.maximum(np.linalg.norm(delta, axis=1), 1e-8),
    )
    return points + delta * scale[:, None]


CHEEK_OPTION = "--fair-cheek"
CHEEK_HASH = "1e47288966dd8f59fabdb91b9b31b6ed67e466bf106095f56eabac69a2c8bcac"


def symmetric_offsets(points, candidate):
    """원본의 일대일 대칭쌍에서 이동량을 평균해 삼각분할 차이로 생기는 비대칭을 방지한다."""
    reflect = np.array([-1.0, 1.0, 1.0])
    distance, pair = cKDTree(points).query(points * reflect)
    if distance.max() > 1e-8 or not np.array_equal(pair[pair], np.arange(len(points))):
        raise ValueError("원본 대칭쌍을 일대일로 대응할 수 없습니다.")
    delta = candidate - points
    return points + 0.5 * (delta + delta[pair] * reflect)


def fair_cheek(points, faces):
    """아래 눈꺼풀과 안와 벽을 잠그고 피부 법선 방향으로만 평활화한 뒤 광대 너비를 복원한다."""
    x, y, z = points.T * 1000
    h = abs(x)
    s = fit.smooth
    locked = socket_mask(points, faces)
    locked[LID_START:LID_END] = True
    a, b = faces.ravel(), np.roll(faces, 1, 1).ravel()
    graph = coo_matrix(
        (np.ones(len(a)), (a, b)), shape=(len(points), len(points))
    ).tocsr()
    graph = graph.multiply(1 / np.maximum(1, graph.sum(axis=1).A)).tocsr()
    weight = (
        s((822 - y) / 9)
        * s((y - 775) / 20)
        * s((z - 17) / 25)
        * s((h - 12) / 15)
        * s((74 - h) / 17)
    )
    weight[locked] = 0
    for _ in range(3):
        weight = np.minimum(weight, graph @ weight)
    q = points.copy()
    normal = surface.calculate_vertex_normals(points, faces)
    for _ in range(35):
        offset = graph @ q - q
        q += 0.55 * weight[:, None] * normal * (offset * normal).sum(1)[:, None]
    volume = (
        s((822 - y) / 12)
        * s((y - 784) / 19)
        * s((z - 22) / 18)
        * s((h - 32) / 17)
        * s((73 - h) / 12)
    )
    volume[locked] = 0
    q[:, 0] += 0.00064 * volume * np.sign(x)
    q[:, 2] += 0.00048 * volume
    return symmetric_offsets(points, q)


def build(
    data,
    *,
    canthus=False,
    contact=False,
    corner=False,
    wall=False,
    arch=False,
    upper=False,
    lower=False,
    cheek=False,
):
    model = geometry.parse_binary_model(data)
    part = surface.read_part(model, 0)
    points, faces = part[2:4]
    mesh = model.meshes[model.nodes[part[0]]["mesh"]]
    names = mesh["extras"][modeling.MORPH_NAMES]
    if not set(replay_lids.BLINK_NAMES) <= set(names):
        raise ValueError("좌우 눈 감기 타깃이 필요합니다.")
    if cheek:
        q = fair_cheek(points, faces)
    elif lower:
        q = lower_lid(points)
    elif arch:
        q = fit_arch(points)
    elif upper:
        q = upper_lid(points)
    elif wall:
        mask = socket_mask(points, faces)
        q = fit_wall(points, mask)
    elif corner:
        q = refine_corner(points, faces)
    elif contact:
        q = fit_contact(points, faces)
    else:
        q = shape_canthus(points) if canthus else widen(points)
    fit.region_transfer.verify(points, q, faces, [])
    surface.write_part(model, part, q, faces)
    normals = surface.calculate_vertex_normals(q, faces)
    for name, target in zip(names, part[1][display_glb.TARGETS], strict=True):
        delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        if name in replay_lids.BLINK_NAMES and not cheek:
            side = (
                points[:, 0] > 0
                if name == replay_lids.BLINK_NAMES[0]
                else points[:, 0] < 0
            )
            delta = delta.copy()
            if wall:
                target_points = fit_wall(points + delta, mask)
                delta[side] = target_points[side] - q[side]
            else:
                delta[side] += points[side] - q[side]
            target[geometry.VERTEX_POSITION_FIELD] = model.append_accessor_values(
                delta, geometry.GLB_VECTOR_FORMAT
            )
        target[geometry.VERTEX_NORMAL_FIELD] = model.append_accessor_values(
            surface.calculate_vertex_normals(q + delta, faces) - normals,
            geometry.GLB_VECTOR_FORMAT,
        )
    return model.serialize_binary_model()


def run(
    root,
    source,
    before,
    out,
    canthus=False,
    contact=False,
    corner=False,
    wall=False,
    arch=False,
    upper=False,
    lower=False,
    cheek=False,
):
    views, _, _ = ear.inputs(root, source)
    data = (before / ear.stage.MODEL).read_bytes()
    if hashlib.sha256(data).hexdigest() != (
        CHEEK_HASH
        if cheek
        else LOWER_HASH
        if lower
        else ARCH_HASH
        if arch
        else UPPER_HASH
        if upper
        else WALL_SOURCE_HASH
        if wall
        else CORNER_SOURCE_HASH
        if corner
        else SOCKET_SOURCE_HASH
        if contact
        else SOURCE_HASH
    ):
        raise ValueError("선택한 눈 조형 단계와 원본 해시가 다릅니다.")
    candidate = build(
        data,
        canthus=canthus,
        contact=contact,
        corner=corner,
        wall=wall,
        arch=arch,
        upper=upper,
        lower=lower,
        cheek=cheek,
    )
    rows = [
        measure(geometry.parse_binary_model(blob, readonly=True), views)
        for blob in (data, candidate)
    ]
    if any(new["iou"] < old["iou"] for old, new in zip(*rows, strict=True)):
        raise ValueError("원화 대비 눈 노출이 악화됐습니다.")
    report = {"before": rows[0], "after": rows[1]}
    if corner and any(
        new["innerIoU"] < old["innerIoU"]
        for old, new in zip(rows[0][:2], rows[1][:2], strict=True)
    ):
        raise ValueError("정면 눈앞머리 일치율이 낮아졌습니다.")
    if arch and any(
        new["upperMaePx"] > old["upperMaePx"] for old, new in zip(*rows, strict=True)
    ):
        raise ValueError("윗눈꺼풀 경계 오차가 증가했습니다.")
    if lower and any(
        new["lowerMaePx"] > old["lowerMaePx"] or new["innerIoU"] < old["innerIoU"]
        for old, new in zip(*rows, strict=True)
    ):
        raise ValueError("아래 눈꺼풀 또는 눈앞머리 오차가 증가했습니다.")
    if cheek and rows[0] != rows[1]:
        raise ValueError("볼 보정 중 눈 개방 지표가 변했습니다.")
    if contact or corner or wall or upper or arch or lower or cheek:
        report["clearanceLowerMm"] = clearance(
            geometry.parse_binary_model(candidate, readonly=True)
        )
    out.mkdir(exist_ok=False)
    (out / ear.stage.MODEL).write_bytes(candidate)
    (out / REPORT).write_text(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "source", "before", "out"):
        parser.add_argument(name, type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(CANTHUS_OPTION, action="store_true")
    mode.add_argument(SOCKET_OPTION, dest="contact", action="store_true")
    mode.add_argument(CORNER_OPTION, dest="corner", action="store_true")
    mode.add_argument(WALL_OPTION, dest="wall", action="store_true")
    mode.add_argument(UPPER_OPTION, dest="upper", action="store_true")
    mode.add_argument(ARCH_OPTION, dest="arch", action="store_true")
    mode.add_argument(LOWER_OPTION, dest="lower", action="store_true")
    mode.add_argument(CHEEK_OPTION, dest="cheek", action="store_true")
    run(**vars(parser.parse_args()))
