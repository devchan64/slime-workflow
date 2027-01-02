"""검증된 두상의 윗눈꺼풀 경계에서 좌우 독립 속눈썹을 생성한다."""

import hashlib
from dataclasses import dataclass
from scipy.spatial import cKDTree
import numpy as np
from . import (
    appearance,
    display_glb,
    geometry,
    modeling,
    ocular_rig,
    replay_lids,
    replay_mouth,
    surface,
)

SOURCE_HASH = "7b706f25f2c48f72072d1474e6f3711f06de79c3b0419a08208d527d49d06980"
LABELS = ocular_rig.LASH_NAMES
LID_START = 165308
SOCKET_START = 156034
RING_SIZE = 122
LID_ROWS = 31
CONTACT_ROW = 15
COLOR = np.array([48, 21, 9])
SKIN = np.array([239, 170, 127])
ROOT_GAP_MM = 0.22


@dataclass(frozen=True)
class LashStyle:
    length: float = 1.0
    thickness: float = 1.0
    curl: float = 0.45
    wing: float = 3.0
    lid_shading: float = 1.0

    def __post_init__(self):
        for value, low, high in (
            (self.length, 0.6, 1.5),
            (self.thickness, 0.55, 1.45),
            (self.curl, 0.15, 0.75),
            (self.wing, 0, 5),
            (self.lid_shading, 0, 1.5),
        ):
            if type(value) not in (int, float) or not low <= value <= high:
                raise ValueError(
                    "속눈썹 길이·두께·말림·연장량과 눈꺼풀 음영 범위를 확인하세요."
                )


def shade_lids(points, colors, strength):
    """고정된 두상에서 주변 피부를 표본화한 뒤 눈꺼풀의 행을 따라 접촉선으로 색을 잇는다."""
    x, y, z = points.T
    near = (
        (abs(x) > 10)
        & (abs(x) < 66)
        & (y > 810)
        & (y < 847)
        & (z > 37)
        & (np.arange(len(x)) < SOCKET_START)
    )
    rgb = np.maximum(colors, 0) ** (1 / 2.2) * 255
    skin = (
        near
        & (rgb[:, 0] > 210)
        & (rgb[:, 1] > 130)
        & (rgb[:, 2] > 75)
        & (rgb[:, 1] < 208)
    )
    tree = cKDTree(points[skin])
    result = colors.copy()
    for side in range(2):
        start = LID_START + side * LID_ROWS * RING_SIZE
        grid = np.arange(start, start + LID_ROWS * RING_SIZE).reshape(
            LID_ROWS, RING_SIZE
        )
        rim = points[grid[0]]
        distance, neighbors = tree.query(rim, k=80)
        weights = np.exp(-distance / 4)
        tint = (weights[:, :, None] * rgb[skin][neighbors]).sum(1) / weights.sum(1)[
            :, None
        ]
        chosen = np.flatnonzero(near & (x * (1 - 2 * side) > 0))
        dist, index = cKDTree(rim).query(points[chosen], k=5)
        alpha = np.clip((8 - dist[:, 0]) / 6, 0, 1)
        alpha = alpha * alpha * (3 - 2 * alpha)
        base = rgb[chosen] * (1 - alpha[:, None]) + alpha[:, None] * tint[index].mean(1)
        result[chosen] = (base / 255) ** 2.2
        upper = np.zeros(RING_SIZE, bool)
        upper[(upper_indices(side) - start) % RING_SIZE] = True
        v = np.linspace(0, 1, 16)[:, None, None]
        fold = np.sin(np.pi * v) * np.where(upper[:, None], 1.0, 0.45)
        painted = tint[None, :, :] + strength * (fold * [7, 4, 2] - v**4 * [20, 29, 22])
        result[grid[:16]] = (np.clip(painted, 0, 255) / 255) ** 2.2
        result[grid[16:]] = (
            np.clip(painted[15:0:-1] - strength * np.array([28, 30, 22]), 0, 255) / 255
        ) ** 2.2
    return result


def upper_indices(side):
    """고정된 두상 토폴로지에서 안쪽부터 바깥쪽으로 위 눈꺼풀 접촉선을 반환한다."""
    return (
        LID_START
        + (side * LID_ROWS + CONTACT_ROW) * RING_SIZE
        + np.arange(29, -27, -1) % RING_SIZE
    )


