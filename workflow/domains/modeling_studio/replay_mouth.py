"""r27.31 재생성본에 입술 절개, 구강 내벽, 하악 스킨과 치열을 추가한다."""

import hashlib
import numpy as np

from . import (
    dentition,
    display_glb,
    facial_expression,
    geometry,
    modeling,
    ocular_rig,
    surface,
)
from .facial_expression import smooth

LID_HASH = "fe41bc41f5c2d0ff0832066a582bb0067bbe05ffbd4dc271f4f99e93d8844c09"
JAW = "Jaw"
TONGUE = "Tongue"
PIVOT = np.array([0, 0.797, 0.007])
SEAM_CENTER = 129633
STRIDE = 480
HALF_COUNT = 29
PRIMITIVES = "primitives"
# 구강 안쪽으로 진행하는 반폭, 반높이, 깊이, 높이 중심(mm)
SECTIONS = [
    (19.6, 0.48, 2, 768.5),
    (19, 1.25, 4, 768.6),
    (19, 2.7, 6, 768.7),
    (20, 4.8, 8, 768.7),
    (21, 7, 10, 768.6),
    (23, 11, 14, 768),
    (25, 14, 19, 767),
    (27, 16, 26, 766),
    (28, 17, 33, 765),
    (28, 17, 40, 765),
    (26, 16, 48, 765),
    (23, 14, 56, 765),
    (18, 11, 63, 765),
    (12, 7, 67, 765),
    (6, 4, 69, 765),
]


def _jaw_weights(points, rim, sine):
    weights = smooth((785 - points[:, 1]) / 44) * smooth((points[:, 2] + 10) / 55)
    columns = np.arange(-65, 66)
    reach = np.cos(np.pi * 0.5 * np.clip(columns / HALF_COUNT, -1, 1))
    for row in range(-17, 18):
        indices = SEAM_CENTER + row * STRIDE + columns % STRIDE
        strength = smooth((65 - abs(columns)) / 36) * smooth((18 - abs(row)) / 14)
        local = 0.5 + 0.47 * np.sign(row) * reach
        weights[indices] = weights[indices] * (1 - strength) + local * strength
    weights[rim] = 0.5 - 0.47 * sine
    return weights


def _cavity(points, triangles, colors):
    """입꼬리는 공유하고 아랫입술 쪽 면만 복제 정점으로 바꿔 내벽까지 잇는다."""
    seam = SEAM_CENTER + np.arange(-HALF_COUNT, HALF_COUNT + 1) % STRIDE
    copies = seam[1:-1]
    lower = np.r_[seam[0], len(points) + np.arange(len(copies)), seam[-1]]
    replace = np.arange(len(points))
    replace[seam] = lower
    bottom = np.isin(triangles, seam + STRIDE).any(1)
    fixed = triangles.copy()
    fixed[bottom] = replace[triangles[bottom]]
    rim = np.r_[seam[::-1], lower[1:-1]]
    angle = np.linspace(0, 2 * np.pi, len(rim), endpoint=False)
    co, si = np.cos(angle), np.sin(angle)
    vertices = np.vstack([points, points[copies]])
    vertices[rim, 1] += 0.045 * si
    start = vertices[rim]
    weights = _jaw_weights(vertices, rim, si)
    colors = np.vstack([colors, colors[copies]])
    faces = [fixed]
    for width, height, depth, center in SECTIONS:
        row = np.c_[
            width * co,
            center + height * si,
            86 - depth - 10 * co**2 * (1 - smooth(depth / 43)),
        ]
        blend = smooth(depth / 9)
        row[:, :2] = start[:, :2] * (1 - blend) + row[:, :2] * blend
        row[:, 2] = start[:, 2] * (1 - blend) + blend * (row[:, 2] + depth) - depth
        row[:, 1] -= 0.44 * np.exp(-(((depth - 2) / 2) ** 2))
        next_ring = len(vertices) + np.arange(len(rim))
        following = np.roll(rim, -1)
        faces.extend(
            [
                np.c_[rim, following, next_ring],
                np.c_[following, np.roll(next_ring, -1), next_ring],
            ]
        )
        rim = next_ring
        vertices = np.vstack([vertices, row])
        colors = np.vstack([colors, np.tile([0.14, 0.019, 0.022], (len(row), 1))])
        falloff = smooth(depth / 18)
        weights = np.r_[
            weights,
            0.5 - 0.47 * ((1 - falloff) * si + falloff * np.clip(1.55 * si, -1, 1)),
        ]
    faces.append(np.c_[rim, np.roll(rim, -1), np.full(len(rim), len(vertices))])
    return (
        np.vstack([vertices, [0, 765, 16]]) / 1000,
        np.vstack(faces),
        np.vstack([colors, [0.065, 0.005, 0.009]]),
        np.r_[weights, 0.5],
    )


