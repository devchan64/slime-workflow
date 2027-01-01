"""표준 마네킨 r27.1 두상 전용 조형 레시피. 새 원화에는 단면과 기준점을 다시 잡는다."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import (
    binary_erosion,
    gaussian_filter,
    gaussian_filter1d,
    map_coordinates,
)
from scipy.optimize import minimize
from scipy.spatial import cKDTree

from . import (
    appearance,
    head_sheet,
    modeling,
    section_review,
    service,
    surface,
    topology,
)
from . import depth_contours as dc
from . import head_review as hr

MESH_NAME = "Head"
COMPARISON = "comparison.png"
DETAIL = "face.png"
METRICS = "metrics.json"
VIEW_FILE = "views.json"
CALIBRATION = "calibration.json"
MODEL_FILE = "head.glb"
REFERENCE_HASH = "42d8fe8b94aa9c1731e4831fa06cf013fe0579e212f3c57a5bc42803d2fb13ac"

N = 240


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def bell(x, y, w, h):
    return np.exp(-((x / w) ** 2) - (y / h) ** 2)


def front_layers(depth, mask, rows, distances, center, scale):
    # 좌우의 유효한 등고선만 합친다. 1mm 등급이며 배경이나 잘린 부분은 제외한다.
    valid = binary_erosion(mask, iterations=2) & (depth > -0.95)
    levels = np.rint(depth * scale)
    bands = gaussian_filter(levels * valid, 1.15)
    weights = gaussian_filter(valid.astype(float), 1.15)

    def sample(layer):
        return sum(
            map_coordinates(
                layer,
                [np.broadcast_to(rows, distances.shape), center + sign * distances],
                order=1,
            )
            for sign in (-1, 1)
        )

    values = sample(bands) / np.maximum(sample(weights), 0.01)
    return np.where(sample(weights) > 0.15, values, np.nan)


def auricle(x, y, z, depths, silhouettes):
    # 정면의 행별 외곽과 실제 깊이 등급으로 먼저 앞면을 고정한다.
    rows = np.arange(414)
    radii = (413 - silhouettes[0, :, ::-1].argmax(1) - silhouettes[0].argmax(1)) / 2
    radius = np.interp(y[:, 0], rows, gaussian_filter1d(radii, 1.35))[:, None]
    height = (y - 219) / 49
    root = x[:, 112:113]
    reach = np.maximum(5, radius - root)
    t = np.linspace(0, 1, 25)[None, :]
    front_x = root + reach * np.sin(t * np.pi / 2)
    front = front_layers(depths[0], silhouettes[0], y, front_x, 207, 239)
    rear = front_layers(depths[4], silhouettes[4], y, front_x, 206, 227)

    def relative(levels):
        avg = np.nansum(levels, axis=1, keepdims=True) / np.maximum(
            1, np.isfinite(levels).sum(axis=1, keepdims=True)
        )
        return gaussian_filter(np.nan_to_num(levels - avg).clip(-6, 6), (1.6, 1))

    u = (front_x - root) / reach
    ring = np.hypot((u - 0.5) * 1.8, height)
    start = -4 + 7 * height - 11 * height**2
    # 측면의 귓바퀴 폭으로 카메라 축을 정합한다.
    rim = -45 + 11 * height + 17 * height**2
    slope = start + (rim - start) * u
    relief = (
        6 * bell(ring - 0.8, 0, 0.14, 1)
        + 3 * bell(ring - 0.45, 0, 0.16, 1)
        - 4 * bell(u - 0.4, height - 0.12, 0.15, 0.32)
    )
    front_z = slope + 0.76 * relative(front) + 1.25 * relief
    # 후면은 앞면을 침범하지 않도록 등고선 차이에 따른 두께를 제한한다.
    thickness = np.clip(16 + relative(rear) * 0.85 + relative(front) * 0.45, 12, 20)
    rear_z = np.minimum(front_z - 7, slope - thickness)
    rear_z = front_z + (rear_z - front_z) * smooth((1 - t) / 0.26)
    for row in np.where((y[:, 0] > 163) & (y[:, 0] < 274))[0]:
        cols = np.r_[98, 112:137, 138:162:2, 166, 181]
        section_x = np.r_[
            x[row, 98], front_x[row], front_x[row, 22::-2], x[row, 166], x[row, 181]
        ]
        section_z = np.r_[
            z[row, 98], front_z[row], rear_z[row, 22::-2], z[row, 166], z[row, 181]
        ]
        section_x[-3] -= 3
        curve = PchipInterpolator(cols, np.c_[section_x, section_z])(np.arange(99, 181))
        blend = smooth((y[row, 0] - 164) / 18) * smooth((274 - y[row, 0]) / 18)
        for field, values in zip([x, z], curve.T):
            extent = smooth((np.arange(99, 181) - 99) / 14) * smooth(
                (177 - np.arange(99, 181)) / 22
            )
            field[row, 99:181] += extent * blend * (values - field[row, 99:181])
    strength = smooth((y - 147) / 21) * smooth((296 - y) / 20)
    band = np.arange(x.shape[1])[None, :]
    weight = (
        strength
        * smooth((band - 92) / 20)
        * smooth((187 - band) / 19)
        * (1 - 0.94 * bell(band - 128, 0, 17, 1))
    )
    for field in (x, z):
        field += weight * (gaussian_filter(field, (6, 4)) - field)
    # 높이축으로 귀 뿌리를 좁히고 귓불·위 테두리는 자유롭게 남긴다.
    return (
        y
        - 26
        * height
        * bell(height, 0, 1.1, 1)
        * (bell(band - 111, 0, 10, 1) + bell(band - 157, 0, 12, 1))
        + 12 * height * bell(band - 130, height, 10, 1.3)
    )


def generate(D, masks):
    """r27.1 원화의 414px 단면으로 양쪽 귀와 목을 포함한 폐곡면을 만든다."""
    # y, temple radius, occipital & anterior tangent
    keys = np.array(
        [
            [20, 0, -9, -9],
            [25, 35, -41, 27],
            [35, 59, -70, 55],
            [50, 79, -98, 81],
            [70, 96, -119, 102],
            [90, 108, -132, 117],
            [115, 115, -142, 130],
            [140, 117, -148, 136],
            [155, 117, -149, 137],
            [175, 115, -147, 132],
            [195, 112, -143, 126],
            [215, 109, -136, 128],
            [235, 105, -127, 131],
            [255, 100, -113, 134],
            [270, 96, -100, 137],
            [280, 92, -93, 136],
            [290, 87, -88, 133],
            [300, 80, -85, 130],
            [310, 71, -84, 128],
            [320, 68, -83, 126],
            [330, 65, -83, 124],
            [338, 64, -83, 119],
            [343, 64, -83, 111],
            [346, 64, -83, 97],
            [348, 64, -83, 68],
            [350, 64, -83, 44],
            [360, 64, -83, 43],
            [376, 65, -85, 43],
            [382, 63, -83, 41],
            [385, 43, -63, 21],
            [387, 0, -21, -21],
        ],
        float,
    )
    knots = np.sqrt(keys[:, 0] - 20)
    t = np.linspace(0, knots[-1], 241)
    t = np.unique(np.r_[t[(t < 10) | (t > 18.1)], np.linspace(10, 18.1, 190)])
    y = 20 + t[:, None] ** 2
    w, back, front = PchipInterpolator(knots, keys[:, 1:])(t).T[:, :, None]
    angle = np.arange(N + 1) * np.pi / N
    sn, cs = np.sin(angle), np.cos(angle)
    x = w * sn
    z = (back + front) / 2 + (front - back) / 2 * cs
    gate = smooth(cs * 3)
    # chin and jaw
    chin = smooth((y - 264) / 68)
    z += chin * ((-20 + np.where(cs > 0, front + 20, -back - 20) * cs) - z)
    z -= gate * chin * (sn**2) * 9 * smooth((350 - y) / 8)
    # forehead
    z += gate * (
        6 * bell(x - 65, y - 225, 40, 29)
        + 4 * bell(x - 51, y - 151, 48, 15)
        - 7 * bell(x - 57, y - 191, 37, 29)
    )
    z += gate * (
        12 * bell(x, y - 220, 14, 39)
        + 17 * bell(x, y - 244, 20, 17)
        + 7 * bell(x - 14, y - 249, 8, 8)
        - 4 * bell(x - 12, y - 254, 4, 2.2)
    )
    # lids
    u = (x - 55) / 29
    eye_y = y - 193 + u * 4
    r = np.hypot(u, eye_y / (14 - 3 * np.abs(u).clip(0, 1)))
    z += gate * (
        15 * bell(x - 55, eye_y, 27, 18)
        + 2 * bell(r - 1, 0, 0.15, 1)
        - 2 * bell(r - 1.4, 0, 0.15, 1) * smooth(-eye_y / 6)
    )
    # mouth
    v = y - 287 + 2 * (x / 33) ** 2
    z += (
        gate
        * bell(x, 0, 26, 1)
        * (
            7 * bell(v + 4, x - 9, 4, 32)
            + 6 * bell(v - 6, 0, 5, 1)
            - 3 * bell(v, 0, 1.4, 1)
        )
    )
    # pinna
    y = auricle(x, y, z, D, masks)
    # lower jaw undercut, descending from ramus to chin

    y = y - 7 * bell(y - 347, 0, 29, 1) * smooth((z + 15) / 50) * smooth((112 - z) / 72)
    y += 2 * smooth((y - 355) / 16) * (cs**2 - 1)

    blend = smooth((y - 265) / 50)
    x += blend * (gaussian_filter1d(x, 3, axis=0) - x)
    z += blend * (gaussian_filter1d(z, 2, axis=0) - z)

    x = gaussian_filter(x, (1.4, 0.9))
    z = gaussian_filter(z, (1.2, 0.85))
    x[:, [0, -1]] = 0
    x += (
        smooth((y - 245) / 20)
        * smooth((285 - y) / 18)
        * (gaussian_filter1d(x, 3, axis=0) - x)
    )
    y -= (
        17
        * smooth((x - 5) / 71)
        * smooth((y - 281) / 63)
        * smooth((378 - y) / 26)
        * smooth((z + 25) / 60)
    )
    y -= 2 * bell(y - 345, 0, 23, 1) * smooth((90 - z) / 40) * smooth((z + 25) / 50)
    # 귓불 아래에서 턱끝으로 이어지는 하악선과 목의 경계를 나눈다.
    jaw = y - 287 - 0.46 * z
    jaw_band = smooth((z + 53) / 48) * smooth((117 - z) / 65) * smooth((x - 17) / 46)
    x += jaw_band * (3 * bell(jaw + 6, 0, 19, 1) - 5 * bell(jaw - 18, 0, 16, 1))
    # 귓바퀴 뒤에 남은 뿌리 접합부를 부드럽게 한다.
    ear = (
        smooth((x - 90) / 18)
        * smooth((y - 147) / 28)
        * smooth((288 - y) / 27)
        * smooth((26 - z) / 29)
    )
    z -= ear * 5
    # 이륜 상단과 귓불의 외연을 살리고 관자놀이 쪽 접합부를 좁힌다.
    local_height = (y - 219) / 46
    attachment = ear * bell(z + 10, 0, 19, 1) * smooth((x - 88) / 17)
    x -= 5 * attachment * bell(abs(local_height) - 0.78, 0, 0.3, 1)
    y -= 8 * local_height * attachment
    z += 6 * ear * bell(z + 48, 0, 27, 1) * bell(abs(local_height) - 1, 0, 0.28, 1)
    for field in (x, y, z):
        field += ear * 0.32 * (gaussian_filter(field, (3.4, 2.3)) - field)
    # 귀 테두리는 측면에서 뒷면까지 둥글게 돌아가도록 단면의 앞뒤를 각각 확장한다.
    band = np.arange(N + 1)[None, :]
    rim = ear * bell(band - 137, local_height, 10, 1.5)
    z -= 2 * rim
    x += 0.3 * rim * bell(local_height, 0, 0.8, 1)
    lobule = bell(x - 115, y - 257, 14, 13) * smooth((-z + 8) / 20)
    y += 6 * lobule
    y -= 6 * bell(x - 131, y - 178, 11, 12) * smooth((-z + 8) / 20)
    y -= 5 * bell(x - 98, y - 264, 7, 12) * smooth((-z + 8) / 20)
    x -= 5 * ear * bell(band - 154, local_height, 6, 1.1)
    for field in (x, y, z):
        field += 0.55 * ear * (gaussian_filter(field, (2.5, 1.8)) - field)
    half = np.stack([x, np.broadcast_to(y, x.shape), z], -1)
    rows = np.concatenate([half[1:-1], half[1:-1, -2:0:-1] * [-1, 1, 1]], 1)
    p = np.vstack([half[0, 0], rows.reshape(-1, 3), half[-1, 0]])
    grid = np.arange(len(rows) * 2 * N).reshape(-1, 2 * N) + 1
    grid = np.vstack([np.zeros(2 * N, int), grid, np.full(2 * N, len(p) - 1)])
    block = grid[:, : N + 1]
    a, b, c, d = block[:-1, :-1], block[:-1, 1:], block[1:, 1:], block[1:, :-1]
    faces = np.vstack(
        [np.stack([a, d, c], -1).reshape(-1, 3), np.stack([a, c, b], -1).reshape(-1, 3)]
    )
    faces = faces[
        (faces[:, 0] != faces[:, 2])
        & (faces[:, 0] != faces[:, 1])
        & (faces[:, 1] != faces[:, 2])
    ]
    mirror = np.r_[0, grid[1:-1, (-np.arange(2 * N)) % (2 * N)].ravel(), len(p) - 1]
    faces = np.vstack([faces, mirror[faces[:, ::-1]]])
    return p, faces, mirror


def camera(i, yaw, dx, dy=0, scale=1):
    return {
        "slot": i,
        "yaw": yaw,
        "elevation": 0.0,
        "scale": scale * 1550 / dc.camera.silhouette.ORTHO_PIXEL_SCALE,
        "offsetX": dx,
        "offsetY": dy,
    }


def world(p):
    return (p - [0, 207, 0]) * [1, -1, 1] / 1550 + dc.camera.CAMERA_PIVOT_POINT


INITIAL_VIEWS = [
    camera(i, a, x)
    for i, (a, x) in enumerate(
        zip([0, 36, 90, 149, 180, 211, 270, 324], [0, 4, -5, 1, 0, -3, 0, -6])
    )
]


def match(p, i, masks):
    """정수리와 목 밑을 제외한 좌우 외곽으로 초기 카메라를 정합한다."""
    y = np.arange(28, 376)
    a = masks[i][y]
    target = np.array([a.argmax(1), 413 - a[:, ::-1].argmax(1)])

    def loss(v):
        yaw, dx, dy, scale = v
        xx = p[:, 0] * np.cos(np.deg2rad(yaw)) + p[:, 2] * np.sin(np.deg2rad(yaw))
        yy = np.round(p[:, 1]).astype(int)
        points = []
        for sign in [-1, 1]:
            bound = np.full(414, -500.0)
            np.maximum.at(bound, yy, sign * xx)
            ok = bound > -499
            points.append(
                np.interp((y - dy - 207) / scale + 207, np.where(ok)[0], bound[ok])
                * sign
                * scale
                + 207
                + dx
            )
        error = np.mean(np.hypot(np.array(points) - target, 2))
        if i in (1, 7):
            # 앞 사선은 턱끝과 코끝을 함께 사용해야 투영축이 뒤로 밀리지 않는다.
            center = 207 + dx + np.sin(np.deg2rad(yaw)) * scale * np.array([155, 104])
            error += 0.44 * np.mean(
                np.hypot(center - ([298, 267] if i == 1 else [100, 137]), 2)
            )
        return error

    v = INITIAL_VIEWS[i]
    b = v["yaw"]
    args = minimize(
        loss,
        [b, v["offsetX"], 0, 1],
        method="Powell",
        bounds=[
            (b - 19, b + 19) if i % 2 else (b - 0.01, b + 0.01),
            (-25, 25),
            (-6, 6),
            (0.97, 1.04),
        ],
    )
    if not args.success:
        raise ValueError("시점 정합 실패")
    return camera(i, *args.x)


def fit(p, f, mirror, views, masks, D, *, slots=None):
    """각 방향의 가시 표면에 등고선 잔차를 투영하고 대칭 정점의 변위를 합친다."""
    normals = modeling.calculate_vertex_normals(world(p), f)
    total = np.zeros(len(p))
    weight = np.zeros(len(p))
    calibrations = []
    for i in range(len(views)) if slots is None else slots:
        v = views[i]
        d, b, _, _ = dc.rasterize(world(p), f, i, v)
        d, b = d[103:517], b[103:517]
        ok = binary_erosion(b & masks[i], iterations=6)
        y, x = np.indices(ok.shape)
        calibration = ok & (
            (y < 145) | (y > 294) | ((abs(x - 207) > 85) & (abs(x - 207) < 108))
        )
        a, c = dc.fit_relative_depth(D[i], d, calibration)
        calibrations.append([a, c])
        step = np.where((y > 154) & (y < 300), 2.0, 4.0)
        err = np.clip(
            (np.floor((D[i] * a + c) / step) - np.floor(d / step)) * step, -8, 8
        )
        err = gaussian_filter(ok * err, 5) / np.maximum(
            0.25, gaussian_filter(ok.astype(float), 5)
        )
        pix = dc.project(world(p), i, v)
        coords = [pix[:, 1] - 103, pix[:, 0]]
        theta = np.deg2rad(v["yaw"])
        facing = np.maximum(0, normals @ [-np.sin(theta), 0, np.cos(theta)])
        dist = map_coordinates(d, coords, order=1) - pix[:, 2]
        confidence = facing**3 * smooth((6 - abs(dist)) / 5)
        total += confidence * map_coordinates(err, coords, order=1)
        weight += confidence
    delta = (total + total[mirror]) / (weight + weight[mirror] + 0.5)
    x, y, _z = p.T
    zone = smooth((y - 40) / 80) * smooth((349 - y) / 46)
    # direct contour residual in mm, feathered across the mirrored ring chart
    field = delta[1:-1].reshape(-1, 2 * N)
    delta[1:-1] = gaussian_filter(field, (3, 3), mode=("nearest", "wrap")).ravel()
    move = delta[:, None] * normals * [1, -1, 1] * zone[:, None]
    for axis in range(3):
        field = move[1:-1, axis].reshape(-1, 2 * N)
        field[:] = gaussian_filter(field, (5, 5), mode=("nearest", "wrap"))
    q = p + 0.37 * move
    return (q + q[mirror] * [-1, 1, 1]) / 2, calibrations


def paint(p, rgb):
    x, y, z = p.T
    skin = np.tile([250.0, 183.0, 128.0], (len(p), 1))

    def sample(i, cx, cy):
        return np.stack(
            [
                map_coordinates(
                    rgb[i, :, :, ch].astype(float), [cy, cx], order=1, mode="nearest"
                )
                for ch in range(3)
            ],
            axis=1,
        )

    color = sample(0, 207 + abs(x), y)
    k = (
        smooth((z - 55) / 32)
        * smooth((105 - abs(x)) / 18)
        * smooth((y - 98) / 32)
        * smooth((327 - y) / 27)
    )
    result = skin + (color - skin) * k[:, None]
    # 귓바퀴 자체의 좌표로 안쪽만 채색한다.
    h = (y - 219) / 49
    u = (abs(x) - 109 + 9 * h) / 34
    ear = sample(2, 164 + z + 32 - 9 * h, y - 4)
    face = sample(0, np.minimum(350, 207 + abs(x)), y)
    mix = smooth((z + 46 - 10 * h) / 20)
    ear = ear + (face - ear) * mix[:, None]
    ear = np.where((ear[:, 2] > 213)[:, None], skin, ear)
    band = (
        smooth((abs(x) - 98 + 9 * h) / 19)
        * smooth((y - 163) / 17)
        * smooth((273 - y) / 17)
        * smooth((-z + 9) / 18)
    )
    band *= smooth((z + 32 + 38 * u - 8 * h) / 12)
    # 표면을 따라 앞뒤 경계를 구분해 귓바퀴 뒤에 귀 속 색이 번지지 않게 한다.
    column = (np.arange(len(p)) - 1) % (2 * N)
    column = np.minimum(column, 2 * N - column)
    back = smooth((column - 133) / 9)
    rear = sample(4, np.minimum(350, 206 + abs(x)), y + 3)
    rear = np.where((rear[:, 2] > 205)[:, None], skin, rear)
    root = (
        smooth((abs(x) - 97 + 8 * h) / 20)
        * smooth((y - 163) / 17)
        * smooth((273 - y) / 17)
    )
    # 측면 이륜·대이륜 색이 뒷면으로 넘어가지 않게 귀 안쪽 좌표를 별도 투영한다.
    inner = sample(2, 163 + (0.72 * (z + 33) - 0.60 * (abs(x) - 125)), y - 4)
    inner_weight = (
        smooth((column - 110) / 7)
        * smooth((142 - column) / 7)
        * smooth((1.05 - abs(h)) / 0.20)
    )
    ear += (inner - ear) * inner_weight[:, None] * 0.24
    result += (ear - result) * (band * (1 - back))[:, None]
    result += (rear - result) * (root * back)[:, None]
    shade = 1 - 0.19 * smooth((y - 288) / 58) * smooth((99 - z) / 60) * smooth(
        (397 - y) / 66
    )
    shade -= 0.10 * smooth((-z - 24) / 86) * smooth((y - 130) / 150)
    shade -= 0.22 * bell(column - 151, h, 8, 0.82)
    shade -= 0.09 * bell(column - 110, h, 5, 0.82)
    shade += 0.05 * bell(y - 60, x, 110, 100)
    jaw = y - 287 - 0.46 * z
    shade -= (
        0.10
        * smooth((z + 57) / 50)
        * smooth((117 - z) / 65)
        * smooth((abs(x) - 16) / 46)
        * bell(jaw - 14, 0, 18, 1)
    )
    return result * shade[:, None]


def sheet(p, f, views, rgb, output, *, colors=None):
    if colors is None:
        colors = paint(p, rgb)
    normals = modeling.calculate_vertex_normals(world(p), f)
    sheets = []
    for i, v in enumerate(views):
        pix = dc.project(world(p), i, v)
        hit, bary = appearance.visible_triangle_samples(pix, f)
        valid = hit >= 0

        def sample(values, hit=hit, valid=valid, bary=bary):
            return (values[f[hit[valid]]] * bary[valid, :, None]).sum(axis=1)

        n = sample(normals)
        axes = dc.project(np.eye(3), i, v) - dc.project(np.zeros((3, 3)), i, v)
        norm = axes / np.linalg.norm(axes, axis=0)
        light = n @ norm @ [-0.32, -0.5, 0.80]
        shade = np.clip(0.89 + 0.15 * light, 0.58, 1.04)
        image = np.full((*valid.shape, 3), 255, np.uint8)
        image[valid] = np.clip(sample(colors) * shade[:, None], 0, 255)
        gray = np.full_like(image, 255)
        gray[valid] = np.clip(128 + 124 * light, 40, 250)[:, None]
        sheets.append(np.hstack([rgb[i], gray[103:517], image[103:517]]))
    if not cv2.imwrite(str(output / COMPARISON), np.vstack(sheets)[:, :, ::-1]):
        raise OSError("비교 이미지 저장에 실패했습니다.")
    if not cv2.imwrite(
        str(output / DETAIL),
        np.vstack([sheets[k][115:360, 35:1207] for k in [0, 1, 2]])[:, :, ::-1],
    ):
        raise OSError("비교 이미지 저장에 실패했습니다.")


def serialize(p, f, rgb):
    model = service.StudioBinaryModel()
    modeling.append_mesh_geometry(model, MESH_NAME, world(p), f, [1, 1, 1, 1])
    colors = (paint(p, rgb).clip(0, 255) / 255) ** 2.2
    model.meshes[0]["primitives"][0]["attributes"][appearance.VERTEX_COLOR_FIELD] = (
        model.append_accessor_values(colors, modeling.GLB_VECTOR_FORMAT)
    )
    return model.serialize_binary_model()


def inputs(base, params, masks, D):
    # 정면·사선·측면·후방 사선·후면별 원화 창. 반대 방향은 좌우 반전한다.
    boxes = [
        [
            (48, 161, 122, 279),
            (292, 161, 366, 279),
            (110, 166, 304, 218),
            (175, 214, 239, 270),
            (162, 270, 252, 306),
            (125, 305, 289, 358),
        ],
        [
            (52, 160, 140, 276),
            None,
            (169, 155, 339, 223),
            (258, 206, 321, 269),
            (224, 269, 320, 305),
            (140, 296, 332, 361),
        ],
        [
            (115, 153, 203, 275),
            None,
            (255, 159, 338, 219),
            (315, 205, 368, 269),
            (302, 268, 351, 308),
            (209, 298, 347, 354),
        ],
        [
            (239, 145, 323, 279),
            (33, 145, 99, 280),
            None,
            None,
            None,
            (245, 285, 346, 357),
        ],
        [(46, 157, 118, 285), (296, 157, 368, 285), None, None, None, None],
    ]
    tree = cKDTree(base)
    y, x = np.indices(dc.FRAME_IMAGE_SHAPE)
    refs = []
    for i, (scale, bias) in enumerate(params):
        regions = {}
        for name, box in zip(
            ["ear", "oppositeEar", "eyes", "nose", "mouth", "jaw"], boxes[min(i, 8 - i)]
        ):
            if not box:
                continue
            l, t, r, b = box
            if i > 4:
                l, r = 414 - r, 414 - l
            regions[name] = (x >= l) & (x < r) & (y >= 103 + t) & (y < 103 + b)
        anchors = {}

        def point(name, px, py, xyz, anchors=anchors):
            anchors[name] = ([px, py + 103], int(tree.query(xyz)[1]))

        if i in [0, 1, 2, 6, 7]:
            point(
                "nose", {0: 208, 1: 298, 2: 359, 6: 49, 7: 100}[i], 244, [0, 244, 158]
            )
            point(
                "chin", {0: 207, 1: 267, 2: 300, 6: 105, 7: 137}[i], 344, [0, 345, 105]
            )
        if i == 0:
            for side in [-1, 1]:
                point(
                    "outerEye" + str(side), 207 + side * 85, 186, [side * 84, 187, 86]
                )
                point(
                    "innerEye" + str(side), 207 + side * 30, 202, [side * 30, 202, 123]
                )
        refs.append(
            {
                "mask": np.pad(masks[i], ((103, 103), (0, 0))),
                "height": 327,
                "regions": regions,
                "anchors": anchors,
                "calibrated": np.pad(D[i] * scale + bias, ((103, 103), (0, 0))),
            }
        )
    return refs


def produce(archive, output):
    """같은 원화로 새 검수 폴더를 만든다. 프로젝트 등록은 검수 후 별도로 처리한다."""
    with np.load(archive) as data:
        if str(data["sha256"]) != REFERENCE_HASH:
            raise ValueError(
                "r27.1 원화의 해시가 다릅니다. 단면과 눈·코·턱 기준점을 재설정하세요."
            )
        rgb, masks, depth = data["rgb"], data["mask"], data["depth"]
    output.mkdir(parents=True, exist_ok=False)
    base, faces, mirror = generate(depth, masks)
    views = [match(base[::2], i, masks) for i in range(8)]
    result, coefficients = fit(base, faces, mirror, views, masks, depth)
    glb = serialize(result, faces, rgb)
    vertices, triangles = surface.read_part(service.parse_binary_model(glb), 0)[2:4]
    symmetry = section_review.symmetry(
        vertices, triangles, surface.REFLECTION, surface.PAIR_TOLERANCE
    )
    if (
        symmetry["unmatchedVertices"]
        or symmetry["missingReflectedFaces"]
        or not np.all(surface.edge_table(triangles)[1] == 2)
    ):
        raise ValueError("대칭과 경계 검사를 통과하지 못했습니다.")
    hits = topology.self_intersections(vertices, triangles)
    if hits["count"]:
        raise ValueError(f"메시 자기 교차 {hits}")
    references = inputs(base, coefficients, masks, depth)
    metrics = hr.review_mesh(glb, 0, views, references)
    metrics.update(
        symmetry=symmetry,
        selfIntersections=hits,
        sha256=hashlib.sha256(glb).hexdigest(),
        vertices=len(vertices),
        triangles=len(triangles),
        reference=REFERENCE_HASH,
    )
    sheet(result, faces, views, rgb, output)
    for name, report in [
        (VIEW_FILE, views),
        (CALIBRATION, coefficients),
        (METRICS, metrics),
    ]:
        (output / name).write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    (output / MODEL_FILE).write_bytes(glb)
    print(metrics["meanIoU"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    produce(args.source / head_sheet.ARCHIVE, args.output)