def strip(rim, closed, sign, style=LashStyle()):
    """뿌리를 따라 얇은 폐곡면을 만들고 눈을 감으면 끝이 아래로 기울어진다. 단위는 mm다."""
    rows = []
    u = np.linspace(0, 1, len(rim))
    taper = 0.10 + 0.90 * np.sin(u * np.pi) ** 0.65
    length = (2.8 + 2 * u) * taper * style.length
    for v in np.linspace(0, 1, 6):
        mid = rim.copy()
        mid[:, 0] += sign * v * u**4 * style.wing
        mid[:, 1] += length * ((0.14 - 0.62 * closed) * v + style.curl * v * v)
        mid[:, 2] += ROOT_GAP_MM + length * v
        half = (0.06 + 0.32 * taper) * (1 - 0.78 * v) * style.thickness
        rows.append((mid - [0, 1, 0] * half[:, None], mid + [0, 1, 0] * half[:, None]))
    rings = np.stack(
        [row[0] for row in rows] + [row[1] for row in reversed(rows)], axis=1
    )
    grid = np.arange(rings.size // 3).reshape(rings.shape[:2])
    a, b = grid[:-1], grid[1:]
    c, d = np.roll(a, -1, 1), np.roll(b, -1, 1)
    triangles = [
        np.stack([a, b, c], axis=-1).reshape(-1, 3),
        np.stack([b, d, c], axis=-1).reshape(-1, 3),
    ]
    pts = rings.reshape(-1, 3)
    for border in (grid[0], grid[-1][::-1]):
        # 끝의 곡률을 따라 위아래를 한 칸씩 연결해 오목한 단면의 교차를 피한다.
        lower, upper = np.split(border, 2)
        upper = upper[::-1]
        triangles.extend(
            [
                np.column_stack([lower[:-1], lower[1:], upper[:-1]]),
                np.column_stack([lower[1:], upper[1:], upper[:-1]]),
            ]
        )
    faces = np.vstack(triangles)
    if sign < 0:
        faces = faces[:, ::-1]
    return pts / 1000, faces


def corner_preserving_strip(
    rim, closed, sign, baseline, style, taper_fraction, *, depth_scale=1.0
):
    """안쪽부터 정렬한 접촉선을 따라 눈꼬리에서 기존 단면으로 복귀한다. 교차는 개폐 중에도 별도 검사한다."""
    if not 0 < taper_fraction <= 1 or len(rim) < 2:
        raise ValueError("눈꼬리 감쇠 구간과 접촉선 길이를 확인하세요.")
    if not 0 < depth_scale <= 1:
        raise ValueError("속눈썹의 전방 길이 비율을 확인하세요.")
    original, faces = strip(rim, closed, sign, baseline)
    proposed, _ = strip(rim, closed, sign, style)
    distance = 1 - np.linspace(0, 1, len(rim))
    t = np.clip(distance / taper_fraction, 0, 1)
    weight = t**2 * (3 - 2 * t)
    section_size = len(original) // len(rim)
    blend = np.repeat(weight, section_size)[:, None]
    if depth_scale < 1:
        # 정면 두께와 뿌리는 유지하면서 날개의 전방 돌출만 줄인다.
        depth = proposed.reshape(len(rim), section_size, 3)[:, :, 2]
        root = depth[:, :1]
        depth[:] = root + (depth - root) * depth_scale
    result = original + blend * (proposed - original)
    return result, faces


def clean_skin(points, colors):
    """지정된 고정 속눈썹 채색과 움직이는 위 눈꺼풀의 중복 채색만 제거한다."""
    x, y, z = points.T
    mask = (
        (abs(x) > 15)
        & (abs(x) < 62)
        & (y > 826)
        & (y < 844)
        & (z > 41)
        & (np.arange(len(x)) < SOCKET_START)
    )
    rgb = np.maximum(colors, 0) ** (1 / 2.2) * 255
    blend = np.clip((236 - rgb[:, 0]) / 28, 0, 1) * mask
    result = colors.copy()
    result[mask] = (
        (rgb[mask] * (1 - blend[mask, None]) + SKIN * blend[mask, None]) / 255
    ) ** 2.2
    for side in range(2):
        rows = (
            upper_indices(side)[None, :]
            + np.arange(-CONTACT_ROW, LID_ROWS - CONTACT_ROW)[:, None] * RING_SIZE
        )
        result[rows] = (SKIN / 255) ** 2.2
    return result


def build(source, style=None):
    if hashlib.sha256(source).hexdigest() != SOURCE_HASH:
        raise ValueError("r27.38의 눈꺼풀 정점 순서를 확인하세요.")
    model = geometry.parse_binary_model(source)
    _, primitive, points, _, _ = surface.read_part(model, 0)
    attrs = primitive[display_glb.ATTRIBUTES]

    def vector(values):
        return model.append_accessor_values(
            values, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    key = appearance.VERTEX_COLOR_FIELD
    colors = clean_skin(points * 1000, model.read_accessor_values(attrs[key]))
    if style is not None:
        colors = shade_lids(points * 1000, colors, style.lid_shading)
    style = style or LashStyle()
    attrs[key] = vector(colors)
    append_strips(model, primitive, points, style, upper_indices)
    return display_glb.compact(model.serialize_binary_model())


def append_strips(model, primitive, points, style, indices_for_side, builder=strip):
    """입력별 눈꺼풀 경계에서 양쪽 속눈썹과 감김 타깃을 추가한다."""
    key = appearance.VERTEX_COLOR_FIELD

    def vector(values):
        return model.append_accessor_values(
            values, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    for side, sign in enumerate((1, -1)):
        indices = indices_for_side(side)
        delta = model.read_accessor_values(
            primitive[display_glb.TARGETS][side][geometry.VERTEX_POSITION_FIELD]
        )
        rest, faces = builder(points[indices] * 1000, 0, sign, style)
        closed, _ = builder((points[indices] + delta[indices]) * 1000, 1, sign, style)
        modeling.append_mesh_geometry(
            model, LABELS[side], rest, faces, [1, 1, 1, 1], model.names[ocular_rig.ROOT]
        )
        mesh = model.meshes[-1]
        mesh.update(
            weights=[0.0],
            extras={modeling.MORPH_NAMES: [replay_lids.BLINK_NAMES[side]]},
        )
        part = mesh[replay_mouth.PRIMITIVES][0]
        part[display_glb.ATTRIBUTES][key] = vector(
            np.tile((COLOR / 255) ** 2.2, (len(rest), 1))
        )
        normals = surface.calculate_vertex_normals(
            closed, faces
        ) - surface.calculate_vertex_normals(rest, faces)
        part[display_glb.TARGETS] = [
            {
                geometry.VERTEX_POSITION_FIELD: vector(closed - rest),
                geometry.VERTEX_NORMAL_FIELD: vector(normals),
            }
        ]


def verify_blink(blob, indices_for_side=upper_indices):
    """저장본에서 좌우 동시 개폐 11단계와 윙크 양쪽의 추종 및 국소 교차를 검사한다."""
    from . import contacts, topology

    model = geometry.parse_binary_model(blob, readonly=True)
    parts = [surface.read_part(model, i) for i in (0, 1, 2, 8, 9)]
    head = parts[0]

    def motion(part, index):
        return model.read_accessor_values(
            part[1][display_glb.TARGETS][index][geometry.VERTEX_POSITION_FIELD]
        )

    lids = [motion(head, side) for side in range(2)]
    lashes = [motion(part, 0) for part in parts[3:]]
    poses = [(v, v) for v in np.linspace(0, 1, 11)] + [(0, 1), (1, 0)]
    # 선형 모프의 양 끝을 포함하는 범위로 한 번 거른 뒤 각 자세에서 정확히 재검사한다.
    endpoints = np.vstack([
        part[2] + value * lashes[side]
        for side, part in enumerate(parts[3:]) for value in (0, 1)
    ])
    low, high = endpoints.min(0) - 0.001, endpoints.max(0) + 0.001
    minimum = head[2] + np.minimum(lids[0], 0) + np.minimum(lids[1], 0)
    maximum = head[2] + np.maximum(lids[0], 0) + np.maximum(lids[1], 0)
    possible = np.ones(len(head[3]), dtype=bool)
    for axis in range(3):
        possible &= (maximum[:, axis] >= low[axis])[head[3]].any(1)
        possible &= (minimum[:, axis] <= high[axis])[head[3]].any(1)
    swept = head[3][possible]
    worst = 0.0
    for pose in poses:
        points = head[2] + pose[0] * lids[0] + pose[1] * lids[1]
        strips = []
        for side, part in enumerate(parts[3:]):
            vertices = part[2] + pose[side] * lashes[side]
            roots = (vertices[::12] + vertices[11::12]) / 2
            offsets = (roots - points[indices_for_side(side)]) * 1000
            worst = max(
                worst,
                float(np.linalg.norm(offsets - [0, 0, ROOT_GAP_MM], axis=1).max()),
            )
            if worst > 0.001 or topology.self_intersections(vertices, part[3])["count"]:
                raise ValueError(f"속눈썹 추종 또는 자기 교차 실패 {pose}")
            strips.append((vertices, part[3]))
        bounds = np.vstack([v for v, _ in strips])
        triangles = points[swept]
        nearby = (
            (triangles.max(1) >= bounds.min(0) - 0.001)
            & (triangles.min(1) <= bounds.max(0) + 0.001)
        ).all(1)
        check = [(points, swept[nearby]), parts[1][2:4], parts[2][2:4], *strips]
        if contacts.inspect(check, {3, 4}, cross_only=True):
            raise ValueError(f"속눈썹과 안구 또는 두상 사이에 접촉이 있습니다 {pose}")
    return dict(poses=len(poses), maxRootErrorMm=worst, rootOffsetMm=ROOT_GAP_MM)
