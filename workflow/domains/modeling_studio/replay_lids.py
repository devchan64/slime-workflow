"""재생성한 r27.47의 안와 경계에 양쪽 눈꺼풀과 독립 눈 감기 변형을 잇는다."""

import hashlib

import numpy as np
from scipy.spatial import cKDTree

from . import (
    appearance,
    display_glb,
    geometry,
    modeling,
    ocular_rig,
    patch_rebuild,
    surface,
)

RIG_HASH = "fb8820641c5794db0c0aff538bd14adce971ff1e4bb31be9ae1b3e33aac3d40f"
SOCKET_START = 160671
CENTER = np.array([0.0347, 0.82968, 0.047])
RADIUS = 0.0185
IRIS_RADIUS = 0.0099
BLINK_NAMES = ["Blink_L", "Blink_R"]
NEUTRAL = 0.16
REFLECT = np.array([-1, 1, 1])


def _layers(rim, closure):
    """mm 단위의 외곽에서 안구를 감싸는 앞면 16줄과 뒷면 15줄을 구성한다."""
    x, y, z = rim.T
    u = (x - x.min()) / np.ptp(x)
    arch = np.sin(np.pi * u)
    middle = y[x.argmin()] * (1 - u) + y[x.argmax()] * u - 3.1 * arch
    contact = rim.copy()
    contact[:, 0] += (0.03 + 0.04 * closure) * (0.5 - u)
    contact[:, 1] += (middle - y) * (
        0.05 + (0.944 - 0.04 * (abs(u - 0.5) * 2) ** 24) * closure
    )
    cx, cy, cz = CENTER * 1000
    depth = cz + np.sqrt(np.maximum(0, 19.35**2 - (x - cx) ** 2 - (middle - cy) ** 2))
    profile = np.interp(
        x,
        [19, 23, 29, 35, 40, 44, 48, 51, 53, 54.38],
        [69, 69.5, 69, 68, 66.5, 64.5, 61, 57, 54, 51.55],
    )
    contact[:, 2] = (
        z + (0.1 + 0.84 * closure) * (np.maximum(profile, depth + 1.25) - z) + 0.05
    )
    rows = []
    for v in np.linspace(0, 1, 17)[1:]:
        row = (1 - v) * rim + v * contact
        row[:, 2] += 0.25 * closure * np.sin(np.pi * v) * arch
        rows.append(row)
    thickness = 0.18 + 0.24 * closure
    back = contact.copy()
    back[:, 1] -= 0.24 * closure * arch * (1 + 2 * np.exp(-(((u - 0.93) / 0.06) ** 2)))
    back[:, 2] -= thickness
    for v in np.linspace(0, 1, 16)[:-1]:
        row = back * (1 - v) + v * (rim - [0, 0, thickness])
        row[:, 2] += 0.25 * closure * np.sin(np.pi * v) * arch
        rows.append(row)
    return np.vstack(rows)


def _connect(points, faces):
    mirror = cKDTree(points).query(points * REFLECT)[1]
    if not np.allclose(points[mirror], points * REFLECT):
        raise ValueError("안와 대칭이 일치하지 않습니다.")
    inner = faces >= SOCKET_START
    outer = np.array(patch_rebuild.disk_rim(faces[inner.any(1)]))
    pairs = {a: c for a, _, c in faces[inner.sum(1) == 1]}
    ring = np.array([pairs[i] for i in outer])
    cut = inner.sum(1) % 3 > 0
    cut |= np.isin(faces, mirror[SOCKET_START:]).sum(1) % 3 > 0
    opened = _layers(points[outer], NEUTRAL)
    closed = _layers(points[outer], 1.0)
    start = len(points)
    end = start + len(opened)
    grid = np.vstack([outer, np.arange(start, end).reshape(-1, len(outer)), ring])
    adjacent = np.roll(grid, -1, 1)
    a, b = grid[:-1].ravel(), grid[1:].ravel()
    c, d = adjacent[:-1].ravel(), adjacent[1:].ravel()
    patch = np.vstack([np.c_[a, c, b], np.c_[c, d, b]])
    reflected = np.r_[mirror, np.arange(end, end + len(opened))]
    joined = np.vstack([faces[~cut], patch, reflected[patch[:, ::-1]]])

    def both(rows):
        return np.vstack([points, rows, rows * REFLECT])

    return outer, both(opened), both(closed), joined


def build(split):
    """입력 레시피 해시가 달라지면 고정 정점 범위를 적용하기 전에 중단한다."""
    rig = ocular_rig.build(split, CENTER, RADIUS, IRIS_RADIUS)
    if hashlib.sha256(rig).hexdigest() != RIG_HASH:
        raise ValueError("재생성한 r27.47 안와 리깅이 필요합니다.")
    model = surface.parse_binary_model(rig)
    part = surface.read_part(model, 0)
    rim, base, closed, triangles = _connect(part[2] * 1000, part[3])
    surface.write_part(model, part, base / 1000, triangles)
    attrs = part[1][ocular_rig.ATTRIBUTES]

    def vector(values):
        return model.append_accessor_values(
            values.astype("f"), geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    colors = model.read_accessor_values(attrs[appearance.VERTEX_COLOR_FIELD])
    skin = np.array([239, 170, 127]) / 255
    layers = np.tile(skin**2.2, (31, len(rim), 1))
    edge = colors[rim] ** (1 / 2.2)
    layers[14:18] = (0.22 * edge + 0.78 * skin) ** 2.2
    layers[15:17] = edge**2.2
    layers = layers.reshape(-1, 3)
    attrs[appearance.VERTEX_COLOR_FIELD] = vector(np.vstack([colors, layers, layers]))
    model.meshes[0].update(
        weights=[0.0, 0.0], extras={modeling.MORPH_NAMES: BLINK_NAMES}
    )
    normals = model.read_accessor_values(attrs[geometry.VERTEX_NORMAL_FIELD])
    targets = []
    for sign in (1, -1):
        delta = (closed - base) / 1000
        delta[sign * base[:, 0] < 0] = 0
        moved = surface.calculate_vertex_normals(
            (base / 1000 + delta).astype("f"), triangles
        )
        targets.append(
            {
                geometry.VERTEX_POSITION_FIELD: vector(delta),
                geometry.VERTEX_NORMAL_FIELD: vector(moved - normals),
            }
        )
    part[1][display_glb.TARGETS] = targets
    return model.serialize_binary_model()