def _bind(model, part, weights):
    root = model.names[ocular_rig.ROOT]
    jaw = model.append_model_node(JAW, root, translation=PIVOT.tolist())
    matrices = np.tile(np.eye(4), (2, 1, 1))
    matrices[1, :3, 3] = -PIVOT
    skins = model.document[ocular_rig.SKINS]
    model.nodes[part[0]][ocular_rig.SKIN] = len(skins)
    skins.append(
        dict(
            skeleton=root,
            joints=[root, jaw],
            inverseBindMatrices=model.append_accessor_values(
                matrices.transpose(0, 2, 1), geometry.GLB_MATRIX_FORMAT
            ),
        )
    )
    attrs = part[1][display_glb.ATTRIBUTES]
    joints = np.tile([0, 1, 0, 0], (len(weights), 1)).astype(np.uint16)
    attrs[geometry.VERTEX_JOINT_FIELD] = model.append_accessor_values(
        joints, geometry.GLB_QUATERNION_FORMAT, ocular_rig.UNSIGNED_SHORT
    )
    attrs[geometry.VERTEX_WEIGHT_FIELD] = model.append_accessor_values(
        np.c_[1 - weights, weights, np.zeros((len(weights), 2))],
        geometry.GLB_QUATERNION_FORMAT,
    )
    return root, jaw


def _tongue():
    theta = np.arange(24) * np.pi / 12
    rows = []
    for angle in np.linspace(-1.48, 1.48, 20):
        radius = np.cos(angle) ** 0.7
        rows.append(
            np.c_[
                radius * 11 * np.cos(theta),
                762 + radius * 3.4 * np.sin(theta),
                np.full(24, 42 + 13 * np.sin(angle)),
            ]
        )
    return dentition.closed_rings(rows)


def _add_parts(model, root, jaw):
    for label, (vertices, indices) in [
        *dentition.arch_parts().items(),
        (TONGUE, _tongue()),
    ]:
        upper = label in (dentition.UPPER, dentition.UPPER_GUM)
        color = [248, 235, 216] if label in dentition.CROWN_WIDTHS else [178, 76, 82]
        if label == TONGUE:
            color = [185, 73, 85]
        else:
            vertices = vertices + [0, 766, 46]
        local = vertices / 1000 if upper else vertices / 1000 - PIVOT
        modeling.append_mesh_geometry(
            model, label, local, indices, [1, 1, 1, 1], root if upper else jaw
        )
        attrs = model.meshes[-1][PRIMITIVES][0][display_glb.ATTRIBUTES]
        attrs[dentition.COLOR] = model.append_accessor_values(
            np.tile((np.array(color) / 255) ** 2.2, (len(vertices), 1)),
            geometry.GLB_VECTOR_FORMAT,
        )


def build(blob):
    if hashlib.sha256(blob).hexdigest() != LID_HASH:
        raise ValueError("r27.31의 입술 경계를 확인할 수 없습니다.")
    model = geometry.parse_binary_model(blob)
    part = surface.read_part(model, 0)
    attrs = part[1][display_glb.ATTRIBUTES]
    colors = model.read_accessor_values(attrs[dentition.COLOR])
    points, faces, colors, weights = _cavity(part[2] * 1000, part[3], colors)
    surface.write_part(model, part, points, faces)
    attrs[dentition.COLOR] = model.append_accessor_values(
        colors, geometry.GLB_VECTOR_FORMAT
    )
    for target in part[1][display_glb.TARGETS]:
        for key, accessor in target.items():
            delta = model.read_accessor_values(accessor)
            padded = np.vstack([delta, np.zeros((len(points) - len(delta), 3))])
            target[key] = model.append_accessor_values(
                padded, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
            )
    _add_parts(model, *_bind(model, part, weights))
    return facial_expression.generate(
        model.serialize_binary_model(), [0, 0.7684, 0.0856], 0.0206
    )
