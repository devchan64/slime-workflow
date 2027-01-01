"""정면 +Z, 위 +Y인 마네킨의 영구치 28개와 잇몸을 생성한다. 치열 내부 계산 단위는 mm다."""

import numpy as np
from . import surface, geometry, display_glb

UPPER = "UpperTeeth"
LOWER = "LowerTeeth"
UPPER_GUM = "UpperGums"
LOWER_GUM = "LowerGums"
COLOR = "COLOR_0"
SKIN = "skin"
CROWN_WIDTHS = {
    UPPER: (6.0, 4.6, 5.1, 4.6, 4.5, 6.6, 6.1),
    LOWER: (4.15, 4.4, 4.9, 4.7, 4.8, 7.1, 6.6),
}
DEPTHS = {
    UPPER: (3.5, 3.4, 4.4, 5.7, 5.8, 6.9, 6.4),
    LOWER: (3.0, 3.1, 3.8, 4.7, 5.2, 6.0, 5.8),
}
HEIGHTS = {
    UPPER: (7.3, 6.6, 7, 6.65, 6.65, 6.85, 6.85),
    LOWER: (6.35, 6.1, 6.3, 5.8, 5.9, 6.05, 6.05),
}


def closed_rings(rows):
    rows = np.asarray(rows)
    count, width, _ = rows.shape
    points = np.vstack([rows.reshape(-1, 3), rows[0].mean(0), rows[-1].mean(0)])
    grid = np.arange(width * count).reshape(count, width)
    a, b = grid[:-1].ravel(), grid[1:].ravel()
    k, l = np.roll(grid, -1, 1)[:-1].ravel(), np.roll(grid, -1, 1)[1:].ravel()

    def cap(row, index):
        return np.c_[row, np.roll(row, -1), np.full(width, index)]

    faces = np.vstack(
        [
            np.c_[a, k, b],
            np.c_[k, l, b],
            cap(grid[0, ::-1], len(points) - 2),
            cap(grid[-1], len(points) - 1),
        ]
    )
    a, b, c = points[faces].transpose(1, 0, 2)
    if np.sum(np.cross(a, b) * c) < 0:
        faces = faces[:, ::-1]
    return points, faces


def arch(distance, depth, vertical, radius):
    """앞쪽 원호에서 뒤쪽 직선으로 접선이 이어지도록 호 길이를 좌표로 바꾼다."""
    angle = np.clip(distance / radius, -np.pi / 2, np.pi / 2)
    tail = np.maximum(abs(distance) - radius * np.pi / 2, 0)
    return np.stack(
        [
            (radius + depth) * np.sin(angle),
            vertical,
            (radius + depth) * np.cos(angle) - tail * 0.86,
        ],
        axis=-1,
    )


def crown_relief(index, upper, u, v):
    if index < 2:
        return (0.30 if index == 0 else 0.63) * u * u + 0.13 * u + 0.08 * v * v
    if index == 2:
        return 1.75 * abs(u + 0.10) + 0.23 * v * v
    if index < 5:
        peaks = [(0, 0.6, 1), (0, -0.55, 0.52 if not upper and index == 3 else 0.87)]
    else:
        peaks = [
            (-0.48, -0.52, 1),
            (0.48, -0.52, 0.85),
            (-0.48, 0.52, 0.95),
            (0.48, 0.52, 0.82),
        ]
        if not upper and index == 5:
            peaks = peaks[:2] + [
                (-0.61, 0.55, 0.95),
                (0, 0.6, 0.84),
                (0.62, 0.48, 0.70),
            ]
    return 1.2 - np.maximum.reduce(
        [amp * np.exp(-((u - x) ** 2 + (v - y) ** 2) / 0.21) for x, y, amp in peaks]
    )


def rounded(values, exponent):
    return np.sign(values) * abs(values) ** exponent


def crown(label, index, center, radius, neck):
    upper = label == UPPER
    sign = 1 if upper else -1
    width = CROWN_WIDTHS[label][index]
    depth = DEPTHS[label][index]
    height = HEIGHTS[label][index]
    count = 12 if index < 3 else 16
    angle = np.arange(count) * 2 * np.pi / count
    rows = []
    for fraction, scale in [
        (0, 0.27),
        (0, 0.59),
        (0.045, 0.84),
        (0.17, 0.97),
        (0.46, 1),
        (0.78, 0.94),
        (1, 0.77),
    ]:
        u = rounded(np.cos(angle), 0.48) * scale
        v = rounded(np.sin(angle), 0.58) * scale
        tip = crown_relief(index, upper, u, v)
        vertical = sign * (neck - (height - tip * (1 - fraction) ** 3) * (1 - fraction))
        taper = 0.32 + 0.68 * min(1, fraction * 1.9) if index < 2 else 1
        offset = depth * 0.5 * v * taper
        if index < 2:
            offset += 0.45 * (1 - fraction)
        rows.append(arch(center + (width - 0.13) * 0.5 * u, offset, vertical, radius))
    points, faces = closed_rings(rows)
    points[-2, 1] = sign * (neck - height + crown_relief(index, upper, 0.0, 0.0))
    return points, faces


def build_arch(label, radius, neck):
    widths = np.array(CROWN_WIDTHS[label])
    centers = np.cumsum(widths) - widths * 0.5
    vertices = []
    triangles = []
    for index, center in enumerate(centers):
        v, f = crown(label, index, center, radius, neck)
        for direction in [1, -1]:
            triangles.append((f if direction == 1 else f[:, ::-1]) + len(vertices))
            vertices.extend(v * [direction, 1, 1])
    rows = []
    angle = np.arange(8) * np.pi / 4
    sign = 1 if label == UPPER else -1
    for distance in np.linspace(-widths.sum(), widths.sum(), 57):
        depth = np.interp(abs(distance), centers, DEPTHS[label]) * 0.52
        scallop = np.min(abs(centers - abs(distance)))
        height = (
            neck
            + 0.02
            + (1.16 - 0.65 * np.clip((abs(distance) - 22) / 8, 0, 1))
            * (1 + rounded(np.sin(angle), 0.5))
            + 0.08 * np.exp(-((scallop / 1.4) ** 2))
        )
        rows.append(
            arch(
                np.full(8, distance),
                depth * rounded(np.cos(angle), 0.6),
                sign * height,
                radius,
            )
        )
    return (np.array(vertices), np.vstack(triangles)), closed_rings(rows)


def arch_parts():
    """상악과 하악 순으로 치열과 잇몸의 로컬 좌표(mm)를 반환한다."""
    upper, ug = build_arch(UPPER, 17.7, 6.7)
    lower, lg = build_arch(LOWER, 15.6, 6.0)
    return {UPPER: upper, UPPER_GUM: ug, LOWER: lower, LOWER_GUM: lg}


def generate(blob, center=(0, 0.766, 0.046), scale=1.0):
    """기존 상하악 노드와 하악 본을 유지한다. 치열 외의 메시와 변형은 변경하지 않는다."""
    origin = np.asarray(center, float)
    if origin.shape != (3,) or not np.isfinite(origin).all() or not 0 < scale < np.inf:
        raise ValueError("치열 중심과 배율을 확인하세요.")
    model = geometry.parse_binary_model(blob)
    replacements = arch_parts()
    for index, (node, primitive, _, _) in enumerate(list(model.collect_mesh_parts())):
        label = model.nodes[node].get("name")
        if label not in replacements:
            continue
        vertices, faces = replacements.pop(label)
        part = surface.read_part(model, index)
        surface.require_editable(model, part)
        if (
            SKIN in model.nodes[node]
            or set(primitive["attributes"]) - surface.SHAPE_ATTRIBUTES - {COLOR}
            or len(model.meshes[model.nodes[node]["mesh"]]["primitives"]) != 1
        ):
            raise ValueError("각 치열과 잇몸은 독립된 단일 메시여야 합니다.")
        surface.write_part(model, part, origin + vertices * scale / 1000, faces)
        color = [248, 235, 216] if label in CROWN_WIDTHS else [178, 76, 82]
        primitive["attributes"][COLOR] = model.append_accessor_values(
            np.tile((np.array(color) / 255) ** 2.2, (len(vertices), 1)),
            geometry.GLB_VECTOR_FORMAT,
        )
    if replacements:
        raise ValueError("상하 치아와 잇몸 메시가 모두 필요합니다.")
    return display_glb.compact(model.serialize_binary_model())
