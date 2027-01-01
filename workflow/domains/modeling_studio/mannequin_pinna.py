"""r27.1 두상 전용 귓바퀴, 귀 뿌리와 턱 아래의 대칭 편집 요청을 생성한다."""

import hashlib
import itertools

import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator
from scipy.ndimage import (
    binary_erosion,
    gaussian_filter,
    gaussian_filter1d,
    map_coordinates,
)

from . import appearance, head_flow, modeling, service, surface
from .mannequin_head import bell, dc, front_layers, smooth, world

BASE_HASH = "5db76475f81b671b24a36fb8ea664f063630cc5d2a2ca1c22206e2d5a15d8ddd"
RING_SIZE = 480


def fold_ears(base):
    """정면 적층본의 정점 순서를 유지한 채 귓바퀴를 따라 단면을 돌리고 귀 뿌리로 잇는다."""
    v = base[1:-1].reshape(-1, RING_SIZE, 3)

    q = v.copy()
    row, col = np.indices(v.shape[:2])
    u = (col - 131) / 19
    h = (row - 220) / 29
    r = np.hypot(u, h)

    def profile(values):
        return PchipInterpolator([0, 0.5, 0.82, 0.92, 1, 1.12, 1.29, 1.5, 1.7], values)(
            r.clip(0, 1.7)
        )

    radius = profile([0, 0.54, 0.87, 0.97, 1, 0.90, 0.65, 0.52, 0.83])
    dx = u * radius / np.maximum(r, 1e-8)
    dy = h * radius / np.maximum(r, 1e-8)
    # 대이륜이 뒤에서 앞으로 휘어 들어오는 분기와 이주를 따로 만든다.
    relief = profile([-2, -1, 5, 3, 0, -7, -11, -14, -20])
    crescent = np.hypot((dx + 0.06) / 0.5, (dy - 0.04) / 0.58)
    arch = (
        bell(crescent - 1, 0, 0.24, 1)
        * smooth((dx + 0.55) / 0.52)
        * smooth((0.54 - dy) / 0.4)
    )
    branch = bell(dy + 0.13 + 0.47 * dx, dx - 0.05, 0.12, 0.47)
    relief += (1 - smooth((r - 0.62) / 0.18)) * (
        6 * arch
        + 4 * branch
        - 6 * bell(dx + 0.13, dy - 0.18, 0.24, 0.2)
        + 8 * bell(dx + 0.6, dy - 0.19, 0.18, 0.21)
    )
    relief += 3 * bell(dx + 0.05, dy - 0.73, 0.43, 0.22)
    ux = u / np.maximum(r, 1e-8)
    hy = h / np.maximum(r, 1e-8)
    x = (
        profile([124, 124, 124, 124, 124, 120, 115, 107, 102])
        + ux * profile([0, 10, 16, 18, 19, 15, 9, 2, -1])
        - 7 * dy
    )
    z = (
        profile([-34, -34, -34, -34, -34, -35, -31, -23, -20])
        - ux * profile([0, 15, 25, 28, 29, 26, 20, 22, 32])
        + 12 * dy
    )
    face = relief * (1 - smooth((r - 0.92) / 0.16))
    x += 0.77 * face
    z += 0.63 * face
    y = 218 + dy * 49
    x += smooth((-ux - 0.15) / 0.8) * smooth((r - 0.68) / 0.45) * 6
    x += smooth((r - 1.22) / 0.48) * 4
    join = smooth((-ux + 0.25) / 0.92) * smooth((r - 0.49) / 0.85)
    x += join * (107 - 7 * dy - 4 * (r - 1) - x)
    z += join * (-21 - ux * (33 + 24 * (r - 1)) + 11 * dy - z)
    y += join * (218 + hy * r * 31 - y)
    local = np.stack([x, y, z], 2)
    blend = 1 - smooth((r - 1.55) / 0.56)
    q += blend[:, :, None] * (local - v)
    q += (gaussian_filter(q, (2.3, 1.6, 0)) - q) * (
        (1 - smooth((r - 1.55) / 0.58)) * smooth((r - 0.78) / 0.45)
    )[:, :, None]
    for _ in range(3):
        q += (gaussian_filter(q, (5.8, 3.4, 0)) - q) * (
            smooth((r - 1.57) / 0.40) * smooth((2.55 - r) / 0.55)
        )[:, :, None]
    x, y, z = q.transpose(2, 0, 1)
    taper = (
        smooth((x - 108) / 18)
        * smooth((y - 140) / 44)
        * smooth((286 - y) / 44)
        * smooth((25 - z) / 40)
    )
    z += taper * (-3 + 0.14 * (x - 124))
    x += taper * (-1)
    y += taper * 2
    # 턱과 목으로 이어지는 넓은 면만 평활화한다.
    side = smooth((col - 16) / 48) * smooth((178 - col) / 43)
    jaw = (
        smooth((row - 217) / 40)
        * smooth((311 - row) / 27)
        * side
        * smooth((r - 1.52) / 0.53)
    )
    for _ in range(3):
        q += jaw[:, :, None] * (gaussian_filter(q, (5.5, 6, 0)) - q) * 0.77
    xx, yy, zz = q.transpose(2, 0, 1)
    xx += jaw * 3 * bell(yy - 283 - 0.45 * zz, 0, 14, 1)
    # 이륜 상단을 머리 쪽으로 기울여 후면에서 조개처럼 뜨지 않게 한다.
    outer = (
        smooth((xx - 104) / 13)
        * smooth((yy - 141) / 30)
        * smooth((288 - yy) / 30)
        * smooth((23 - zz) / 46)
    )
    xx -= outer * (0.5 - 2 * bell(yy - 258, 0, 22, 1))
    zz += outer * (0.10 * (xx - 119) - 2)
    yy += outer * 2.4 * bell(yy - 253, 0, 21, 1)
    lip = bell(r - 0.87, 0, 0.14, 1) * smooth((ux + 0.1) / 0.82)
    xx += 0.6 * lip
    zz += 5 * lip
    yy -= 1.5 * bell(r - 0.84, dy, 0.16, 1) * dy
    zz += 2.5 * bell(r - 1.03, dx, 0.12, 1.3) * smooth((ux + 0.3) / 0.8)
    # 위쪽과 귓불의 테두리 곡률을 연결하고 관자놀이와의 틈을 정리한다.
    margin = bell(r - 1, 0, 0.29, 1)
    for _ in range(2):
        q += margin[:, :, None] * (gaussian_filter(q, (2.3, 1.8, 0)) - q) * 0.75
    lobes = (
        smooth((xx - 102) / 13)
        * smooth((yy - 144) / 39)
        * smooth((279 - yy) / 28)
        * smooth((15 - zz) / 32)
    )
    xx -= lobes * (1 + 2.8 * bell(yy - 259, 0, 20, 1))
    zz -= lobes * 3
    zz += lobes * 7 * bell(yy - 173, 0, 15, 1)
    yy += lobes * 3 * bell(yy - 257, 0, 20, 1)
    xx += lobes * 2 * bell(yy - 236, 0, 20, 1)
    yy += lobes * 0.75
    xx += smooth((xx - 128) / 12) * 2
    # 정면 외곽에서 측정한 높이별 잔차를 완만하게 보간한다.
    border = (
        smooth((xx - 104) / 24)
        * smooth((yy - 146) / 30)
        * smooth((282 - yy) / 24)
        * smooth((15 - zz) / 36)
    )
    xx += border * PchipInterpolator(
        [155, 177, 195, 211, 222, 238, 251, 265, 276],
        [0, 2.4, 2, 1, 0, -2.7, -3.5, -3, 0],
    )(yy.clip(155, 276))
    zz += border * (4 + 4 * bell(yy - 244, 0, 30, 1))
    # 귀 뒤쪽에 둥근 두께를 남긴다.
    roll = bell(r - 1.19, 0, 0.15, 1) * smooth((ux + 0.1) / 0.65)
    zz -= roll * 5
    xx += roll * 1.6
    yy -= 3 * bell(yy - 268, xx - 117, 10, 17)
    zz += 3 * bell(yy - 256, zz + 24, 13, 14) * smooth((xx - 97) / 18)
    yy += 2.8 * bell(yy - 256, xx - 124, 12, 14)
    yy += 2.5 * bell(yy - 176, xx - 125, 8, 14)
    edge = bell(r - 1, 0, 0.30, 1) * 0.53
    q += edge[:, :, None] * (gaussian_filter(q, (1.8, 1.4, 0)) - q)
    q[:, 241:] = q[:, 239:0:-1] * [-1, 1, 1]
    result = base.copy()
    result[1:-1] = q.reshape(-1, 3)
    return result


def paint_ears(original, q, rgb):
    """귀 안쪽은 측면 원화, 바깥은 피부색을 사용해 뒷면에 귓구멍이 반복되지 않도록 한다."""

    colors = original ** (1 / 2.2) * 255
    chart = colors[1:-1].reshape(-1, RING_SIZE, 3)
    row, col = np.indices(chart.shape[:2])
    u = (col - 131) / 19
    h = (row - 220) / 29
    r = np.hypot(u, h)
    _x, y, z = q[1:-1].reshape(chart.shape).transpose(2, 0, 1)

    def sample(i, cx, cy):
        return np.stack(
            [
                map_coordinates(
                    rgb[i, :, :, ch].astype(float), [cy, cx], order=1, mode="nearest"
                )
                for ch in range(3)
            ],
            axis=2,
        )

    face = sample(2, 162 - 34 * u + 10 * h, 213 + 51 * h)
    skin = np.array([245.0, 178.0, 122.0])
    face = skin + (face - skin) * smooth((1.03 - r) / 0.24)[:, :, None]
    ux = u / np.maximum(r, 1e-8)
    back = (
        skin
        * (1 - 0.28 * bell(r - 1.38, 0, 0.15, 1) * smooth((ux + 0.1) / 0.7))[:, :, None]
    )
    face *= 1 - 0.045 * bell(r - 0.94, 0, 0.12, 1)[:, :, None]
    back *= (1 - 0.14 * bell(r - 1.17, 0, 0.10, 1) * smooth((ux + 0.1) / 0.65))[
        :, :, None
    ]
    paint = face + (back - face) * smooth((r - 0.97) / 0.14)[:, :, None]
    mix = 1 - smooth((r - 1.46) / 0.48)
    chart += mix[:, :, None] * (paint - chart)
    # 정면 투영이 닿지 않는 턱과 목은 측면 원화의 명암으로 연결한다.
    side = sample(2, 201 + z, y - 1)
    safe = (side[:, :, 2] < 190) & (side[:, :, 0] > 100)
    safe = gaussian_filter(safe.astype(float), 2)
    shade = (
        smooth((col - 36) / 36)
        * smooth((191 - col) / 35)
        * smooth((y - 234) / 45)
        * smooth((380 - y) / 32)
        * smooth((r - 1.08) / 0.28)
    )
    side = np.clip(side, [130, 68, 30], [255, 200, 160])
    chart += 0.76 * (safe * shade)[:, :, None] * (side - chart)
    chart[:, 241:] = chart[:, 239:0:-1]
    return colors


FOLDED_HASH = "b32ce685d72a9741f675d9be020e36ed57249d29e1f94e1357c7180e085e217f"


def roll_rim(base):
    """정면 폭을 보존하면서 귀 전체를 높이에 따라 휘고 이륜 가장자리만 둥글게 한다."""
    v = base[1:-1].reshape(-1, RING_SIZE, 3)
    row, col = np.indices(v.shape[:2])
    r = np.hypot((col - 131) / 19, (row - 220) / 29)

    patch = v.copy()
    x, y, z = patch.transpose(2, 0, 1)
    shell = (
        smooth((x - 103) / 25)
        * smooth((y - 147) / 34)
        * smooth((283 - y) / 33)
        * smooth((22 - z) / 66)
    )

    z += shell * (1 + 7 * bell(y - 177, 0, 25, 1) + 6 * bell(y - 255, 0, 21, 1))
    x += shell * (2.5 * bell(y - 203, 0, 20, 1) - 1.4 * bell(y - 241, 0, 22, 1))
    y += shell * (2 * bell(y - 251, 0, 14, 1) - 2 * bell(y - 179, 0, 18, 1))

    patch += (gaussian_filter(patch, (2.4, 1.8, 0)) - patch) * (
        smooth((r - 0.58) / 0.24) * smooth((1.6 - r) / 0.4)
    )[:, :, None]
    patch[:, 241:] = patch[:, 239:0:-1] * [-1, 1, 1]
    result = base.copy()
    result[1:-1] = patch.reshape(-1, 3)
    return result


ROLLED_HASH = "ef65ab61bd991d64465c3e0ba8e67ca2b2a586348b7731fd3777a479064c3618"


def align_front_rim(base, front):
    """r3 귀 뿌리와 두께를 다듬고 r27.1 정면 마스크로 좌우 공통 외곽을 맞춘다."""
    if (
        front is None
        or front.shape != (414, 414)
        or not front[175:266].any(axis=1).all()
    ):
        raise ValueError("정면 귀 구간을 포함한 414px 마스크가 필요합니다.")
    patch = base[1:-1].reshape(-1, RING_SIZE, 3).copy()
    x, y, z = patch.transpose(2, 0, 1)
    zone = (
        smooth((x - 98) / 22)
        * smooth((y - 136) / 32)
        * smooth((292 - y) / 24)
        * smooth((22 - z) / 42)
    )
    cap = bell(y - 174, 0, 19, 1)
    lobe = bell(y - 266, 0, 13, 1)
    y += zone * (-7 * cap + 3 * lobe)
    x += zone * (2.7 * bell(y - 229, 0, 25, 1) - 3 * bell(y - 270, 0, 13, 1) + 2 * cap)
    z += zone * (
        -3 * bell(y - 185, 0, 17, 1)
        - 4 * bell(y - 247, 0, 15, 1)
        + 4 * bell(y - 266, 0, 10, 1)
    )
    inner = (
        smooth((x - 92) / 22)
        * smooth((139 - x) / 18)
        * smooth((y - 143) / 32)
        * smooth((295 - y) / 26)
        * smooth((z + 57) / 31)
        * smooth((37 - z) / 35)
    )
    y += inner * (3 * bell(y - 262, 0, 15, 1) - 4 * bell(y - 183, 0, 17, 1))
    z += inner * (13 * bell(y - 192, 0, 37, 1) + 8 * bell(y - 258, 0, 18, 1))
    x -= inner * (4 * bell(y - 261, 0, 18, 1))
    x += zone * 3 * bell(y - 249, 0, 12, 1)
    z += zone * (5 * bell(y - 173, 0, 14, 1) + 4 * bell(y - 258, 0, 14, 1))
    x -= inner * 4 * bell(y - 234, 0, 29, 1)
    # 고정된 정면 카메라의 한 픽셀 높이마다 가장 바깥 정점을 찾는다.
    rows = np.arange(175, 266)
    target = 207 - (front[rows].argmax(1) + front[rows, ::-1].argmax(1)) / 2
    edge = np.zeros(len(front))
    np.maximum.at(edge, np.rint(y).astype(int), x)
    offset = gaussian_filter(np.clip(target - edge[rows], -5, 5), 6)
    outer = (
        smooth((x - 108) / 21)
        * smooth((y - 166) / 10)
        * smooth((271 - y) / 7)
        * smooth((18 - z) / 30)
    )
    x += outer * np.interp(y, rows, offset)
    patch += (gaussian_filter(patch, (1.6, 1.2, 0)) - patch) * zone[:, :, None]
    patch[:, 241:] = patch[:, 239:0:-1] * [-1, 1, 1]
    result = base.copy()
    result[1:-1] = patch.reshape(-1, 3)
    return result


ALIGNED_HASH = "a6848c4c8d3907e6ac311b0d8955f5cf5a02c9d60b773884b6c749d722b1db3f"


def round_lobes(base, colors):
    """r4의 정면 폭을 기준으로 이륜 앞뒤를 벌리고 귓불이 볼에 닿도록 둥글게 잇는다."""
    patch = base[1:-1].reshape(-1, RING_SIZE, 3).copy()
    x, y, z = patch.transpose(2, 0, 1)
    zone = (
        smooth((x - 92) / 26)
        * smooth((y - 138) / 37)
        * smooth((299 - y) / 30)
        * smooth((28 - z) / 39)
    )
    lower = bell(y - 253, 0, 21, 1)
    z -= zone * (3 + 4 * bell(y - 218, 0, 35, 1) + 5 * lower) * smooth((12 - z) / 55)
    z -= zone * bell(y - 263, 0, 13, 1)
    inner = (
        smooth((x - 89) / 15)
        * smooth((124 - x) / 18)
        * smooth((z + 47) / 31)
        * smooth((21 - z) / 22)
    )
    x -= inner * 6 * bell(y - 258, 0, 22, 1)
    y -= zone * bell(y - 271, 0, 9, 1)
    row, c = np.indices(x.shape)
    u = (c - 131) / 19
    h = (row - 220) / 29
    r = np.hypot(u, h)
    rim = bell(r - 0.81, 0, 0.23, 1) * smooth((u + 0.55) / 0.63)
    z += rim * (6 - 2 * lower)
    x += rim * 0.6
    z += zone * bell(y - 248, 0, 15, 1)
    y -= zone * 4 * bell(z + 3, y - 263, 10, 16)
    z += zone * 3 * bell(y - 242, 0, 18, 1)
    z += zone * 2 * bell(y - 181, 0, 18, 1)

    # 정면 높이별 외곽에서 2px 안쪽부터 측면 돌출량을 줄인다.
    outer = np.interp(
        y,
        [170, 180, 197, 213, 230, 246, 256, 268],
        [114, 141, 146, 146, 141, 133, 125, 114],
    )
    inset = (
        zone
        * smooth((outer - x - 2) / 15)
        * smooth((y - 161) / 26)
        * smooth((269 - y) / 17)
    )
    x -= inset * 4
    z += zone * 4 * smooth((275 - y) / 22)
    y += zone * 1.7 * bell(y - 268, 0, 10, 1)
    x += 3 * bell(r - 0.47, 0, 0.13, 1) * smooth((u + 0.24) / 0.48) - 3 * bell(
        u + 0.1, h - 0.18, 0.24, 0.23
    )
    patch += (
        (gaussian_filter(patch, (2, 1.5, 0)) - patch)
        * smooth((r - 0.67) / 0.22)[:, :, None]
        * zone[:, :, None]
    )
    colors = colors.copy()
    # 평활화로 낮아진 이륜 상단을 정면 원화의 첫 노출 행에 맞춘다.
    y -= 1.3 * zone * bell(y - 171, 0, 11, 1)
    chart = colors[1:-1].reshape(patch.shape)
    tint = (
        smooth((u + 0.9) / 0.64) * smooth((1.33 - r) / 0.26) * smooth((r - 0.61) / 0.12)
    )
    light = bell(r - 0.84, 0, 0.13, 1) * 16 - 32 * bell(r - 1.14, 0, 0.11, 1)
    chart += (
        (np.array([239, 169, 113]) + light[:, :, None] - chart)
        * tint[:, :, None]
        * 0.55
    )
    chart[:, 241:] = chart[:, 239:0:-1]
    patch[:, 241:] = patch[:, 239:0:-1] * [-1, 1, 1]
    result = base.copy()
    result[1:-1] = patch.reshape(-1, 3)
    return result, colors


LOBE_HASH = "3db8e6e53bc836497f3cc3c28dc366313b16c156c13dec8100f778b3f9491af2"


def define_helix(base, colors):
    """r5에서 이륜 앞쪽 융기와 뒤쪽 접합 홈을 분리하고 양 끝의 깊이를 둥글게 연결한다."""
    patch = base[1:-1].reshape(-1, RING_SIZE, 3).copy()
    x, y, z = patch.transpose(2, 0, 1)
    row, c = np.indices(x.shape)
    u = (c - 131) / 19
    h = (row - 220) / 29
    r = np.hypot(u, h)
    edge = bell(r - 0.84, 0, 0.15, 1) * smooth((u + 0.65) / 0.6)
    root = bell(r - 1.58, 0, 0.16, 1) * smooth((u - 0.3) / 0.74)
    z += root * 6 + edge * 1.8
    z += (
        smooth((x - 100) / 25)
        * smooth((12 - z) / 35)
        * (4 * bell(y - 198, 0, 28, 1) + 3 * bell(y - 246, 0, 26, 1))
    )
    lip = bell(r - 0.81, 0, 0.12, 1) * smooth((u + 0.82) / 0.6)
    x += 1.2 * lip * smooth((143 - x) / 14) - 1 * bell(r - 0.64, 0, 0.09, 1) * smooth(
        (u + 0.64) / 0.5
    )
    z += 1.2 * lip - 0.7 * bell(r - 0.64, 0, 0.1, 1) * smooth((u + 0.6) / 0.6)
    z -= 3 * bell(y - 249, 0, 19, 1) * smooth((x - 98) / 14) * smooth((7 - z) / 38)
    x -= (
        2
        * bell(y - 245, 0, 25, 1)
        * smooth((x - 87) / 13)
        * smooth((120 - x) / 11)
        * smooth((z + 35) / 20)
        * smooth((24 - z) / 20)
    )
    z -= (
        smooth((x - 98) / 26)
        * smooth((10 - z) / 34)
        * (6 * bell(y - 175, 0, 10, 1) + 6 * bell(y - 266, 0, 9, 1))
    )

    patch += (gaussian_filter(patch, (3.4, 2.2, 0)) - patch) * (
        smooth((r - 0.73) / 0.24)
        * smooth((1.55 - r) / 0.27)
        * smooth((abs(h) - 0.51) / 0.35)
    )[:, :, None]
    original = base[1:-1].reshape(patch.shape)
    patch[:, :, :2] += (original[:, :, :2] - patch[:, :, :2]) * (
        smooth((abs(h) - 0.64) / 0.2)
    )[:, :, None]
    colors = colors.copy()
    chart = colors[1:-1].reshape(patch.shape)
    # 뒷면으로 돌아가는 이륜 가장자리의 명암을 분리한다.
    ridge = bell(r - 0.96, 0, 0.13, 1)
    groove = bell(r - 0.655, 0, 0.07, 1)
    shade = (
        21 * ridge
        - 34 * groove * smooth((0.83 - h) / 0.5)
        - 41 * bell(r - 1.08, 0, 0.07, 1)
        - 28 * root
    )
    chart += shade[:, :, None] * smooth((u + 0.78) / 0.42)[:, :, None] * [0.68, 1, 0.98]
    chart[:, 241:] = chart[:, 239:0:-1]
    patch[:, 241:] = patch[:, 239:0:-1] * [-1, 1, 1]
    result = base.copy()
    result[1:-1] = patch.reshape(-1, 3)
    return result, colors


INITIAL_HELIX_HASH = "4ae5d820b3f99b678d996d6614af24b979c2c40522c0f7387fd00f6340752078"


def define_antihelix(base, colors):
    """r6 양쪽 귀의 대이륜과 이주를 올리고 귓바퀴의 깊이만 평활화한다."""
    patch = base[1:-1].reshape(-1, RING_SIZE, 3).copy()
    x, y, z = patch.transpose(2, 0, 1)
    row, c = np.indices(x.shape)
    u = (c - 131) / 19
    h = (row - 220) / 29
    r = np.hypot(u, h)

    def track(points, width):
        """정규화한 귀 단면에서 가장 가까운 능선까지의 거리로 조형 강도를 정한다."""
        d = np.full_like(u, 10)
        for (a, b), (m, n) in itertools.pairwise(points):
            t = np.clip(
                ((u - a) * (m - a) + (h - b) * (n - b)) / ((m - a) ** 2 + (n - b) ** 2),
                0,
                1,
            )
            d = np.minimum(d, np.hypot(u - a - t * (m - a), h - b - t * (n - b)))
        return bell(d, 0, width, 1)

    arc = track(
        [
            (-0.24, 0.48),
            (0.14, 0.45),
            (0.33, 0.23),
            (0.39, -0.05),
            (0.27, -0.25),
            (-0.02, -0.37),
            (-0.39, -0.35),
        ],
        0.112,
    )
    fork = track([(0.34, -0.07), (0.11, -0.13), (-0.13, -0.14), (-0.31, -0.05)], 0.085)
    tragus = bell(u + 0.48, h - 0.14, 0.15, 0.18)
    bowl = bell(u + 0.12, h - 0.17, 0.25, 0.18)
    relief = 5 * arc + 4 * fork + 6 * tragus - 0.4 * bowl
    x += relief * 0.72
    z += relief * 0.68 - 3 * smooth((x - 85) / 26) * smooth((y - 158) / 31) * smooth(
        (278 - y) / 30
    ) * smooth((19 - z) / 31)
    zone = (
        smooth((x - 98) / 25)
        * smooth((y - 150) / 26)
        * smooth((290 - y) / 29)
        * smooth((16 - z) / 44)
    )
    z += zone * (
        5 * bell(y - 175, 0, 15, 1)
        + 4 * bell(y - 257, 0, 17, 1)
        - 2 * bell(y - 195, 0, 21, 1)
    )
    z -= zone * 1.5 * bell(y - 238, 0, 14, 1)
    z += 0.6 * bell(r - 0.92, 0, 0.12, 1) * smooth((u - 0.24) / 0.4)

    z += (
        (gaussian_filter(z, (4, 3)) - z)
        * smooth((r - 0.7) / 0.28)
        * smooth((1.51 - r) / 0.37)
        * 0.85
    )
    colors = colors.copy()
    chart = colors[1:-1].reshape(patch.shape)
    tone = (
        18 * arc
        + 9 * fork
        + 18 * tragus
        - 18 * bowl
        - 26
        * bell(r - 0.685, 0, 0.09, 1)
        * smooth((u + 0.66) / 0.4)
        * smooth((0.79 - h) / 0.34)
    )
    chart += tone[:, :, None] * [0.88, 1, 0.82]
    chart[:, 241:] = chart[:, 239:0:-1]
    patch[:, 241:] = patch[:, 239:0:-1] * [-1, 1, 1]
    result = base.copy()
    result[1:-1] = patch.reshape(-1, 3)
    return result, colors


ANTIHELIX_HASH = "bc278edcce2158070996a107b47bc401986e07d9da96bbc0f372dbc1b11e109f"


def rebuild_shell(base, colors, rgb):
    """r7의 귀 뿌리를 유지하며 동심 단면의 두께와 이갑개 폭을 다시 정하고 측면색을 투영한다."""

    patch = base[1:-1].reshape(-1, RING_SIZE, 3).copy()
    row, c = np.indices(patch.shape[:2])
    u = (c - 131) / 19
    h = (row - 220) / 29
    r = np.hypot(u, h)

    # 단면 중심에서 이륜을 넘어 뒷면으로 진행하는 공통 반경 좌표다.
    def profile(values):
        return PchipInterpolator([0, 0.45, 0.64, 0.8, 0.9, 1, 1.12, 1.3, 1.5], values)(
            np.minimum(r, 1.5)
        )

    radius = profile([0, 0.43, 0.65, 0.83, 0.96, 1, 0.93, 0.74, 0.58])
    a = u * radius / np.maximum(r, 0.001)
    b = h * radius / np.maximum(r, 0.001)
    bulge = profile([-3, 0, -1, 5, 6, 1, -7, -13, -15])
    arc = bell(np.hypot((a + 0.09) / 0.48, (b - 0.06) / 0.5) - 1, 0, 0.31, 1) * smooth(
        (a + 0.55) / 0.47
    )
    fork = bell(b + 0.14 + 0.39 * a, a - 0.02, 0.095, 0.39)
    bowl = bell(a + 0.12, b - 0.17, 0.21, 0.17)
    tragus = bell(a + 0.51, b - 0.19, 0.21, 0.22)
    lobe = bell(a + 0.05, b - 0.75, 0.53, 0.25)
    bulge += (5 * arc + 4 * fork - 2 * bowl + 8 * tragus) * smooth(
        (0.72 - r) / 0.17
    ) + 5 * lobe
    x = 119 + 23 * a - 8 * b + 0.78 * bulge
    y = 219 + 49 * b
    z = (
        -33
        - 29 * a
        + 11 * b
        + 6 * bell(r - 0.89, 0, 0.24, 1) * smooth((a + 0.1) / 0.75)
        + 0.7 * bulge
    )
    join = smooth((u + 0.66) / 0.45) * smooth((1.34 - r) / 0.34)
    local = np.stack([x, y, z], 2)
    patch += (local - patch) * join[:, :, None]
    patch += (gaussian_filter(patch, (3.8, 2.7, 0)) - patch) * (
        smooth((r - 0.86) / 0.23) * smooth((1.8 - r) / 0.28)
    )[:, :, None]
    xx, yy, zz = patch.transpose(2, 0, 1)
    shell = (
        smooth((xx - 100) / 25)
        * smooth((yy - 147) / 25)
        * smooth((285 - yy) / 22)
        * smooth((10 - zz) / 33)
    )
    zz += shell * (bell(yy - 191, 0, 21, 1) - bell(yy - 246, 0, 20, 1))
    yy += shell * 2 * bell(yy - 263, 0, 11, 1)
    xx -= shell * bell(yy - 256, 0, 16, 1)
    zz += shell * (3 * bell(yy - 180, 0, 14, 1) + 2 * bell(yy - 257, 0, 13, 1))
    yy -= shell * 1.5 * bell(yy - 171, 0, 12, 1)
    xx -= shell * bell(yy - 266, 0, 13, 1)
    xx -= shell * (
        1.5 * bell(yy - 180, 0, 13, 1)
        + 2 * bell(yy - 239, 0, 28, 1)
        + 4 * bell(yy - 263, 0, 16, 1)
    )
    yy += shell * (bell(yy - 172, 0, 9, 1) + 2 * bell(yy - 267, 0, 9, 1))
    yy += (
        smooth((xx - 86) / 17)
        * smooth((122 - xx) / 15)
        * smooth((14 - zz) / 22)
        * smooth((zz + 54) / 24)
        * 7
        * bell(yy - 261, 0, 16, 1)
    )
    patch += (gaussian_filter(patch, (3.3, 2.7, 0)) - patch) * (
        smooth((h - 0.38) / 0.41) * smooth((1.52 - r) / 0.24)
    )[:, :, None]
    xx += shell * 4.6 * bell(yy - 254, 0, 13, 1)
    yy -= shell * 0.94 * bell(yy - 172, 0, 11, 1)
    zz += (
        4.5
        * smooth((xx - 92) / 22)
        * smooth((yy - 143) / 35)
        * smooth((289 - yy) / 29)
        * smooth((26 - zz) / 33)
    )
    zz += (
        (gaussian_filter(zz, (3, 2.5)) - zz)
        * smooth((r - 0.71) / 0.24)
        * smooth((1.6 - r) / 0.3)
    )
    back = bell(r - 1.09, 0, 0.15, 1) * smooth((u + 0.1) / 0.66)
    zz -= back * 4
    zz += 3.5 * bell(r - 0.94, 0, 0.16, 1) * smooth((u - 0.11) / 0.63)
    zz += shell * (bell(yy - 190, 0, 20, 1))
    xx -= 2.3 * bell(r - 0.45, 0, 0.34, 1)
    zz += 2 * bell(r - 0.44, 0, 0.29, 1)
    colors = colors.copy()
    chart = colors[1:-1].reshape(patch.shape)
    tint = smooth((1.07 - r) / 0.31) * smooth((u + 0.76) / 0.44)

    coords = [212 + 50 * b, 165 - 38 * a + 13 * b]
    skin = np.stack(
        [
            map_coordinates(ch, coords, order=1)
            for ch in rgb[2].astype(float).transpose(2, 0, 1)
        ],
        2,
    )
    chart += (skin - chart) * tint[:, :, None] * 0.91
    chart[:, 241:] = chart[:, 239:0:-1]
    patch[:, 241:] = patch[:, 239:0:-1] * [-1, 1, 1]
    result = base.copy()
    result[1:-1] = patch.reshape(-1, 3)
    return result, colors


SHELL_HASH = "f733c760e56976728eb881a832992f16b404865711d03ee58eed8b1aa1de1bfc"


def refine_neck(base, colors):
    """r8의 목 끝을 일정한 폭으로 연장하고 턱 아래 경사와 정점색을 보정한다."""
    result = base.copy()
    patch = result[1:-1].reshape(-1, RING_SIZE, 3)
    row, c = np.indices(patch.shape[:2])
    theta = c * (np.pi / 240)
    x, y, z = patch.transpose(2, 0, 1)
    ring = np.clip(row - 318, 0, 9)
    rad = np.array([64, 64, 64, 64, 64, 64, 64, 60, 51, 31])[ring]
    level = np.array([350, 355, 359, 363, 367, 370, 373, 376, 380, 384])[ring]
    profile = np.stack(
        [rad * np.sin(theta), level, -21 + (rad - 1) * np.cos(theta)], axis=2
    )
    patch += (profile - patch) * smooth((row - 316) / 7)[:, :, None]
    result[-1] = [0, 387, -21]

    area = (
        smooth((row - 275) / 20)
        * smooth((320 - row) / 8)
        * smooth((c - 38) / 28)
        * smooth((148 - c) / 35)
    )
    patch += (gaussian_filter(patch, (2, 4, 0)) - patch) * area[:, :, None] * 0.82
    y += 1.8 * bell(y - 340, z - 105, 19, 24) - 4.7 * bell(y - 341, z - 51, 24, 34)
    x += smooth((x - 30) / 24) * bell(y - 307, z - 43, 27, 49) * 1.5
    y += smooth((x - 33) / 20) * bell(y - 311, z - 40, 26, 51) * 2
    band = (
        smooth((row - 282) / 16)
        * smooth((324 - row) / 7)
        * smooth((c - 20) / 25)
        * smooth((146 - c) / 42)
    )
    patch += (gaussian_filter(patch, (2.3, 6, 0)) - patch) * band[:, :, None] * 0.72
    z -= 0.5 * smooth((row - 311) / 10) * smooth((z + 22) / 48)
    restore = base[1:-1].reshape(patch.shape)
    patch[:] = restore + (patch - restore) * smooth((row - 271) / 13)[:, :, None]
    patch[:, 241:] = patch[:, 239:0:-1] * [-1, 1, 1]
    colors = colors.copy()
    x, y, z = result.T
    light = bell(x, y - 79, 75, 69) * smooth((z + 30) / 80) * smooth((154 - y) / 50)
    colors += light[:, None] * [0, 20, 27]
    neck = smooth((y - 293) / 39) * smooth((84 - z) / 37)
    shadow = bell(y - 329, z - 43, 37, 62) * neck
    colors -= shadow[:, None] * [30, 40, 38]
    colors += neck[:, None] * [14, 14, 9]
    colors += smooth((y - 353) / 30)[:, None] * [5, 9, 10]
    return result, colors


NECK_HASH = "92623bd37ea925185e23b5acb0fe6aa1bc0bde99c9418bbaed08f7db568da681"


def shape_orbit(base):
    """r9에서 정면 좌표와 홍채색을 고정한 채 안와를 후퇴시키고 눈썹뼈와 광대를 보강한다."""
    q = base.copy()
    x, y, z = q.T
    d = abs(x) - 55
    h = y - 193 + 4 * d / 30
    r = np.hypot(d / 30, h / (14 - 3 * np.minimum(1, abs(d) / 30)))
    # 사선에서 안쪽 끝이 가려지지 않도록 곡면 정점을 홍채보다 코 쪽에 둔다.
    sphere = 109 - 0.008 * (d + 23) ** 2 - 0.004 * h * h
    fold = bell(r - 1, 0, 0.20, 1)
    target = sphere + fold * (2.2 + 4.7 * smooth(-h / 8))
    weight = (
        smooth((102 - abs(x)) / 29)
        * smooth((abs(x) - 14) / 24)
        * smooth((2.47 - np.hypot(d / 31, h / 15)) / 1.67)
        * smooth((z - 48) / 36)
    )
    z += weight * (target - z - np.hypot(target - z, 4)) * 0.5
    z += (
        smooth((abs(x) - 17) / 23)
        * smooth((z - 32) / 46)
        * smooth((r - 1.07) / 0.71)
        * (6 * bell(d - 12, y - 154, 30, 24) + 6 * bell(d - 14, y - 240, 34, 34))
    )
    return q


ORBIT_HASH = "7e4a871f4d7098728a73654f65c670235e172c304e98cb75f340adaddf2ceef6"


def deepen_attachment(base, colors):
    """r10 귓바퀴의 뒷면과 뿌리를 반대 방향으로 이동하고 끝부분만 둥글게 마무리한다."""
    patch = base[1:-1].reshape(-1, RING_SIZE, 3).copy()
    x, y, z = patch.transpose(2, 0, 1)
    row, c = np.indices(x.shape)
    u = (c - 131) / 19
    h = (row - 220) / 29
    r = np.hypot(u, h)
    rear = bell(r - 1.22, 0, 0.146, 1) * smooth((u + 0.06) / 0.88)
    root = bell(r - 1.59, 0, 0.16, 1) * smooth((u - 0.24) / 0.77)
    rim = bell(r - 0.9, 0, 0.18, 1) * smooth((u + 0.32) / 0.53)
    z += rim * (2 + 6 * h * h) - rear * 6 + root * 6

    z += (
        (gaussian_filter(z, (3.6, 2.4)) - z)
        * smooth((r - 0.75) / 0.25)
        * smooth((1.5 - r) / 0.26)
    )
    y += (
        smooth((x - 88) / 12)
        * smooth((120 - x) / 14)
        * smooth((z + 43) / 22)
        * smooth((15 - z) / 17)
        * bell(y - 259, 0, 16, 1)
        * 4
    )
    y -= 3 * bell(y - 267, z + 12, 9, 10) * smooth((x - 96) / 13)
    z -= (
        smooth((x - 96) / 29)
        * smooth((14 - z) / 39)
        * (3 * bell(y - 193, 0, 21, 1) + bell(y - 239, 0, 17, 1))
    )
    y += 0.3 * bell(h + 0.92, u + 0.04, 0.18, 0.32)
    y -= 0.7 * bell(h + 0.81, u - 0.42, 0.15, 0.29)
    y -= 2 * bell(h - 0.83, u + 0.22, 0.16, 0.26)
    z -= 2 * bell(h + 0.73, u - 0.16, 0.26, 0.53)
    z += 4 * bell(h - 0.08, u + 0.41, 0.46, 0.33)
    x -= 2 * bell(r - 1.09, 0, 0.11, 1) * smooth((u + 0.1) / 0.45)
    x -= 2 * bell(r - 0.22, 0, 0.22, 1)
    z += (
        smooth((x - 97) / 23)
        * smooth((19 - z) / 42)
        * (2 * bell(y - 183, 0, 22, 1) + bell(y - 252, 0, 23, 1))
    )
    z += 3 * bell(h + 0.86, u - 0.13, 0.35, 0.58) + 2 * bell(
        h - 0.83, u - 0.34, 0.19, 0.42
    )
    y += 1.5 * bell(h + 0.79, u - 0.04, 0.19, 0.31)
    y -= 0.7 * bell(h + 0.94, u - 0.51, 0.16, 0.27)
    x -= bell(h + 0.9, u - 0.44, 0.21, 0.3)
    patch += (gaussian_filter(patch, (2.4, 1.7, 0)) - patch) * (
        smooth((r - 0.74) / 0.23)
        * smooth((1.46 - r) / 0.2)
        * smooth((abs(h) - 0.42) / 0.34)
    )[:, :, None]
    y -= 1.2 * bell(h + 0.88, u - 0.22, 0.29, 0.47)
    original = base[1:-1].reshape(patch.shape)
    protect = (
        smooth((r - 0.64) / 0.18)
        * smooth((1.48 - r) / 0.26)
        * smooth((u + 0.12) / 0.57)
    )
    patch[:, :, :2] += (original[:, :, :2] - patch[:, :, :2]) * protect[:, :, None]
    y += (original[:, :, 1] - y) * smooth((-h - 0.51) / 0.23)
    colors = colors.copy()
    chart = colors[1:-1].reshape(patch.shape)
    tone = (
        15 * rim
        - 28 * root
        + 14 * rear
        - 45 * bell(r - 1.08, 0, 0.085, 1) * smooth((u + 0.25) / 0.72)
    )
    chart += tone[:, :, None] * [0.83, 1, 0.92]
    backlight = bell(r - 1.2, 0, 0.11, 1) * smooth((u + 0.39) / 0.86)
    chart += backlight[:, :, None] * [13, 16, 12]
    chart -= (
        bell(r - 1.045, 0, 0.065, 1)[:, :, None]
        * smooth((u + 0.22) / 0.62)[:, :, None]
        * [9, 14, 11]
    )
    chart[:, 241:] = chart[:, 239:0:-1]
    patch[:, 241:] = patch[:, 239:0:-1] * [-1, 1, 1]
    result = base.copy()
    result[1:-1] = patch.reshape(-1, 3)
    return result, colors


ATTACHMENT_HASH = "22b46bc8d0af3014d2f861bb0c3ccf52f38d54a79c866102b80ceb4de672af9f"


def round_projected_rim(base, colors):
    """r11 귓바퀴의 위쪽부터 아래까지 15도 간격의 13개 보정값을 곡선으로 잇는다."""

    patch = base[1:-1].reshape(-1, RING_SIZE, 3).copy()
    x, y, z = patch.transpose(2, 0, 1)
    row, c = np.indices(x.shape)
    u = (c - 131) / 19
    h = (row - 220) / 29
    r = np.hypot(u, h)
    theta = np.arctan2(u, -h)

    def along(values):
        return CubicSpline(np.linspace(0, np.pi, 13), values, bc_type="clamped")(
            theta.clip(0, np.pi)
        )

    sector = (
        smooth((0.98 - h) / 0.3)
        * smooth((u + 0.47) / 0.48)
        * smooth((1.64 - r) / 0.41)
        * smooth((r - 0.43) / 0.41)
    )
    shift = along([-11, -11, -11, -11, -10, -9, -8, -7, -6, -4, -2, -1, 0])
    z += sector * 0.55 * shift * smooth((r - 0.49) / 0.65)
    x += (
        sector
        * 0.1
        * along([1, 1, 2, 4, 5, 5, 5, 4, 3, 2, 1, 0, 0])
        * smooth((r - 0.97) / 0.22)
    )
    z += (
        sector
        * 0.7
        * bell(r - 0.85, 0, 0.17, 1)
        * along([5, 7, 6, 5, 4, 3, 3, 3, 3, 2, 1, 0, 0])
    )

    z += (gaussian_filter(z, (3, 2)) - z) * sector * 0.75
    lobe = bell(h - 0.81, u - 0.24, 0.21, 0.52)
    y += lobe * 1.6
    z -= lobe * 3.5
    cap = bell(h + 0.75, u + 0.19, 0.33, 0.48)
    z += cap * 6
    x -= cap * 3
    x -= (
        smooth((106 - x) / 8) * smooth((x - 86) / 10) * bell(y - 253, z + 4, 21, 19) * 3
    )
    z += 3 * bell(h - 0.36, u - 0.88, 0.31, 0.18)
    z -= 3 * bell(y - 248, 0, 13, 1) * smooth((x - 97) / 17) * smooth((14 - z) / 39)
    z += bell(y - 220, 0, 17, 1) * smooth((x - 109) / 20) * smooth((8 - z) / 39)
    patch += (
        (gaussian_filter(patch, (2.5, 1.7, 0)) - patch)
        * (smooth((r - 0.83) / 0.23) * smooth((1.52 - r) / 0.24))[:, :, None]
        * 0.4
    )
    # 정면의 위쪽과 귓불을 보존하고 뒷면 깊이는 접합부를 향해 줄인다.
    original = base[1:-1].reshape(patch.shape)
    patch[:, :, :2] += (original[:, :, :2] - patch[:, :, :2]) * smooth(
        (r - 0.67) / 0.21
    )[:, :, None]
    z += 5 * bell(r - 1.41, 0, 0.17, 1) * smooth((u - 0.1) / 0.68)
    colors = colors.copy()
    chart = colors[1:-1].reshape(patch.shape)
    shade = sector * (
        8 * bell(r - 0.87, 0, 0.1, 1)
        - 18 * bell(r - 0.72, 0, 0.08, 1)
        - 12 * bell(r - 1.26, 0, 0.1, 1)
    )
    chart += shade[:, :, None] * [0.76, 1, 0.85]
    # 이륜 뒤쪽의 누적된 그림자를 걷어내고 귓바퀴와 귀 뿌리 사이에 좁은 홈을 남긴다.
    back = (
        smooth((r - 0.92) / 0.13)
        * smooth((1.61 - r) / 0.25)
        * smooth((u + 0.44) / 0.69)
    )
    tone = (
        16 * bell(r - 1.2, 0, 0.11, 1)
        - 44 * bell(r - 1.055, 0, 0.061, 1)
        - 38 * bell(r - 1.42, 0, 0.115, 1)
    )
    skin = np.array([245, 172, 116]) + tone[:, :, None] * [0.8, 1, 0.9]
    chart += (skin - chart) * back[:, :, None] * 0.65
    chart[:, 241:] = chart[:, 239:0:-1]
    patch[:, 241:] = patch[:, 239:0:-1] * [-1, 1, 1]
    result = base.copy()
    result[1:-1] = patch.reshape(-1, 3)
    return result, colors


RIM_HASH = "b60d2daaab60cd3c6a4bb30d013e03d2877c75be8606b6a6f114938bdf772c5c"
RIM_DEPTH_WEIGHTS = np.array(
    [
        -1.125,
        2.416577,
        3.285,
        3.285,
        -1.277285,
        3.285,
        3.285,
        -3.285,
        2.745,
        3.285,
        0.225,
        -0.315,
        3.285,
        1.138019,
        -1.935,
        3.285,
        -1.125,
        -2.475,
        3.285,
        -1.125,
        -2.475,
        3.285,
        2.040041,
        1.305,
    ]
)


def ear_depth_basis(base):
    """정면 이륜 외곽은 고정하고, 양쪽 귀의 내부 폭과 깊이를 같은 24개 가중치로 조절한다."""
    x, y, z = base.T
    ax = abs(x)
    zone = (
        smooth((ax - 85) / 21)
        * smooth((y - 147) / 32)
        * smooth((290 - y) / 32)
        * smooth((31 - z) / 40)
        * smooth((z + 89) / 33)
    )
    rim = np.interp(
        y,
        [170, 180, 197, 213, 230, 246, 256, 268],
        [114, 141, 146, 146, 141, 133, 125, 114],
    )
    inner = zone * smooth((rim - ax - 3) / 20)

    def modes():
        for i, mask in [(0, inner * np.sign(x)), (2, zone)]:
            for y0 in [176, 202, 229, 255]:
                for z0 in [-62, -36, -8]:
                    yield (mask * bell(y - y0, z - z0, 24, 22))[:, None] * np.eye(3)[i]

    return np.stack(list(modes()), axis=-1)


DEPTH_HASH = "909cea2bcd599914c58c72f58d86c9d9daa5d439617531f745cf6acbcdb2fd94"


def fit_visible_rim(base, colors):
    """r13의 후방 사선에서 보이는 이륜 안쪽 경계를 따라 앞쪽으로 휘고 뒤쪽 두께를 남긴다."""
    patch = base[1:-1].reshape(-1, RING_SIZE, 3).copy()
    x, y, z = patch.transpose(2, 0, 1)
    row, c = np.indices(x.shape)
    u = (c - 131) / 19
    h = (row - 220) / 29
    r = np.hypot(u, h)

    change = PchipInterpolator(
        [165, 175, 185, 195, 210, 225, 240, 255, 266, 275],
        [6, 12, 15, 13, 10, 10, 12, 13, 10, 3],
    )
    outer = bell(r - 0.88, 0, 0.17, 1) * smooth((u + 0.33) / 0.62)
    z += change(y.clip(165, 275)) * outer
    z += 8 * bell(u + 0.25, h + 0.8, 0.35, 0.26)
    rear = bell(r - 1.22, 0, 0.125, 1) * smooth((u + 0.12) / 0.7)
    z -= rear * (4 + 3 * bell(y - 196, 0, 25, 1))
    x += 0.9 * rear

    z += (
        (gaussian_filter(z, (3, 2)) - z)
        * smooth((r - 0.63) / 0.24)
        * smooth((1.46 - r) / 0.23)
        * 0.7
    )
    y += 2.5 * bell(h + 0.82, u + 0.22, 0.21, 0.32)
    y -= 0.16 * bell(h + 0.88, u - 0.25, 0.17, 0.31)
    z -= 3 * bell(h + 0.65, u - 0.53, 0.29, 0.4)
    z -= 2 * bell(h - 0.46, u - 0.66, 0.29, 0.38)
    z += bell(h + 0.35, u - 0.76, 0.33, 0.22)
    y -= bell(h + 0.69, u - 0.37, 0.17, 0.3)
    y += 2 * bell(h - 0.75, u + 0.18, 0.16, 0.29)
    y += 2 * bell(h - 0.65, u + 0.29, 0.21, 0.25)
    x -= 3 * bell(u + 0.35, h - 0.58, 0.21, 0.23)
    z += 3 * bell(u + 0.4, h - 0.32, 0.21, 0.37)
    y += 1.9 * bell(h + 0.82, u + 0.03, 0.15, 0.28)
    y -= 0.7 * bell(h + 0.91, u - 0.49, 0.17, 0.26)
    z += (
        (gaussian_filter(z, (2.6, 1.6)) - z)
        * smooth((r - 0.76) / 0.22)
        * smooth((1.49 - r) / 0.18)
        * 0.6
    )
    original = base[1:-1].reshape(patch.shape)
    y += (original[:, :, 1] - y) * smooth((-h - 0.5) / 0.29)
    # 양쪽 뒤 사선의 외곽을 결정하는 후두부를 보완한다.
    occipital = (
        bell(x - 64, y - 208, 33, 77)
        * smooth((-z - 53) / 37)
        * smooth((c - 155) / 25)
        * smooth((237 - c) / 22)
    )
    x += 6 * occipital
    z -= 3 * occipital
    colors = colors.copy()
    chart = colors[1:-1].reshape(patch.shape)
    crease = bell(r - 1.06, 0, 0.051, 1) * smooth((u + 0.02) / 0.58)
    chart += (-42 * crease + 9 * rear + 7 * outer)[:, :, None] * [0.82, 1, 0.89]
    chart += bell(u + 0.3, h - 0.2, 0.21, 0.28)[:, :, None] * [15, 21, 14]
    chart += bell(u - 0.12, h - 0.71, 0.41, 0.23)[:, :, None] * [12, 14, 12]
    chart += (
        bell(r - 0.81, 0, 0.065, 1)[:, :, None]
        * smooth((u + 0.21) / 0.49)[:, :, None]
        * [4, 9, 7]
    )
    chart[:, 241:] = chart[:, 239:0:-1]
    patch[:, 241:] = patch[:, 239:0:-1] * [-1, 1, 1]
    result = base.copy()
    result[1:-1] = patch.reshape(-1, 3)
    return result, colors


PRESERVED_ENDS_HASH = "1667fa81d76f96b3d5e9dc1c8eca22b295bccf7fb7020e4fc27df9d57933cb6b"


def widen_concha(base, col):
    """r17 귀 안쪽의 폭과 귓불 시작 높이를 조정하고 이륜과 이갑개의 명암을 나눈다."""
    v = base[1:-1].reshape(-1, RING_SIZE, 3)
    row, c = np.indices(v.shape[:2])
    c = np.minimum(c, RING_SIZE - c)
    u = (c - 131) / 19
    h = (row - 220) / 29
    r = np.hypot(u, h)
    patch = v.copy()

    x, y, z = patch.transpose(2, 0, 1)
    inside = smooth((145 - c) / 8) * smooth((c - 105) / 13) * smooth((1.06 - r) / 0.4)
    x += inside * 8 * bell(c - 133, row - 221, 8, 15)
    z += inside * 4 * bell(c - 129, row - 221, 12, 16)
    y -= inside * 6 * bell(c - 122, row - 230, 16, 12)

    lobe = bell(row - 238, c - 132, 9, 17)
    patch += (gaussian_filter(patch, (2.4, 2, 0)) - patch) * lobe[:, :, None]
    z -= 3 * bell(c - 143, row - 232, 10, 10)
    z += 3 * bell(c - 124, row - 239, 10, 9)
    y -= 1.5 * bell(c - 134, row - 243, 13, 6)
    free = smooth((139 - v[:, :, 0]) / 10) * smooth((264 - v[:, :, 1]) / 13)
    patch[:, :, :2] = v[:, :, :2] + (patch[:, :, :2] - v[:, :, :2]) * free[:, :, None]
    half = RING_SIZE // 2
    patch[:, half + 1 :] = patch[:, half - 1 : 0 : -1] * [-1, 1, 1]
    q = base.copy()
    q[1:-1] = patch.reshape(-1, 3)
    skin = col[1:-1].reshape(v.shape).copy()

    def tint(weight, target):
        skin[:] += (np.array(target) - skin) * weight[:, :, None]

    tint(0.5 * bell(r - 1.25, 0, 0.21, 1) * smooth((h - 0.66) / 0.46), [154, 82, 39])
    tint(0.58 * bell(r - 1.18, 0, 0.16, 1) * smooth((u - 0.12) / 0.62), [187, 112, 66])
    tint(0.8 * bell(r - 0.95, 0, 0.12, 1), [255, 196, 143])
    tint(0.55 * bell(c - 128, row - 221, 7, 6), [139, 67, 26])
    tint(0.55 * bell(c - 123, row - 227, 4, 4), [132, 61, 23])
    tint(0.7 * bell(row - 234, c - 130, 4, 10), [255, 193, 139])
    paint = col.copy()
    paint[1:-1] = skin.reshape(-1, 3)

    return q, paint


EYE_DOME_HASH = "bd04471f39ed43b662856c4dc1c8a8a288f323e7f9fd21fc1f96a0f73ca55071"


def align_concha_and_tragus(base, col):
    """r21의 이륜 바깥선을 유지하며 측면의 이갑개 중심과 이주 위치를 분리한다."""
    half = RING_SIZE // 2
    v = base[1:-1].reshape(-1, RING_SIZE, 3)
    row, c = np.indices(v.shape[:2])
    h = (row - 220) / 29
    r = np.hypot((c - 131) / 19, h)
    patch = v.copy()
    x, y, z = patch.transpose(2, 0, 1)
    # 측면의 이륜 경계와 귓불 끝에서 읽은 높이별 깊이 보정량이다.
    t = np.array([162, 174, 185, 197, 211, 226, 240, 252, 262, 272])
    arc = (
        smooth((y - 165) / 22)
        * smooth((267 - y) / 13)
        * smooth((x - 103) / 22)
        * smooth((-z - 10) / 20)
    )
    z += arc * PchipInterpolator(t, [0, -4, -6, -4, -2, 0, -1, 0, 1, 0])(
        y.clip(162, 272)
    )
    # 이갑개와 이주를 같은 공간 좌표에서 변형해 얇은 면의 접힘을 줄인다.
    body = (
        smooth((x - 90) / 15)
        * smooth((132 - x) / 12)
        * smooth((y - 185) / 18)
        * smooth((256 - y) / 12)
        * smooth((z + 35) / 10)
        * smooth((20 - z) / 12)
    )
    x += body * (
        -5 * bell(z + 11, y - 222, 13, 14)
        + 3 * bell(z - 1, y - 217, 7, 9)
        + 3 * bell(z + 6, y - 237, 13, 8)
    )
    z += (
        smooth((x - 112) / 14)
        * smooth((y - 205) / 30)
        * smooth((266 - y) / 10)
        * (-2)
        * bell(z + 20, y - 246, 19, 14)
    )
    z += (
        (gaussian_filter(z, (2.7, 1.6)) - z)
        * (
            smooth((r - 0.57) / 0.3)
            * smooth((1.42 - r) / 0.3)
            * smooth((h + 0.4) / 0.5)
        )
        * 0.84
    )
    z -= 6 * body * bell(z + 6, y - 220, 19, 20)
    x += body * 3 * bell(z + 6, y - 216, 6, 10)
    patch[:, half + 1 :] = patch[:, half - 1 : 0 : -1] * [-1, 1, 1]
    q = base.copy()
    q[1:-1] = patch.reshape(-1, 3)
    skin = col[1:-1].reshape(v.shape).copy()

    def shade(weight, shade):
        skin[:] += weight[:, :, None] * (np.array(shade) - skin)

    outer = (
        smooth((abs(x) - 109) / 12) * smooth((y - 168) / 15) * smooth((270 - y) / 17)
    )
    shade(0.63 * outer * bell(c - 150, row - 218, 2.8, 22), [150, 76, 38])
    shade(0.82 * outer * bell(c - 147, row - 219, 5, 21), [255, 199, 146])
    shade(1.0 * body * bell(z + 5, y - 218, 6, 11), [255, 190, 130])
    shade(0.83 * body * bell(z + 19, y - 222, 10, 10), [157, 78, 27])
    shade(0.84 * body * bell(z + 10, y - 232, 6, 5), [121, 56, 20])
    shade(0.65 * body * bell(z + 14, y - 241, 15, 5), [255, 196, 143])
    original = col[1:-1].reshape(v.shape)
    delta = skin - original
    skin[:, half + 1 :] = original[:, half + 1 :] + delta[:, half - 1 : 0 : -1]
    color = col.copy()
    color[1:-1] = skin.reshape(-1, 3)
    return q, color


TRAGUS_HASH = "48c6aec7a911478b3f235cee26e14fc51ee46aa11e74b66b713b2b8e42a2d6cc"


def round_helix_and_lobe(base, col):
    """r22의 정면 귀 폭을 기준으로 귓불과 이륜 뒤쪽의 곡률을 조정한다."""
    half = RING_SIZE // 2
    v = base[1:-1].reshape(-1, RING_SIZE, 3)
    row, c = np.indices(v.shape[:2])
    c = np.minimum(c, RING_SIZE - c)
    h = (row - 220) / 29
    u = (c - 131) / 19
    r = np.hypot(u, h)
    patch = v.copy()
    x, y, z = patch.transpose(2, 0, 1)
    # 귓불 표면을 타원체로 부분 투영한다.
    dx = (x - 110) / 16
    dy = (y - 248) / 19
    dz = (z + 7) / 22
    rad = np.sqrt(dx**2 + dy**2 + dz**2)
    weight = (
        smooth((x - 95) / 11)
        * smooth((y - 228) / 18)
        * smooth((z + 43) / 13)
        * smooth((16 - z) / 13)
        * smooth((rad - 0.35) / 0.5)
    )
    patch += (
        weight[:, :, None]
        * ((1 / np.maximum(rad, 0.1) - 1)[:, :, None])
        * (patch - [110, 248, -7])
        * 0.4
    )
    # 높이별 최외곽을 따라 이륜 단면을 타원 호로 말아 뒷면과 연결한다.
    pivot = np.argmax(v[:, :160, 0], axis=1)
    center = gaussian_filter1d(v[np.arange(len(v)), pivot], 3, axis=0)
    pivot = gaussian_filter1d(pivot.astype(float), 3)
    offset = c - pivot[:, None]
    angle = offset * 0.31

    center[:, 2] = PchipInterpolator(
        [160, 175, 190, 204, 220, 234, 244, 255, 265, 280],
        [-24, -37, -45, -46, -42, -34, -26, -14, -5, 0],
    )(center[:, 1].clip(160, 280))
    strength = (
        0.84
        * smooth((row - 191) / 10)
        * smooth((244 - row) / 9)
        * smooth((8 - abs(offset)) / 4)
    )
    x += strength * (center[:, 0, None] + 7 * (np.cos(angle) - 1) - x)
    z += strength * (center[:, 2, None] - 1 - 8 * np.sin(angle) - z)
    z -= 2 * bell(c - 140, row - 237, 9, 6)
    x -= 2 * bell(offset - 5, row - 218, 3.4, 17)
    t = smooth((r - 0.55) / 0.35) * smooth((1.47 - r) / 0.33) * smooth((u + 0.35) / 0.7)
    patch += (gaussian_filter(patch, (2.8, 2.3, 0)) - patch) * t[:, :, None] * 0.49
    patch += (gaussian_filter(patch, (1.8, 2.0, 0)) - patch) * bell(
        c - 140, row - 221, 4, 17
    )[:, :, None]

    lower = bell(c - 142, row - 238, 8, 6)
    patch += (gaussian_filter(patch, (2, 2, 0)) - patch) * lower[:, :, None] * 0.85

    # 정면에서 행마다 원래 폭으로 복원한다. 인접 행 정점은 거리 제곱만큼 감점한다.
    def support(points):
        a, b, _ = points[:, :180].transpose(2, 0, 1)
        return np.array([np.max(a - 1.2 * (b - i) ** 2) for i in range(160, 280)])

    diff = gaussian_filter1d(support(v) - support(patch), 1.8)
    x += (
        np.interp(y, np.arange(160, 280), diff)
        * smooth((x - 100) / 12)
        * smooth((y - 165) / 12)
        * smooth((270 - y) / 9)
    )
    # 정수리 쪽 접합부와 귓불 끝은 원본 투영을 유지한다.
    editable = smooth((v[:, :, 1] - 180) / 13) * smooth((266 - v[:, :, 1]) / 10)
    patch += (v - patch) * (1 - editable[:, :, None])
    patch[:, half + 1 :] = patch[:, half - 1 : 0 : -1] * [-1, 1, 1]
    q = base.copy()
    q[1:-1] = patch.reshape(-1, 3)
    color = col.copy()
    skin = color[1:-1].reshape(v.shape)
    groove = (
        bell(offset - 5.7, 0, 1.8, 1)
        * smooth((row - 194) / 13)
        * smooth((239 - row) / 13)
    )
    skin -= groove[:, :, None] * [29, 34, 28]
    skin += bell(offset - 1, row - 215, 2.5, 19)[:, :, None] * [7, 15, 11]
    skin -= (
        bell(r - 1.13, 0, 0.095, 1)[:, :, None]
        * smooth((h - 0.56) / 0.45)[:, :, None]
        * [24, 32, 25]
    )
    skin += (col[1:-1].reshape(v.shape) - skin) * (1 - editable[:, :, None])
    return q, color


ROUNDED_HELIX_HASH = "854b6dd92b6d89370628a6c8a86cb14b4cf230a275bd8235ec229d2906d88d16"


def align_inner_fold(base, col):
    """r23 두상의 정면 귀 폭을 유지하면서 측면에서 보이는 이갑개의 경계와 주름을 맞춘다."""
    c = np.arange(len(base) - 2) % RING_SIZE
    c = np.minimum(c, RING_SIZE - c)
    q = base.copy()
    x, y, z = q.T
    w = (
        smooth((abs(x) - 91) / 14)
        * smooth((y - 146) / 31)
        * smooth((294 - y) / 32)
        * smooth((z + 102) / 40)
        * smooth((55 - z) / 48)
    )
    # 이륜 윗면과 후면은 기존 깊이에 가깝게 유지한다.
    w *= np.r_[0, smooth((c - 97) / 17) * smooth((155 - c) / 24), 0]
    z -= w * (
        (4 + 7 * bell(z + 43, y - 212, 29, 47))
        * (1 - 0.18 * smooth((abs(x) - 129) / 14))
    )
    y -= (
        w
        * 3
        * smooth((137 - abs(x)) / 20)
        * smooth((y - 168) / 24)
        * smooth((265 - y) / 21)
    )
    # 좌우 측면 원화의 10개 높이에서 읽은 귀 안쪽 주름의 뒤쪽과 앞쪽 경계다.
    knots = [193, 199, 205, 211, 218, 224, 230, 234, 238, 241]
    left = PchipInterpolator(knots, [-25, -31, -39, -43, -45, -44, -40, -31, -24, -20])(
        y.clip(193, 241)
    )
    right = PchipInterpolator(
        knots, [-24, -21, -22, -25, -26, -24, -19, -16, -17, -19]
    )(y.clip(193, 241))
    distance = np.minimum.reduce(
        [z - left, right - z, (y - 193) * 0.8, (241 - y) * 1.4]
    )
    region = (
        np.r_[0, (smooth((140 - c) / 7) * smooth((c - 104) / 8)).ravel(), 0]
        * smooth((abs(x) - 89) / 16)
        * smooth((134 - abs(x)) / 13)
        * smooth((z + 59) / 14)
        * smooth((-z - 6) / 10)
        * smooth((y - 183) / 12)
        * smooth((250 - y) / 12)
    )
    cavity = smooth((distance + 5) / 10)
    fold = bell(y - 215 + 0.65 * (z + 29), 0, 4, 1) * bell(z + 30, 0, 11, 1)
    x += np.sign(x) * region * (1 - 2 * cavity + 1.5 * fold)
    skin = col.copy()
    dark = np.array([164, 82, 34]) + fold[:, None] * [78, 73, 59]
    bright = np.array([253, 187, 132]) - bell(distance + 1, 0, 3, 1)[:, None] * [
        26,
        32,
        26,
    ]
    mix = smooth((distance + 3) / 6)[:, None]
    skin += region[:, None] * (bright * (1 - mix) + dark * mix - skin) * 0.79
    crease = (
        bell(z + 18, y - 233, 7, 6)
        * np.r_[0, smooth((137 - c) / 6).ravel(), 0]
        * smooth((abs(x) - 94) / 11)
    )
    skin += crease[:, None] * ([134, 65, 26] - skin) * 0.9
    # 이륜 안쪽이 급격히 돌아가는 구간에만 이웃 점 완화를 적용한다.
    chart = q[1:-1].reshape(-1, RING_SIZE, 3)
    column = c.reshape(chart.shape[:2])
    row = np.arange(len(chart))[:, None]
    blend = (
        bell(column - 140, row - 215, 5, 19) * 0.77
        + bell(column - 140, row - 236, 7, 8) * 0.55
    )
    for _ in range(3):
        chart += (gaussian_filter(chart, (1.25, 1.25, 0)) - chart) * blend[:, :, None]
    return q, skin


OUTER_LAYER_HASH = "f8b20dd978141f6ecfd96b114ce347780056ad3830c214cd5b5865e2156103f7"


def round_rear_ear(base, col):
    """r29의 뒷면을 고르게 만들고 이륜 앞쪽을 말아 귀 안쪽의 굴곡과 구분한다."""
    half = RING_SIZE // 2
    v = base[1:-1].reshape(-1, RING_SIZE, 3)
    row, c = np.indices(v.shape[:2])
    c = np.minimum(c, RING_SIZE - c)
    patch = v.copy()
    x, y, z = patch.transpose(2, 0, 1)
    # r29의 후면 중심선과 높이별 단면으로 패임을 메운다.
    radius = 137 - 0.34 * (y - 199) - 0.003 * (y - 199) ** 2
    target = (
        -61
        + 0.39 * (y - 197)
        + 0.009 * (x - radius) ** 2
        + 0.025 * np.maximum(0, 193 - y) ** 2
        + 0.023 * np.maximum(0, y - 245) ** 2
    )
    upper = smooth((c - 123) / 14) * smooth((204 - row) / 15)
    lower = smooth((c - 132) / 13) * smooth((row - 228) / 16)
    center = smooth((c - 147) / 7)
    region = (
        np.maximum.reduce([upper, lower, center])
        * smooth((row - 166) / 13)
        * smooth((265 - row) / 11)
        * smooth((166 - c) / 9)
    )
    region *= smooth((x - radius + 31) / 17)
    z += region * 0.58 * (target - z)
    smooth_area = (
        smooth((row - 162) / 14)
        * smooth((270 - row) / 12)
        * smooth((c - 114) / 17)
        * smooth((172 - c) / 10)
    )
    smooth_area *= np.maximum(
        smooth((c - 147) / 10),
        np.maximum(smooth((203 - row) / 15), smooth((row - 232) / 12)),
    )
    for _ in range(4):
        z += smooth_area * (gaussian_filter(z, (2.7, 2.2)) - z) * 0.8
    region = (
        smooth((row - 164) / 21)
        * smooth((264 - row) / 24)
        * smooth((c - 121) / 14)
        * smooth((179 - c) / 14)
    )
    furrow = bell(x - radius + 17, 0, 8, 1) * smooth((-z - 18) / 17)
    z += region * (5 * furrow - 2 * smooth((x - radius + 17) / 16))
    # 아래쪽 이륜에서 변위를 줄여 귓불이 함께 접히지 않게 한다.
    roll = bell(c - 141, row - 215, 4.3, 18) * smooth((237 - row) / 15)
    z += roll * 4.2
    x -= roll * 0.6
    fold = bell(c - 125, row - 218, 3.6, 5.6) + 0.68 * bell(
        c - 122, row - 224, 2.2, 2.9
    )
    ridge = bell(c - 128, row - 212 + 0.85 * (c - 128), 3.8, 1.9)
    x += 1.35 * ridge - 2 * fold
    z += 1.5 * ridge - 1.8 * fold
    area = (
        smooth((c - 129) / 12)
        * smooth((166 - c) / 9)
        * smooth((row - 178) / 19)
        * smooth((254 - row) / 13)
    )
    patch += (gaussian_filter(patch, (1.5, 1.2, 0)) - patch) * area[:, :, None] * 0.82
    color = col.copy()
    skin = color[1:-1].reshape(v.shape)
    skin -= fold[:, :, None] * [29, 32, 28]
    skin += ridge[:, :, None] * [15, 21, 17]
    skin += roll[:, :, None] * [16, 19, 16]
    skin -= bell(c - 135, row - 211, 1.9, 15)[:, :, None] * [26, 30, 20]
    across = (
        bell(x - radius + 3, 0, 8, 1)
        * smooth((c - 145) / 8)
        * smooth((row - 174) / 16)
        * smooth((260 - row) / 20)
    )
    skin += across[:, :, None] * [32, 42, 40]
    skin -= (furrow * region * smooth((c - 148) / 6))[:, :, None] * [16, 22, 20]
    crown = bell(row - 192, c - 139, 7, 8)
    z += crown * 1.7
    skin += crown[:, :, None] * [7, 12, 12]
    y[:] = v[:, :, 1]
    x += (v[:, :, 0] - x) * smooth((c - 140) / 6)
    z -= (
        5
        * bell(x - 123, y - 179, 8, 9)
        * smooth((c - 118) / 16)
        * smooth((161 - c) / 11)
    )
    z -= (
        4
        * bell(x - 121, y - 177, 4.8, 6)
        * smooth((c - 112) / 12)
        * smooth((160 - c) / 12)
    )
    patch[:, half + 1 :] = patch[:, half - 1 : 0 : -1] * [-1, 1, 1]
    q = base.copy()
    q[1:-1] = patch.reshape(-1, 3)
    return q, color.clip(0, 255)


PROFILE_DOME_HASH = "34d7df35ab2c6e7232a37a55b9e96e1aa27d7f8f080c31a13e2b844b3bf02cd0"


def refine_lid_and_sclera(base, col):
    """r32의 눈꼬리 깊이와 위 눈꺼풀 두께를 좌우 대칭으로 맞춘다."""
    row = np.indices(((len(base) - 2) // RING_SIZE, RING_SIZE))[0]
    q = base.copy()
    x, y, z = q.T
    d = abs(x) - 55
    h = y - 193 + 4 * d / 30
    zone = (
        smooth((z - 50) / 28)
        * smooth((d - 14) / 11)
        * smooth((50 - d) / 17)
        * smooth((30 - abs(h)) / 13)
    )
    z -= 1.85 * zone
    z -= (
        0.60
        * bell(h + 16, 0, 3.3, 1)
        * smooth((z - 55) / 24)
        * smooth((abs(x) - 24) / 18)
        * smooth((95 - abs(x)) / 14)
    )
    inside = (
        smooth((z - 55) / 24) * smooth((abs(x) - 19) / 12) * smooth((95 - abs(x)) / 14)
    )
    # 홍채 중심을 고정하고 속눈썹 선의 바깥쪽만 재표본화한다.
    shift = (
        1.35
        * (0.50 + 0.65 * smooth((d - 6) / 15))
        * inside
        * bell(h + 17, 0, 4.6, 1)
        * smooth((-h - 6) / 7)
    )
    shift -= 0.32 * inside * bell(h - 12, 0, 3, 1)
    inside *= smooth((abs(d) - 11) / 5)
    shift *= smooth((np.hypot(d, h) - 10) / 4)
    skin = col[1:-1].reshape((*row.shape, 3))
    ty = row - shift[1:-1].reshape(row.shape)
    tint = np.stack(
        [
            map_coordinates(
                ch, [ty, np.broadcast_to(np.arange(RING_SIZE), ty.shape)], order=1
            )
            for ch in skin.transpose(2, 0, 1)
        ],
        2,
    )
    (red, green, blue) = tint.transpose(2, 0, 1)
    patch = inside[1:-1].reshape(row.shape)
    white = (
        smooth((blue - 123) / 38)
        * smooth((green - 155) / 36)
        * smooth((86 - (red - blue)) / 28)
        * smooth((19 - abs(h[1:-1].reshape(row.shape))) / 5)
    )
    tint += patch[:, :, None] * white[:, :, None] * [6, 10, 13]
    color = col.copy()
    color[1:-1] = tint.reshape(-1, 3)
    return q, np.clip(color, 0, 255)


LID_HASH = "95d9a6682d420ffe9fb0bb48fa6fefa283a6cbce12332bf1bfd2784764f78116"


def sculpt_helix(base, col):
    q = base.copy()
    patch = q[1:-1].reshape(-1, RING_SIZE, 3)
    row, c = np.indices(patch.shape[:2])
    c = np.minimum(c, RING_SIZE - c)
    x, y, z = patch.transpose(2, 0, 1)
    # 귀 앞면의 곡선을 정면과 측면의 합성 좌표에 배치한다.
    height = (y - 216) / 45
    along = (np.abs(x) - z - 144 - 15 * (-height)) / 48
    radius = np.hypot(along, height)
    window = (
        smooth((c - 110) / 9)
        * smooth((148 - c) / 7)
        * smooth((row - 191) / 9)
        * smooth((249 - row) / 10)
    )
    groove = np.exp(-(((radius - 0.73) / 0.11) ** 2))
    crest = np.exp(-(((radius - 0.89) / 0.13) ** 2))
    fold = np.exp(-(((radius - 0.50) / 0.15) ** 2))
    weight = window * smooth((along + 0.65) / 0.7)
    relief = 0.60 * weight * (3.5 * crest - 3 * groove + 2 * fold)
    z += relief
    # 측면에서 이륜 안쪽이 보이도록 바깥 테두리의 앞쪽 돌출량을 줄인다.
    z -= (
        1.4
        * bell(c - 142, y - 214, 6, 32)
        * smooth((row - 192) / 10)
        * smooth((248 - row) / 10)
    )
    z += 1.4 * bell(c - 128, y - 219, 7, 27) * window
    x += np.sign(x) * relief * smooth((139 - c) / 9)
    # 뒤쪽은 앞면의 위치를 유지하며 귀 뒤쪽의 볼륨만 보충한다.
    z -= (
        3
        * bell(c - 154, y - 217, 5, 33)
        * smooth((row - 191) / 10)
        * smooth((249 - row) / 10)
    )
    tint = col.copy()
    tint[1:-1] *= (
        1 + 0.35 * weight * (0.09 * crest - 0.22 * groove + 0.05 * fold)
    ).reshape(-1, 1)
    return q, tint


HELIX_HASH = "bdf8b04d1b007f014eaf6e35418c373879cecccc524d4c1f73f131902f7e599d"
EAR_CALIBRATION = [
    [248.69471268125562, 164.7098185644555],
    [282.51028419340577, 182.55523537153923],
    [245.78108537435443, 164.02813970087254],
    [253.0152962722159, 166.25722785363945],
    [240.04162081801735, 160.15451971598898],
    [261.80340564657814, 169.26498513398238],
    [250.63159061901655, 163.08066216728778],
    [260.10916773398696, 174.37415668938422],
]


def trace_ear_layers(base, faces, depths, masks, views):
    """원화의 1mm 등급과 보이는 메시의 차이를 정면부터 적층한다. 반대쪽 면은 가림 검사로 제외한다."""
    if (
        depths is None
        or masks is None
        or views is None
        or len(views) != 8
        or depths.shape != (8, 414, 414)
        or masks.shape != depths.shape
        or not np.isfinite(depths).all()
    ):
        raise ValueError("8방향 정합 깊이와 전경 마스크가 필요합니다.")
    q = base.copy()
    chart = q[1:-1].reshape(-1, RING_SIZE, 3)
    row, c = np.indices(chart.shape[:2])
    c = np.minimum(c, RING_SIZE - c)
    for slots, first, last, axis in [
        ((0,), 110, 149, 2),
        ((2, 6), 111, 147, 0),
        ((4,), 149, 166, 2),
    ]:
        total = np.zeros(len(q))
        weights = np.zeros(len(q))
        for slot in slots:
            actual, visible, ids, bary = dc.rasterize(
                world(q), faces, slot, views[slot]
            )
            scale, bias = EAR_CALIBRATION[slot]
            valid = binary_erosion(masks[slot] & visible[103:517], iterations=3)
            levels = np.rint(depths[slot] * scale + bias)
            residual = levels - actual[103:517]
            # 저주파의 정합 오차는 제한하고 국소 등고선의 차이를 반영한다.
            local = gaussian_filter(residual * valid, 5) / np.maximum(
                gaussian_filter(valid.astype(float), 5), 1e-6
            )
            correction = np.clip(residual - local, -3, 3) + np.clip(local, -3, 3) * 0.48
            values = np.pad(correction, ((103, 103), (0, 0)))[visible]
            active = np.pad(valid, ((103, 103), (0, 0)))[visible]
            for j in range(3):
                idx = ids[active, j]
                w = bary[active, j]
                weights += np.bincount(idx, w, minlength=len(q))
                total += np.bincount(idx, w * values[active], minlength=len(q))

        def paired(field):
            arr = field[1:-1].reshape(chart.shape[:2])
            return gaussian_filter(
                arr + arr[:, (-np.arange(RING_SIZE)) % RING_SIZE], (1.7, 1.4)
            )

        delta = paired(total) / np.maximum(paired(weights), 0.7)
        region = (
            smooth((c - first) / 6)
            * smooth((last - c) / 5)
            * smooth((row - 191) / 10)
            * smooth((248 - row) / 9)
        )
        direction = (
            np.sign(chart[:, :, 0]) if axis == 0 else (-1 if slots == (4,) else 1)
        )
        chart[:, :, axis] += (
            direction * delta * region * (0.12 if slots == (4,) else 0.29)
        )
    return q


TRACE_HASH = "bf917b14590b9d355b116ecb5a6858f5406b31fcea15ffe4e9471757a8504c22"
GROOVE_WINDOWS = {
    0: (82, 99),
    1: (94, 119),
    2: (160, 186),
    6: (219, 246),
    7: (285, 311),
}


def groove_lines(rgb):
    lines = {}
    for slot, (start, end) in GROOVE_WINDOWS.items():
        band = rgb[slot, 190:235, start:end, 1].astype(float)
        lines[slot] = gaussian_filter1d(start + band.argmin(axis=1).astype(float), 1.8)
    return lines


def trace_concha(base, col, rgb, views):
    """r27.1 정합 창에서 이주 옆 경계를 추적한다. 사선의 수평 투영은 정면과 측면의 가중합으로 근사한다."""
    if views is None or len(views) != 8 or rgb.shape != (8, 414, 414, 3):
        raise ValueError("정합된 8방향 두상 원화와 카메라가 필요합니다.")
    lines = groove_lines(rgb)
    q = base.copy()
    chart = q[1:-1].reshape(-1, RING_SIZE, 3)
    _, c = np.indices(chart.shape[:2])
    c = np.minimum(c, RING_SIZE - c)
    x, y, z = chart.transpose(2, 0, 1)
    center = chart[:, 122].copy()
    errors = {}
    for slot, line in lines.items():
        sign = 1 if slot > 3 else -1
        pix = dc.project(world(center * [sign, 1, 1]), slot, views[slot])
        errors[slot] = sign * (
            np.interp(pix[:, 1] - 103, np.arange(190, 235), line) - pix[:, 0]
        )
    dx = errors[0]
    dz = -(errors[2] + errors[6]) / 2
    oblique = -(errors[1] + errors[7]) / 2
    correction = oblique + 0.82 * dx - 0.55 * dz
    dx = gaussian_filter1d(dx - 0.45 * correction, 1.4)
    dz = gaussian_filter1d(dz + 0.3 * correction, 1.4)
    support = (
        smooth((y - 178) / 18)
        * smooth((246 - y) / 15)
        * smooth((c - 106) / 12)
        * smooth((140 - c) / 12)
    )
    w = support * bell(c - 122, 0, 10, 1)
    x += np.sign(x) * w * dx.clip(-6, 4)[:, None] * 0.65
    z += w * dz.clip(-5, 6)[:, None] * 0.7
    tragus = bell(c - 116, y - 215, 3.4, 8) * support
    x += np.sign(x) * 2.9 * tragus
    z += 1.5 * tragus
    tint = col.copy()
    ridge = 122 + 3.7 * bell(y - 207, 0, 5.5, 1) - 1.8 * bell(y - 222, 0, 7, 1)
    dark = support * bell(c - ridge, 0, 2.35, 1)
    tint[1:-1] *= 1 - dark.reshape(-1, 1) * [0.26, 0.45, 0.47]
    return q, tint


CONCHA_TRACE_HASH = "c4390edd7e10e71602e21a269497a28976a38ddbce9d3f7ad48255cf686c2600"


def refine_nose_lips(base, col):
    """r36 정면 좌표에서 코 중심선과 양 볼을 유지하며 콧방울과 입술의 앞뒤 두께를 조절한다."""
    x, y, z = base.T
    d = np.abs(x)
    support = (
        smooth((z - 95) / 20)
        * smooth((y - 213) / 15)
        * smooth((315 - y) / 10)
        * smooth((52 - d) / 12)
    )
    wing = bell(d - 16, y - 249, 6, 8)
    nostril = bell(d - 11, y - 254 + 0.32 * (d - 11), 4, 2.1)
    side = bell(d - 22, y - 250, 3, 8)
    nose = smooth((d - 4) / 7) * (2.2 * wing - 0.95 * nostril - 0.55 * side)
    line = 287 - 0.0032 * x**2
    upper = bell(d - 9, y - 277, 12, 4)
    lower = bell(x, y - 298, 20, 5)
    cleft = bell(x, y - line, 28, 1.7)
    lip = 1.1 * upper + 2.25 * lower - 0.9 * cleft - 1.25 * bell(x, y - 281, 14, 2.6)
    q = base.copy()
    q[:, 2] += support * (nose + lip * smooth((y - 265) / 6))
    colors = col.copy()
    colors += support[:, None] * (
        lower[:, None] * [9, 15, 11]
        - cleft[:, None] * [8, 10, 7]
        + wing[:, None] * [2, 4, 2]
    )
    return q, colors


LIP_PROFILE_HASH = "d493ffb227843f455b296f02d79161e0ba0414c5b5a711a885704fb4654430c6"


def fold_lip_seam(base, col, rgb):
    """r37의 연속 표면을 접어 닫힌 입술 단면을 만든다. 윗입술과 아랫입술의 정점을 분리하지 않는다."""
    if (
        rgb.shape != (8, 414, 414, 3)
        or base.shape != (328 * RING_SIZE + 2, 3)
        or col.shape != base.shape
    ):
        raise ValueError("정합된 두상 원화와 r37의 정점 및 색상 배열을 확인하세요.")
    # 양쪽 입술의 어두운 경계를 평균해 중앙과 입꼬리의 높이를 정한다.
    band = rgb[0, 280:293, 171:244, 1].astype(float)
    rim = 280.5 + band.argmin(0)
    seam = gaussian_filter1d((rim[36:] + rim[36::-1]) * 0.5, 1.7)
    q = base.copy()
    patch = q[1:-1].reshape(-1, RING_SIZE, 3)
    colors = col.copy()
    tint = colors[1:-1].reshape(-1, RING_SIZE, 3)
    x, y, z = patch.transpose(2, 0, 1)
    d = abs(x[273])
    width = smooth((38 - d) / 6) * smooth((z[273] - 102) / 10)
    center = np.interp(d, np.arange(len(seam)), seam)
    shift = (center - y[273]) * 0.55
    # 위아래 두 줄을 좁혀 안쪽 벽으로 연결하고 바깥의 두 줄로 입술 볼륨을 지지한다.
    for i in range(-7, 8):
        k = 273 + i
        y[k] += width * shift * np.exp(-((i / 4) ** 2))
        if abs(i) <= 2:
            y[k] += width * (np.sign(i) * [0, 0.82, 2.26][abs(i)] - i * 1.33)
        inset = [1.8, 0.4, -0.1, -0.08, 0, 0, 0, 0][abs(i)]
        z[k] -= width * (inset + 0.62 * bell(d - 33, i, 3.3, 1.8))
        if abs(i) <= 1:
            tint[k] *= 1 - width[:, None] * (
                [0.09, 0.18, 0.19] if not i else np.array([0.01, 0.02, 0.02])
            )
    return q, colors


LIP_SEAM_HASH = "f76532dc8c2c58035ed416414d6bc57a845d3a194bc30dd069b12a9b3438ceb2"


def refine_portrait(base, col, rgb, faces, views, masks):
    """r38 눈꺼풀의 깊이를 완화한 후 가시 면에만 시점별 색상 잔차를 누적해 좌우에 함께 적용한다."""
    if (
        views is None
        or len(views) != 8
        or masks is None
        or masks.shape != (8, 414, 414)
        or rgb.shape != (8, 414, 414, 3)
    ):
        raise ValueError("정합된 원화와 전경 마스크, 카메라 8개가 필요합니다.")
    q = base.copy()
    chart = q[1:-1].reshape(-1, RING_SIZE, 3)
    x, y, z = chart.transpose(2, 0, 1)
    eye = (
        smooth((abs(x) - 18) / 9)
        * smooth((99 - abs(x)) / 13)
        * smooth((y - 151) / 15)
        * smooth((231 - y) / 14)
        * smooth((z - 39) / 24)
    )
    chart[:, :, 2] += eye * 0.66 * (gaussian_filter(z, 1.45) - z)
    points = world(q)
    normals = modeling.calculate_vertex_normals(points, faces)
    numerator = np.zeros_like(col, dtype=float)
    denominator = np.zeros(len(q))
    for i, view in enumerate(views):
        pix = dc.project(points, i, view)
        hit, bary = appearance.visible_triangle_samples(pix, faces)
        hit = hit[103:517]
        valid = (hit >= 0) & binary_erosion(masks[i], iterations=3)
        ids = faces[hit[valid]]
        weights = bary[103:517][valid]
        axes = dc.project(np.eye(3), i, view) - dc.project(np.zeros((3, 3)), i, view)
        n = (normals[ids] * weights[:, :, None]).sum(1) @ (
            axes / np.linalg.norm(axes, axis=0)
        )
        shade = np.clip(0.89 + 0.15 * (n @ [-0.32, -0.5, 0.8]), 0.58, 1.04)
        rendered = (col[ids] * weights[:, :, None]).sum(1)
        residual = rgb[i][valid] / shade[:, None] - rendered
        confidence = np.clip(n[:, 2], 0, 1) ** 1.7 / (
            1 + (np.linalg.norm(residual, axis=1) / 52) ** 2
        )
        for j in range(3):
            w = confidence * weights[:, j]
            idx = ids[:, j]
            denominator += np.bincount(idx, w, minlength=len(q))
            for channel in range(3):
                numerator[:, channel] += np.bincount(
                    idx, w * residual[:, channel], minlength=len(q)
                )

    def mirror(field):
        grid = field[1:-1].reshape(-1, RING_SIZE, field.shape[-1])
        return grid + grid[:, (-np.arange(RING_SIZE)) % RING_SIZE]

    diff = mirror(numerator) / (mirror(denominator[:, None]) + 0.32)
    diff = gaussian_filter(diff, (1.4, 1.4, 0))
    diff *= 1 - 0.84 * bell(x, y - 264, 50, 56)[:, :, None]
    diff *= 1 - 0.8 * bell(abs(x) - 76, y - 151, 29, 16)[:, :, None]
    tint = col.copy()
    region = smooth((y - 92) / 33) * smooth((371 - y) / 27)
    tint[1:-1] += (diff.clip(-24, 24) * region[:, :, None] * 0.76).reshape(-1, 3)
    return q, tint.clip(0, 255)


PORTRAIT_HASH = "22178e03445f6d01c3f737f321cddf8d1733b442394806cbff00c3f2d8505958"


def round_ear_attachment(base, col):
    """r39의 귓불과 뒤쪽 접합부를 완화한 뒤 이륜의 둥근 단면과 안쪽 골을 복원한다."""
    q = base.copy()
    chart = q[1:-1].reshape(-1, RING_SIZE, 3)
    row, c = np.indices(chart.shape[:2])
    c = np.minimum(c, RING_SIZE - c)
    gate = (
        smooth((row - 181) / 12)
        * smooth((260 - row) / 11)
        * smooth((c - 99) / 11)
        * smooth((180 - c) / 15)
    )
    lower = smooth((row - 221) / 16)
    upper = smooth((210 - row) / 13)
    rear = smooth((c - 134) / 13)
    weight = gate * np.maximum.reduce([lower, upper, rear])
    chart += weight[:, :, None] * (gaussian_filter(chart, (3.3, 3.1, 0)) - chart)
    x, y, z = chart.transpose(2, 0, 1)
    x += (
        np.sign(x)
        * gate
        * (
            3.4 * bell(c - 147, row - 219, 8, 34)
            + 1.5 * bell(c - 135, row - 239, 12, 10)
        )
    )
    y += gate * (
        2.5 * bell(c - 131, row - 244, 12, 8) - 2.7 * bell(c - 132, row - 196, 13, 8)
    )
    z -= gate * 6.1 * bell(c - 146, row - 213, 10, 30)
    tint = col.copy()
    colors = tint[1:-1].reshape(chart.shape)
    colors += weight[:, :, None] * (gaussian_filter(colors, (2, 2, 0)) - colors)
    radius = np.hypot((c - 123) / 14, (row - 220) / 19)
    front = gate * smooth((c - 114) / 9) * smooth((239 - row) / 12)
    furrow = front * bell(radius - 1, 0, 0.115, 1)
    roll = front * bell(radius - 1.31, 0, 0.16, 1)
    z += 1.4 * roll - 1.7 * furrow
    x += np.sign(x) * (0.8 * roll - 1.3 * furrow)
    colors += roll[:, :, None] * [12, 16, 12] - furrow[:, :, None] * [42, 54, 45]
    y -= gate * 2.7 * bell(c - 132, row - 247, 6.5, 6)
    z -= gate * 2.9 * bell(c - 137, row - 240, 8, 9)
    z += gate * 1.85 * bell(c - 123, row - 241, 6, 8)
    ridge = gate * bell(c - 153, row - 218, 4, 23)
    z -= ridge * 1.9
    colors += ridge[:, :, None] * [8, 14, 10]
    return q, tint


ROUND_ATTACHMENT_HASH = (
    "aa2fd86e9b993d0901762a810682b3a3b301ac76aba90b1b0e23a62de73a9966"
)


def separate_rear_folds(base, col):
    """후면 중앙부의 두 골을 원화의 기울기와 간격에 맞춰 분리한다. 정면과 귓불 끝은 고정한다."""
    q = base.copy()
    chart = q[1:-1].reshape(-1, RING_SIZE, 3)
    row, c = np.indices(chart.shape[:2])
    c = np.minimum(c, RING_SIZE - c)
    x, y, z = chart.transpose(2, 0, 1)
    gate = (
        smooth((row - 188) / 10)
        * smooth((249 - row) / 10)
        * smooth((c - 147) / 6)
        * smooth((173 - c) / 9)
    )
    height = (y - 215) / 40
    outer = 125 - 11 * height
    root = 112 - 11 * height
    crease = gate * bell(abs(x) - outer, height, 3.5, 1.45)
    join = gate * bell(abs(x) - root, height, 3.7, 1.6)
    roll = gate * bell(abs(x) - (outer + root) / 2, height, 4.9, 1.5)
    z += 1.95 * crease + 3.1 * join - 1.2 * roll
    tint = col.copy()
    colors = tint[1:-1].reshape(chart.shape)
    colors += (
        roll[:, :, None] * [25, 39, 32]
        - crease[:, :, None] * [31, 40, 26]
        - join[:, :, None] * [20, 30, 22]
    )
    return q, tint.clip(0, 255)


REAR_FOLDS_R41_HASH = "a146c8c2d2cb12a3495a9a781915f65d01fab296df2a1c01b53e83f90e483306"


def fit_submental_curve(base, col):
    """고정 측면 카메라 두 대에서 읽은 턱 밑 높이를 중앙 단면에 맞추고 목 양쪽으로 이동량을 줄인다."""
    q = base.copy()
    chart = q[1:-1].reshape(-1, RING_SIZE, 3)
    row, c = np.indices(chart.shape[:2])
    c = np.minimum(c, RING_SIZE - c)
    x, y, z = chart.transpose(2, 0, 1)
    width = smooth((65 - abs(x)) / 40)
    weight = width * smooth((row - 300) / 9) * smooth((322 - row) / 5)
    section = PchipInterpolator(
        [40, 43, 46, 50, 55, 62, 74, 87, 97, 105, 114, 121, 125],
        [358, 349, 343, 338, 335.4, 339, 342, 345, 346, 345.5, 342.4, 336, 330],
    )
    profile = section(z[:, 0].clip(40, 125))
    offset = (profile - y[:, 0]).clip(-3.6, 3.6)
    y += weight * gaussian_filter1d(offset, 0.56)[:, None] * bell(x, 0, 32, 1)
    lateral = (
        smooth((row - 270) / 18)
        * smooth((321 - row) / 13)
        * smooth((c - 46) / 28)
        * smooth((139 - c) / 22)
    )
    chart += lateral[:, :, None] * (gaussian_filter(chart, (3.5, 5, 0)) - chart) * 0.72
    tint = col.copy()
    colors = tint[1:-1].reshape(chart.shape)
    under = smooth((row - 293) / 14) * smooth((321 - row) / 6) * smooth((110 - c) / 35)
    colors -= under[:, :, None] * [6, 9, 6]
    return q, tint


SUBMENTAL_R42_HASH = "b2ceb15f8d8fa74c613e8881cc0f40f7f66636972c37823ffdcc627ebf010764"


def brow_arc(base, col):
    """r42 눈썹 바깥쪽만 대칭 곡선으로 채색한다. 눈썹 안쪽과 메시 형상을 보존한다."""
    _, c = np.indices((328, RING_SIZE))
    c = np.minimum(c, RING_SIZE - c)
    y = base[1:-1, 1].reshape(c.shape)
    # 정면과 사선에서 측정한 눈썹 두께를 끝으로 갈수록 측면 표본에 맞춰 줄인다.
    columns = [13, 15, 18, 23, 31, 40, 48, 54, 59, 64, 70, 75, 79, 80]
    t = c.clip(13, 80)
    arc = PchipInterpolator(
        columns,
        [
            162,
            159,
            156.8,
            155,
            153,
            150.6,
            149,
            148.5,
            148.7,
            149.6,
            151.6,
            153.6,
            155.6,
            156,
        ],
    )(t)
    width = PchipInterpolator(
        columns, [0, 4.4, 7, 8.15, 8.35, 8.4, 8.1, 7.55, 7, 6.3, 4.8, 2.45, 0.7, 0]
    )(t)
    coverage = smooth((width - abs(y - arc) + 0.95) / 1.9)
    coverage *= smooth((80 - c) / 3)
    zone = (
        smooth((c - 49) / 19)
        * smooth((85 - c) / 5)
        * smooth((y - 129) / 8)
        * smooth((170 - y) / 4)
    )
    colors = col.copy()
    chart = colors[1:-1].reshape(-1, RING_SIZE, 3)
    valid = chart[:, :, 1] > 135
    weights = gaussian_filter(valid.astype(float), (6, 3))
    skin = gaussian_filter(
        np.where(valid[:, :, None], chart, 0), (6, 3, 0)
    ) / np.maximum(weights[:, :, None], 0.01)
    brown = (
        np.array([91, 48, 25])
        + ((y - arc) * -1.2 + 5 * np.cos((y - arc) * 2.55 - 0.4 * c))[:, :, None]
    )
    target = skin + (brown - skin) * coverage[:, :, None]
    chart += zone[:, :, None] * (target - chart) * 0.91
    q = base.copy()
    return q, colors


BROW_R43_HASH = "c65910afb10b526caefabe68e0da1cf3f1c6aae637f125334c51af566ac08af1"
IRIS_DEPTH_WEIGHTS = [
    1.3067564552587476,
    -0.31953208547229794,
    -1.1157438241332942,
    0.5475591189568573,
    -0.4963106406419921,
    -0.03260233941715537,
]
IRIS_DEPTH_REGIONS = (
    (48, 180, 14, 4),
    (50, 190, 17, 10),
    (52, 201, 15, 9),
    (64, 193, 12, 12),
    (38, 190, 7, 10),
    (64, 180, 10, 5),
)


def refine_iris_profile(base, col):
    """양쪽 측면과 앞 사선에서 눈의 색과 홍채 폭을 대조해 구한 변위를 정면 깊이 축에만 적용한다."""
    x, y, z = base.T
    d = np.abs(x)
    weight = (
        smooth((z - 71) / 16)
        * smooth((d - 27) / 11)
        * smooth((76 - d) / 9)
        * smooth((y - 171) / 9)
        * smooth((214 - y) / 10)
    )
    result = base.copy()
    for (cx, cy, w, h), amount in zip(
        IRIS_DEPTH_REGIONS, IRIS_DEPTH_WEIGHTS, strict=True
    ):
        result[:, 2] += amount * weight * bell(d - cx, y - cy, w, h)
    return result, col


SCULPT_BY_HASH = {
    BROW_R43_HASH: refine_iris_profile,
    SUBMENTAL_R42_HASH: brow_arc,
    REAR_FOLDS_R41_HASH: fit_submental_curve,
    ROUND_ATTACHMENT_HASH: separate_rear_folds,
    PORTRAIT_HASH: round_ear_attachment,
    CONCHA_TRACE_HASH: refine_nose_lips,
    LID_HASH: sculpt_helix,
    PROFILE_DOME_HASH: refine_lid_and_sclera,
    OUTER_LAYER_HASH: round_rear_ear,
    ROUNDED_HELIX_HASH: align_inner_fold,
    TRAGUS_HASH: round_helix_and_lobe,
    EYE_DOME_HASH: align_concha_and_tragus,
    PRESERVED_ENDS_HASH: widen_concha,
    DEPTH_HASH: fit_visible_rim,
    ATTACHMENT_HASH: round_projected_rim,
    ORBIT_HASH: deepen_attachment,
    SHELL_HASH: refine_neck,
    ALIGNED_HASH: round_lobes,
    LOBE_HASH: define_helix,
    INITIAL_HELIX_HASH: define_antihelix,
}


VISIBLE_RIM_HASH = "61f7d591add33dc1d71333205aa3382ceb4539e564ea44833b93a6cf74885b8a"


def blend_lobe(base):
    """r14 귓불과 이륜 하단의 꺾임을 완화하고, 귓불 안쪽의 오목한 부분을 채운다."""

    patch = base[1:-1].reshape(-1, RING_SIZE, 3).copy()
    x, y, z = patch.transpose(2, 0, 1)
    row, c = np.indices(x.shape)
    u = (c - 131) / 19
    h = (row - 220) / 29
    r = np.hypot(u, h)
    lower = smooth((h - 0.24) / 0.4) * smooth((1.62 - r) / 0.31)
    z -= lower * 4 * bell(u - 0.49, h - 0.71, 0.51, 0.35)
    x -= lower * 4 * bell(u + 0.13, h - 0.55, 0.41, 0.21)
    patch += (gaussian_filter(patch, (3.6, 2.5, 0)) - patch) * lower[:, :, None]
    x += lower * 2 * bell(u - 0.33, h - 0.84, 0.4, 0.3)
    y += lower * 1.5 * bell(h - 0.93, 0, 0.25, 1)
    z += lower * 5 * bell(u - 0.28, h - 0.82, 0.4, 0.28)
    x -= 2 * bell(u + 0.43, h - 0.39, 0.25, 0.29)
    z += 2 * bell(u + 0.43, h - 0.36, 0.25, 0.3)
    z += 10 * bell(u - 0.64, h - 0.55, 0.31, 0.25)
    z += 4 * bell(u - 0.84, h - 0.13, 0.18, 0.28)
    z += 6 * bell(u - 0.29, h - 0.76, 0.28, 0.18)
    y -= 0.9 * bell(h - 0.94, 0, 0.17, 1) * smooth((1.49 - r) / 0.29)
    # 평활화로 좁아진 정면 이륜 하단의 폭을 복원한다.
    x += 3.45 * bell(y - 246, 0, 11, 1) * smooth((x - 110) / 17) * smooth((10 - z) / 25)
    z -= 1.4 * bell(u - 0.68, h - 0.49, 0.24, 0.19)
    patch[:, 241:] = patch[:, 239:0:-1] * [-1, 1, 1]
    result = base.copy()
    result[1:-1] = patch.reshape(-1, 3)
    return result


def sample_ear_views(q, colors, faces, views, rgb, masks, slots, sigma):
    """지정한 시점에 보이는 원화 표본을 시선과 법선의 일치도에 따라 쌓고 양쪽 평균을 적용한다."""
    if (
        views is None
        or len(views) != 8
        or masks is None
        or masks.shape != (8, 414, 414)
        or rgb.shape != (8, 414, 414, 3)
    ):
        raise ValueError("8방향 카메라와 414px 원화 및 전경 마스크를 확인하세요.")

    points = world(q)
    normals = modeling.calculate_vertex_normals(points, faces)
    total = np.zeros_like(colors, dtype=float)
    weights = np.zeros(len(q))
    for i, view in enumerate(views):
        if i not in slots:
            continue
        pix = dc.project(points, i, view)
        hit, bary = appearance.visible_triangle_samples(pix, faces)
        hit = hit[103:517]
        valid = (hit >= 0) & binary_erosion(masks[i], iterations=3)
        ids = faces[hit[valid]]
        w = bary[103:517][valid]
        axes = dc.project(np.eye(3), i, view) - dc.project(np.zeros((3, 3)), i, view)
        axes /= np.linalg.norm(axes, axis=0)
        n = (normals[ids] * w[:, :, None]).sum(1) @ axes
        lighting = np.clip(0.89 + 0.15 * (n @ [-0.32, -0.5, 0.8]), 0.62, 1.04)
        sample = rgb[i][valid] / lighting[:, None]
        conf = np.clip(n[:, 2], 0, 1) ** 2
        conf *= (sample[:, 2] < 219) & (sample[:, 0] > 115)
        for j in range(3):
            idx = ids[:, j]
            ww = conf * w[:, j]
            weights += np.bincount(idx, ww, minlength=len(q))
            for ch in range(3):
                total[:, ch] += np.bincount(idx, ww * sample[:, ch], minlength=len(q))

    def filter_chart(data):
        a = data[1:-1].reshape(-1, RING_SIZE, data.shape[-1])
        a = a + a[:, (-np.arange(RING_SIZE)) % RING_SIZE]
        return gaussian_filter(a, sigma, mode="wrap").reshape(-1, data.shape[-1])

    confidence = filter_chart(weights[:, None])
    return filter_chart(total) / (confidence + 1e-7), confidence[:, 0]


def blend_ear_views(q, colors, faces, views, rgb, masks):
    """정면과 사선·측면에 동시에 보이는 귀 연골의 색을 같은 위치에서 대조한다."""
    layer, confidence = sample_ear_views(
        q, colors, faces, views, rgb, masks, (0, 1, 2, 6, 7), (0.5, 0.45, 0)
    )
    rows, c = np.indices((328, RING_SIZE))
    radius = np.hypot((np.minimum(c, RING_SIZE - c) - 129) / 18.5, (rows - 217) / 27.5)
    alpha = smooth((1.20 - radius) / 0.23).ravel() * smooth(confidence / 0.55)
    result = colors.copy()
    result[1:-1] += alpha[:, None] * np.clip(layer - colors[1:-1], -58, 58) * 0.68
    return result


def paint_rear_shell(q, colors, faces, views, rgb, masks):
    layer, confidence = sample_ear_views(
        q, colors, faces, views, rgb, masks, (3, 4, 5), (1.2, 1, 0)
    )
    out = colors.copy()
    x, y, z = q[1:-1].T
    alpha = (
        smooth((abs(x) - 87) / 23)
        * smooth((y - 141) / 25)
        * smooth((292 - y) / 25)
        * smooth((25 - z) / 32)
        * smooth((z + 87) / 29)
    )
    rows, c = np.indices((len(x) // RING_SIZE, RING_SIZE))
    u = (np.minimum(c, RING_SIZE - c) - 131) / 19
    h = (rows - 220) / 29
    r = np.hypot(u, h)
    alpha *= (
        smooth((r - 0.94) / 0.18) * smooth((1.51 - r) / 0.26) * smooth((u + 0.2) / 0.57)
    ).ravel() * smooth(confidence / 0.6)
    out[1:-1] += alpha[:, None] * np.clip(layer - colors[1:-1], -65, 65) * 0.68
    shade = bell(r - 1.085, 0, 0.065, 1) * smooth((u + 0.15) / 0.53)

    out[1:-1] -= shade.reshape(-1, 1) * [21, 27, 23]
    out[1:-1] += bell(u - 0.14, h - 0.72, 0.46, 0.22).reshape(-1, 1) * [5, 10, 6]
    lobes = (
        smooth((h - 0.27) / 0.47)
        * smooth((1.49 - r) / 0.25)
        * smooth((u + 0.69) / 0.56)
    )
    skin = np.array([251, 183, 125]) - bell(r - 1.34, 0, 0.14, 1).reshape(-1, 1) * [
        32,
        42,
        33,
    ]
    out[1:-1] += (skin - out[1:-1]) * lobes.reshape(-1, 1) * 0.61
    return out


BLENDED_LOBE_HASH = "9000684815c0741887d5c88685b9992f1206d095112bd009f01459706169268b"


def open_concha(base):
    """r15의 정면 외곽을 보존하며 측면에서 대이륜과 이갑개가 노출되도록 단면을 펼친다."""
    result = base.copy()
    patch = result[1:-1].reshape(-1, RING_SIZE, 3)
    row, c = np.indices(patch.shape[:2])
    c = np.minimum(c, RING_SIZE - c)
    radius = np.hypot((c - 131) / 19, (row - 220) / 29)
    x, y, z = patch.transpose(2, 0, 1)
    band = bell(row - 217, 0, 19, 1) * smooth((1.45 - radius) / 0.3)
    z -= 7 * band * bell(c - 143, 0, 6, 1)
    side = np.sign(x)
    x += side * 6 * band * bell(c - 124, 0, 6, 1) * smooth((141 - c) / 6)
    inside = (
        smooth((c - 109) / 9) * smooth((141 - c) / 8) * smooth((1.14 - radius) / 0.48)
    )
    patch += (gaussian_filter(patch, (3, 3, 0)) - patch) * inside[:, :, None]
    ridge = bell(z + 13, y - 209 + 0.55 * (z + 13), 16, 7)
    bowl = bell(z + 12, y - 224, 11, 13)
    tragus = bell(z - 2, y - 221, 6, 11)
    x += side * inside * (5 * ridge - 4 * bowl + 4 * tragus)
    return result


OPEN_CONCHA_HASH = "289f53c1636735d60093b425a99b8d2fad7666bf666a68d3559e53ce66842ddc"


def preserve_ear_ends(base, prior):
    """r15의 귀 상하단은 유지하고 펼친 단면은 중앙에만 적용한다."""
    y = prior[:, 1]
    weight = smooth((y - 185) / 15) * smooth((251 - y) / 14)
    return prior + (base - prior) * weight[:, None]


def profile_errors(base, faces, views, masks):
    """고정 카메라 두 측면의 행별 윤곽 오차다. 양수이면 앞쪽으로 더 돌출해야 한다."""
    if (
        views is None
        or len(views) != 8
        or masks is None
        or masks.shape != (8, 414, 414)
    ):
        raise ValueError("정면 적층 원화 마스크와 카메라 8개를 확인하세요.")
    points = world(base)
    errors = []
    for i, step in ((2, -1), (6, 1)):
        pixels = dc.project(points, i, views[i])
        hit, _ = appearance.visible_triangle_samples(pixels, faces)
        visible = hit[103:517, ::step] >= 0
        ref = masks[i, :, ::step]
        if not (visible[180:337].any(1) & ref[180:337].any(1)).all():
            raise ValueError("측면 윤곽에 빈 행이 있습니다.")
        errors.append(visible.argmax(1) - ref.argmax(1))
    return np.array(errors)


def profile_fit(base, faces, views, masks):
    """좌우 측면의 평균 보정량을 코와 입술 중심에서 양 볼로 감쇠시킨다."""
    errors = profile_errors(base, faces, views, masks)
    offset = gaussian_filter1d(errors.mean(0).clip(-5, 5), 1.7)
    x, y, z = base.T
    weight = smooth((y - 180) / 13) * smooth((303 - y) / 13) * smooth((z - 86) / 22)
    radius = 15 + 14 * smooth((y - 256) / 16)
    fitted = base.copy()
    fitted[:, 2] += (
        weight
        * np.exp(-((x / radius) ** 2))
        * np.interp(y, np.arange(len(offset)) + 0.5, offset)
        * 0.88
    )
    return fitted


WIDE_CONCHA_HASH = "ab2b8ec7f69b47a04444ed4e49396292893b319b83b936afbb42ce0bb8f13091"


def round_rim_section(q, col):
    """정면 적층본의 귓바퀴 단면과 귓불 경계를 완화한다. 입력 좌표는 복사한다."""
    q = q.copy()
    v = q[1:-1].reshape(-1, RING_SIZE, 3)
    row, c = np.indices(v.shape[:2])
    c = np.minimum(c, RING_SIZE - c)
    patch = v
    z = patch[:, :, 2]

    w = bell(c - 144, row - 220, 9, 19)
    z += (gaussian_filter(z, (2.7, 2.4)) - z) * w * 0.75
    z += 2 * bell(c - 146, row - 221, 5, 18)
    z -= 2 * bell(c - 140, row - 220, 5, 19)
    z += 3 * bell(c - 131, row - 238, 12, 8)
    z -= 2 * bell(c - 143, row - 202, 6, 12)
    half = RING_SIZE // 2
    patch[:, half + 1 :] = patch[:, half - 1 : 0 : -1] * [-1, 1, 1]
    skin = col[1:-1].reshape(v.shape).copy()

    def tint(w, target):
        skin[:] += (np.array(target) - skin) * w[:, :, None]

    tint(0.84 * bell(c - 146, row - 218, 5, 22), [255, 194, 139])
    tint(0.4 * bell(c - 153, row - 216, 4, 24), [162, 88, 42])
    tint(0.45 * bell(c - 129, row - 247, 15, 4), [159, 81, 35])
    tint(0.72 * bell(c - 125, row - 228, 6, 3), [129, 62, 23])
    tint(0.77 * bell(c - 117, row - 224, 4, 6), [255, 193, 129])
    paint = col.copy()
    paint[1:-1] = skin.reshape(-1, 3)

    return q, paint


PROFILE_HASH = "95b5857005ddbb59f81c415cab45f61233a883015ef47a0839e0b6d22231686b"


def curve_visible_eye(base):
    """r19의 정면 좌표와 색을 유지하고 측면 홍채를 가리는 안쪽 눈꺼풀 깊이를 조절한다."""
    q = base.copy()
    x, y, z = q.T
    d = abs(x) - 55
    h = y - 193 + 4 * d / 30
    r = np.hypot(d / 30, h / (14 - 3 * np.minimum(1, abs(d) / 30)))
    sphere = 106.3 - 0.0118 * (d + 13) ** 2 - 0.015 * h**2
    lid = bell(r - 1, 0, 0.18, 1) * (1.7 + 3.9 * smooth(-h / 9))
    w = smooth((2 - r) / 0.85) * smooth((abs(x) - 15) / 21) * smooth((z - 56) / 28)
    z += w * (sphere + lid - z)
    z += (
        smooth((abs(x) - 17) / 14)
        * 1.55
        * bell(d + 5, h, 10, 10)
        * smooth((z - 50) / 30)
    )
    z += (
        smooth((abs(x) - 17) / 14)
        * smooth((z - 60) / 25)
        * (1.0 * bell(d + 9, h + 12, 15, 4) - 2.1 * bell(d - 24, h, 13, 8))
    )

    return q


VISIBLE_EYE_HASH = "0d276d610343dcb544758453db6472080cfbc5c6d2194c8389486d1a9773e17e"


def fit_eye_dome(base):
    """r20의 정면과 정점색을 고정하고 안구의 곡률과 눈꺼풀 두께를 분리한다."""
    x, y, z = base.T
    d = abs(x) - 55
    h = y - 193 + 4 * d / 30
    radius = np.hypot(d / 30, h / (14 - 3 * np.minimum(1, abs(d) / 30)))
    weight = (
        smooth((1.92 - radius) / 0.8)
        * smooth((abs(x) - 15) / 20)
        * smooth((z - 55) / 27)
    )
    # 양 측면 홍채가 꺾이지 않도록 시점별 명암 최적화에서 얻은 세로 곡률의 하한을 둔다.
    dome = 105.8 - 0.014 * (d + 13) ** 2 - 0.016 * h**2 + 0.25 * (d + 13) / 20
    rim = bell(radius - 1.1, 0, 0.18, 1) * (0.35 + 0.65 * smooth((d + 30) / 25))
    lid = rim * (3.1 + 6.8 * smooth(-h / 8))
    corner = 0.75 * smooth((d - 8) / 20)
    result = base.copy()
    result[:, 2] += weight * (dome + lid - corner - z)
    return result


INNER_FOLD_HASH = "1c82e9d788de0b649c76052843caf55632f5aa94d6cb5ecc6ecae761d74577c0"


def redistribute_ear_sections(chart, tint, skin):
    """단면 길이와 접선의 변화량으로 재표본화한다. 후보의 위치와 좌우 색 배열만 함께 변경한다."""
    distances = np.linalg.norm(np.diff(chart, axis=1), axis=2)
    if np.any(distances < 1e-8):
        raise ValueError("길이가 0인 귀 단면 모서리가 있습니다.")
    tangent = np.diff(chart, axis=1) / distances[:, :, None]
    turns = np.linalg.norm(np.diff(tangent, axis=1), axis=2)
    cost = distances + 9 * gaussian_filter(np.pad(turns, ((0, 0), (0, 1))), (1, 0.8))
    arc = np.c_[np.zeros(len(chart)), np.cumsum(cost, axis=1)]
    remap = arc.copy()
    for _ in range(24):
        remap[:, 1:-1] = (remap[:, :-2] + 2 * remap[:, 1:-1] + remap[:, 2:]) / 4
    for i in range(len(chart)):
        t = remap[i] - arc[i]
        weight = smooth((i - 1) / 12) * smooth((68 - i) / 10)
        chart[i] = CubicSpline(arc[i], chart[i])(arc[i] + weight * t)
        tint[i] = CubicSpline(arc[i], tint[i])(arc[i] + weight * t)
        mirror = skin[189 + i, RING_SIZE - 109 : RING_SIZE - 165 : -1]
        mirror[:] = CubicSpline(arc[i], mirror)(arc[i] + weight * t)


def restore_ear_outline(base, col, prior):
    """r23 외곽의 폭을 따라 r24의 접힌 구간에 정점을 더 할당한다."""
    half = RING_SIZE // 2
    v = base[1:-1].reshape(-1, RING_SIZE, 3)
    old = prior[1:-1].reshape(v.shape)
    row, c = np.indices(v.shape[:2])
    c = np.minimum(c, RING_SIZE - c)
    h = (row - 220) / 29
    r = np.hypot((c - 131) / 19, h)
    patch = v.copy()
    x, y, z = patch.transpose(2, 0, 1)
    edge = smooth((r - 0.32) / 0.7)
    patch += (old - patch) * (edge * 0.37)[:, :, None]
    w = smooth((r - 0.35) / 0.45) * smooth((1.58 - r) / 0.4) * smooth((h + 0.85) / 0.44)
    for _ in range(2):
        patch += (gaussian_filter(patch, (1.5, 1.8, 0)) - patch) * w[:, :, None] * 0.6

    chart = patch[189:259, 109:165]
    color = col.copy()
    skin = color[1:-1].reshape(v.shape)
    tint = skin[189:259, 109:165]

    redistribute_ear_sections(chart, tint, skin)
    z -= 6 * bell(z + 23, y - 248, 17, 12) * smooth((x - 100) / 16)

    def support(points):
        a, b, _ = points[:, :180].transpose(2, 0, 1)
        return np.array([np.max(a - 1.2 * (b - i) ** 2) for i in range(160, 280)])

    diff = gaussian_filter1d(support(old) - support(patch), 3)
    x += (
        np.interp(y, np.arange(160, 280), diff)
        * smooth((x - 98) / 13)
        * smooth((y - 167) / 13)
        * smooth((270 - y) / 9)
    )
    x += 1.35 * smooth((x - 111) / 17) * smooth((y - 165) / 13) * smooth((217 - y) / 23)
    tip = smooth((v[:, :, 1] - 249) / 15)
    patch += (v - patch) * tip[:, :, None]
    patch[:, half + 1 :] = patch[:, half - 1 : 0 : -1] * [-1, 1, 1]
    q = base.copy()
    q[1:-1] = patch.reshape(-1, 3)
    return q, color.clip(0, 255)


REDISTRIBUTED_HASH = "6d29b696c2684369c95d0222c0f8cee7776dd2ecf98bef3e66f1bbe1ff7e72b8"


def refine_ear_folds(base, col, rgb, views):
    """r25의 측면과 사선에서 확인한 대이륜을 세우고 귀 안쪽의 중복 투영을 제거한다."""
    if views is None or len(views) != 8 or rgb is None or rgb.shape != (8, 414, 414, 3):
        raise ValueError("정면 적층용 원화 및 카메라 8개를 확인하세요.")
    half = RING_SIZE // 2
    v = base[1:-1].reshape(-1, RING_SIZE, 3)
    row, c = np.indices(v.shape[:2])
    c = np.minimum(c, RING_SIZE - c)
    r = np.hypot((c - 131) / 19, (row - 220) / 29)
    patch = v.copy()
    x, y, z = patch.transpose(2, 0, 1)
    pix = dc.project(world(base), 1, views[1])[1:-1].reshape(v.shape)
    xx, yy = (
        pix[:, (-np.arange(RING_SIZE)) % RING_SIZE, 0],
        pix[:, (-np.arange(RING_SIZE)) % RING_SIZE, 1] - 103,
    )
    center = bell(c - 126, row - 221, 11, 13)
    xx += 6.5 * center
    yy += 1.8 * center
    side = np.stack(
        [map_coordinates(rgb[1, :, :, k], [yy, xx], order=1) for k in range(3)], 2
    ).astype(float)
    skin = col[1:-1].reshape(v.shape).copy()
    alpha = smooth((1.25 - r) / 0.35) * smooth((c - 108) / 9) * smooth((144 - c) / 10)

    relief = alpha * (
        2.5 * bell(row - 214 - 0.5 * (c - 128), 0, 3.5, 1) * bell(c - 128, 0, 8, 1)
        - 2 * bell(c - 126, row - 221, 6, 5)
    )
    x += relief * 0.68 + alpha * 2.5 * bell(c - 128, row - 218, 8, 16)
    z += relief * 0.48 + smooth((x - 101) / 24) * smooth((y - 158) / 20) * smooth(
        (280 - y) / 19
    ) * bell(z + 29, y - 214, 38, 48) * (-1.2)
    z -= 0.4 * bell(c - 132, row - 219, 7, 17)
    x += 1.5 * bell(c - 121, row - 222, 4, 5)
    x -= 2.5 * bell(c - 126, row - 224, 5, 6)
    patch += (gaussian_filter(patch, (1.5, 1.3, 0)) - patch) * alpha[:, :, None] * 0.7
    lock = smooth((v[:, :, 1] - 177) / 13) * smooth((263 - v[:, :, 1]) / 16)
    patch += (v - patch) * (1 - lock[:, :, None])
    side = gaussian_filter(side, (0.55, 0.55, 0))
    side += (
        bell(c - 129, row - 217, 14, 24)[:, :, None] * (side - [225, 151, 97]) * 0.18
    )
    # 앞 사선으로 색을 맞추고 이갑개 안쪽에는 측면을 적용한다. 반대쪽 귀에는 같은 위치의 색만 적용한다.
    alpha *= smooth((228 - side[:, :, 2]) / 32)
    alpha *= 0.88 - 0.19 * bell(c - 126, row - 222, 10, 9)
    skin += alpha[:, :, None] * (side - skin)
    skin += bell(c - 144, row - 214, 3, 21)[:, :, None] * [5, 14, 11]
    patch[:, half + 1 :] = patch[:, half - 1 : 0 : -1] * [-1, 1, 1]
    profile = np.stack(
        [map_coordinates(rgb[2, :, :, k], [y, 204 + z], order=1) for k in range(3)], 2
    )
    profile_weight = np.minimum(1, 1.20 * alpha * bell(z + 20, y - 222, 25, 16))
    skin += profile_weight[:, :, None] * (profile - skin)
    mask = alpha[:, half - 1 : 0 : -1] > 0
    skin[:, half + 1 :][mask] = skin[:, half - 1 : 0 : -1][mask]
    q = base.copy()
    q[1:-1] = patch.reshape(-1, 3)
    color = col.copy()
    color[1:-1] = skin.reshape(-1, 3)
    return q, color


EAR_FOLDS_HASH = "471ec23222b6b6bec986ec0b493ecab8e0be596f707513cde34af972cb47677a"


def fit_ear_layers(base, col, rgb, depths):
    """r26의 정면 이륜에 깊이 잔차를 적용하고 양쪽 측면의 평균 굴곡을 안쪽에 반영한다."""
    if depths is None or depths.shape != (8, 414, 414) or not np.isfinite(depths).all():
        raise ValueError("정합된 8방향 두상 깊이맵이 필요합니다.")
    half = RING_SIZE // 2
    v = base[1:-1].reshape(-1, RING_SIZE, 3)
    c = np.arange(RING_SIZE)[None, :]
    c = np.minimum(c, RING_SIZE - c)
    patch = v.copy()
    x, y, z = patch.transpose(2, 0, 1)
    gain = (
        smooth((c - 111) / 39)
        * smooth((167 - c) / 14)
        * smooth((y - 159) / 31)
        * smooth((278 - y) / 28)
    )
    front = (depths[0] + depths[0, :, ::-1]) * 119.5
    band = gaussian_filter(front, 1.2) - gaussian_filter(front, 4)
    outer = (
        smooth((x - 115) / 12)
        * smooth((147 - c) / 10)
        * smooth((y - 170) / 18)
        * smooth((265 - y) / 15)
    )
    z += outer * 1.4 * np.tanh(map_coordinates(band, [y, 206 + x], order=1) / 2)
    z -= gain * 3 * bell(y - 221, 0, 20, 1)
    depth = (depths[2] + depths[6, :, ::-1]) * 119.5
    relief = gaussian_filter(depth, 1.5) - gaussian_filter(depth, 7)
    local = map_coordinates(relief, [y, 202 + z], order=1)
    w = (
        smooth((c - 110) / 12)
        * smooth((142 - c) / 10)
        * smooth((y - 172) / 17)
        * smooth((265 - y) / 19)
    )
    x += w * (gaussian_filter(x, (3, 4)) - x + 1.05 * local)
    patch += (gaussian_filter(patch, (1.15, 0.83, 0)) - patch) * (
        smooth((c - 110) / 7)
        * smooth((161 - c) / 8)
        * smooth((y - 163) / 13)
        * smooth((274 - y) / 14)
    )[:, :, None]
    # 정면과 후면에서 드러나는 끝점과 얇은 바깥 테두리는 원래 단면을 유지한다.
    support = (
        smooth((v[:, :, 1] - 175) / 14)
        * smooth((261 - v[:, :, 1]) / 13)
        * smooth((138 - c) / 9)
    )
    patch = v + (patch - v) * support[:, :, None]
    patch[:, half + 1 :] = patch[:, half - 1 : 0 : -1] * [-1, 1, 1]
    q = base.copy()
    q[1:-1] = patch.reshape(-1, 3)
    skin = col[1:-1].reshape(v.shape).copy()
    profile = np.stack(
        [map_coordinates(rgb[2, :, :, k], [y, 204 + z], order=1) for k in range(3)], 2
    )
    alpha = (
        smooth((c - 108) / 10)
        * smooth((147 - c) / 9)
        * smooth((y - 172) / 16)
        * smooth((262 - y) / 13)
    )
    skin += alpha[:, :, None] * (profile - skin) * 0.29
    selected = alpha[:, half - 1 : 0 : -1] > 0
    skin[:, half + 1 :][selected] = skin[:, half - 1 : 0 : -1][selected]
    color = col.copy()
    color[1:-1] = skin.reshape(-1, 3)
    return q, color


EAR_LAYER_HASH = "db916cc2cfb4cb0868a1d6cac7fda36a628fb11805b6c41b0a5555f7b4459d13"


def rebuild_concha(base, col, rgb, depths):
    """측면의 폐곡선으로 귀 안쪽을 따로 만들고 r27의 이륜 안에서만 이어 붙인다."""
    if depths is None or depths.shape != (8, 414, 414) or not np.isfinite(depths).all():
        raise ValueError("정합된 8방향 두상 깊이맵이 필요합니다.")
    half = RING_SIZE // 2
    v = base[1:-1].reshape(-1, RING_SIZE, 3)
    row, c = np.indices(v.shape[:2])
    c = np.minimum(c, RING_SIZE - c)
    limit, fall = 1.0, 0.49
    a0 = (c - 129) / 18.5
    b0 = (row - 217) / 27.5
    rad = np.hypot(a0, b0)
    theta = np.arctan2(b0, a0)

    def arc(values):
        return CubicSpline(
            np.arange(13) * np.pi / 6, [*values, values[0]], bc_type="periodic"
        )(theta)

    # 측면 원화에서 왼쪽 끝부터 30도 간격으로 읽은 경계다.
    edge = arc([132, 145, 158, 181, 193, 190, 188, 193, 185, 158, 141, 131])
    low = arc([217, 241, 254, 265, 261, 241, 217, 193, 176, 169, 174, 191])
    center = 166
    t = np.minimum(rad, 1.32)
    fraction = np.sin(np.minimum(t, 1) * np.pi / 2) * (0.68 + 0.32 * np.minimum(t, 1))
    px = center + (edge - center) * fraction
    y = 218 + (low - 218) * fraction
    z = px - 201 + 16 * smooth((166 - px) / 30)
    depth = (depths[2] + depths[6, :, ::-1]) * 119.5
    detail = gaussian_filter(depth, 1) - gaussian_filter(depth, 7)
    relief = map_coordinates(detail, [y, px], order=1)
    outer = arc([142, 136, 129, 116, 104, 109, 113, 116, 117, 125, 137, 145])
    x = 124 - 8 * b0 + (outer - (124 - 8 * b0)) * fraction
    x += 0.94 * relief * smooth((0.96 - rad) / 0.28)
    x += 5 * bell(rad - 0.83, 0, 0.105, 1) - 6 * smooth((rad - 0.95) / 0.23)
    target = np.stack([x, y, z], 2)
    weight = smooth((limit - rad) / fall)

    # 정면의 얕은 굴곡을 보존하고 귀 뒷면과의 여유를 둔다.
    front = (depths[0] + depths[0, :, ::-1]) * 119.5
    bands = gaussian_filter(front, 1.5) - gaussian_filter(front, 5)
    target[:, :, 2] += (
        1
        + 6 * smooth((rad - 0.18) / 0.49)
        + 0.55 * np.tanh(map_coordinates(bands, [y, 206 + x], order=1) / 2)
    )
    patch = v + (target - v) * weight[:, :, None]
    patch += (gaussian_filter(patch, (1.9, 1.3, 0)) - patch) * (
        (0.38 + 0.62 * smooth((rad - 0.38) / 0.23)) * smooth((1.02 - rad) / 0.21)
    )[:, :, None]
    anchor = smooth((row - 193) / 11) * smooth((242 - row) / 15) * smooth((146 - c) / 9)
    patch = v + (patch - v) * anchor[:, :, None]
    patch[:, half + 1 :] = patch[:, half - 1 : 0 : -1] * [-1, 1, 1]
    q = base.copy()
    q[1:-1] = patch.reshape(-1, 3)
    color = col.copy()
    skin = color[1:-1].reshape(v.shape)
    profile = np.stack(
        [map_coordinates(rgb[2, :, :, k], [y, px + 3], order=1) for k in range(3)], 2
    )
    skin += (0.88 * anchor * smooth((limit - rad) / 0.37))[:, :, None] * (
        profile - skin
    )
    return q, color


CONCHA_HASH = "be69ad8c807b2ef379b8afadcc03f961f6aabd9e0825f082287be7b41e0d5d36"


def layer_outer_ear(base, inner, depths, masks):
    """r27 정면 외곽에 앞뒤 깊이 단면을 쌓은 뒤 r28의 귀 안쪽에 연결한다."""
    if (
        depths is None
        or depths.shape != (8, 414, 414)
        or not np.isfinite(depths).all()
        or masks is None
        or masks.shape != depths.shape
    ):
        raise ValueError("정합된 8방향 두상 깊이맵과 마스크가 필요합니다.")
    half = RING_SIZE // 2
    v = base[1:-1].reshape(-1, RING_SIZE, 3)
    row, c = np.indices(v.shape[:2])
    c = np.minimum(c, RING_SIZE - c)
    rows = np.arange(414)
    width = (413 - masks[0, :, ::-1].argmax(1) - masks[0].argmax(1)) * 0.5
    y = v[:, :, 1]
    radius = np.interp(y, rows, gaussian_filter(width, 0.9))

    def section(values):
        return PchipInterpolator(
            [108, 114, 119, 125, 130, 135, 139, 142, 145, 148, 151, 154, 157, 161, 165],
            values,
        )(c.clip(108, 165))

    plan = section(
        [-36, -31, -26, -21, -17, -14, -11, -7, -3, 0, -2, -8, -16, -26, -37]
    )
    x = radius + plan
    front = front_layers(depths[0], masks[0], y, x, 207, 239)
    rear = front_layers(depths[4], masks[4], y, x, 206, 227)

    def detail(layer):
        valid = np.isfinite(layer)

        def blur(values):
            return gaussian_filter(values, (3.3, 3))

        local = np.nan_to_num(layer) - blur(np.nan_to_num(layer)) / np.maximum(
            0.1, blur(valid.astype(float))
        )
        return np.clip(local, -5, 5) * valid

    edge = PchipInterpolator(
        [170, 180, 195, 205, 220, 235, 250, 265],
        [-33, -46, -61, -63, -60, -51, -40, -19],
    )(y.clip(170, 265))
    z = edge + section([68, 62, 55, 43, 32, 21, 17, 18, 17, 12, 5, 1, 0, 4, 12])
    z += (
        detail(front) * smooth((148 - c) / 6) * 0.7
        - detail(rear) * smooth((c - 151) / 5) * 0.6
    )
    target = np.stack([x, y, z], 2)
    w = (
        smooth((c - 111) / 15)
        * smooth((165 - c) / 12)
        * smooth((row - 185) / 22)
        * smooth((250 - row) / 20)
    )
    patch = v + (target - v) * w[:, :, None]
    patch += (gaussian_filter(patch, (2.7, 1.2, 0)) - patch) * w[:, :, None]

    iv = inner[1:-1].reshape(v.shape)
    layer = smooth((c - 125) / 19) * smooth((164 - c) / 8) * 0.77
    patch = iv + (patch - iv) * layer[:, :, None]
    patch += (gaussian_filter(patch, (3.2, 1.5, 0)) - patch) * (
        smooth((c - 135) / 10)
        * smooth((166 - c) / 10)
        * smooth((row - 176) / 16)
        * smooth((258 - row) / 17)
        * 0.66
    )[:, :, None]
    rear_weight = (
        smooth((c - 146) / 8)
        * smooth((168 - c) / 7)
        * smooth((row - 176) / 16)
        * smooth((261 - row) / 15)
    )
    for _ in range(3):
        patch += (
            (gaussian_filter(patch, (3.5, 1.7, 0)) - patch)
            * rear_weight[:, :, None]
            * 0.67
        )
    xx, yy, zz = patch.transpose(2, 0, 1)

    def envelope(points):
        ax, ay, _ = points[:, 110:165].transpose(2, 0, 1)
        return np.array([np.max(ax - 0.8 * (ay - i) ** 2) for i in range(160, 280)])

    diff = gaussian_filter(envelope(v) - envelope(patch), 2.8)
    outer = (
        smooth((xx - 104) / 14)
        * smooth((c - 113) / 15)
        * smooth((167 - c) / 10)
        * smooth((yy - 161) / 14)
        * smooth((275 - yy) / 14)
    )
    xx += np.interp(yy, np.arange(160, 280), diff) * outer
    zz -= outer * 9 * bell(yy - 187, 0, 17, 1)
    # 위쪽과 귓불 뒤쪽의 얇아진 구간에 두께를 돌려준다.
    back = (
        smooth((c - 144) / 7)
        * smooth((165 - c) / 8)
        * smooth((row - 175) / 14)
        * smooth((260 - row) / 12)
    )
    zz -= back * (
        9 * bell(row - 188, c - 150, 13, 8) + 5 * bell(row - 249, c - 150, 11, 9)
    )
    for _ in range(3):
        zz += back * (gaussian_filter(zz, (4.5, 2)) - zz) * 0.65

    # 접합 평활화로 잃은 앞뒤의 넓은 굴곡을 최종 단면의 같은 위치에서 다시 읽는다.
    def relief_at_surface(slot, center, scale):
        field = front_layers(depths[slot], masks[slot], yy, xx, center, scale)
        valid = np.isfinite(field)
        data = np.nan_to_num(field)

        def filtered(sigma):
            return gaussian_filter(data, sigma) / np.maximum(
                0.01, gaussian_filter(valid.astype(float), sigma)
            )

        return 4 * np.tanh((filtered(1.35) - filtered(8)) / 4)

    front_relief = relief_at_surface(0, 207, 239)
    back_relief = relief_at_surface(4, 206, 227)
    region = (
        smooth((row - 181) / 17)
        * smooth((255 - row) / 17)
        * smooth((c - 113) / 9)
        * smooth((165 - c) / 9)
    )
    side = smooth((154 - c) / 12)
    zz += region * (side * front_relief - (1 - side) * back_relief) * 0.85
    patch[:, half + 1 :] = patch[:, half - 1 : 0 : -1] * [-1, 1, 1]
    q = base.copy()
    q[1:-1] = patch.reshape(-1, 3)
    return q


REAR_EAR_HASH = "f55a04d294cb63d592310ee3c86dace51233a8408f012ed8591e21443b7391fc"


def register_ear_folds(base, col, rgb, faces, views):
    """r30의 귀에만 다중 시점 보정을 적용하고 상하 위치와 바깥 가장자리 폭을 보존한다."""
    m = head_flow.view_equations(base, col, faces, views, rgb)
    half = RING_SIZE // 2
    v = base[1:-1].reshape(-1, RING_SIZE, 3)
    row, c = np.indices(v.shape[:2])
    c = np.minimum(c, RING_SIZE - c)
    patch = v.copy()
    d = head_flow.spatial_displacement(base, m)
    ear = (
        smooth((c - 103) / 14)
        * smooth((174 - c) / 13)
        * smooth((row - 168) / 26)
        * smooth((267 - row) / 25)
    )
    patch += d * ear[:, :, None] * [0.35, 0.36, 0.67]
    x, y, z = patch.transpose(2, 0, 1)
    inner = (
        smooth((c - 109) / 12)
        * smooth((145 - c) / 10)
        * smooth((row - 188) / 13)
        * smooth((245 - row) / 13)
    )

    # 이갑개 안쪽과 대이륜의 높이를 분리한다.
    x += inner * (
        1.2 * bell(c - 128, row - 211, 4, 4) - 3 * bell(c - 124, row - 220, 4.5, 6)
    )
    z -= 3 * inner * bell(c - 131, row - 214, 8, 17)
    # 원화의 사선 연골 경계에 맞춘다.
    crease = bell(row - 212 - 0.50 * (c - 126), 0, 1.9, 1) * bell(c - 125, 0, 4, 1)
    x -= 1.1 * crease
    z -= 1.1 * crease
    crown = bell(row - 202, c - 141, 6.8, 6)
    z += crown * 1.8
    patch += (gaussian_filter(patch, (2, 1.5, 0)) - patch) * (
        ear * (0.28 + 0.32 * smooth((c - 133) / 8))
    )[:, :, None]
    spread = (
        smooth((x - 108) / 29)
        * smooth((c - 111) / 28)
        * smooth((176 - c) / 13)
        * smooth((row - 168) / 19)
        * smooth((267 - row) / 19)
    )
    z -= spread * 3 * bell(y - 211, 0, 29, 1)
    patch[:, :, 1] = v[:, :, 1]
    patch[:, :, 0] += (v[:, :, 0] - x) * smooth((c - 138) / 8)
    keep = smooth((row - 186) / 17) * smooth((243 - row) / 16)
    keep *= smooth((v[:, :, 1] - 181) / 12) * smooth((255 - v[:, :, 1]) / 14)
    patch = v + (patch - v) * keep[:, :, None]
    patch[:, half + 1 :] = patch[:, half - 1 : 0 : -1] * [-1, 1, 1]
    q = base.copy()
    q[1:-1] = patch.reshape(-1, 3)
    color = col.copy()
    skin = color[1:-1].reshape(v.shape)
    tx = 202 + z + spread * 1 * bell(y - 211, 0, 29, 1) - 4 * smooth((c - 127) / 12)
    ty = y + 1.5
    profile = np.stack(
        [map_coordinates(rgb[2, :, :, k], [ty, tx], order=1) for k in range(3)], 2
    )
    paint = inner * 0.72 * smooth((row - 198) / 10)
    skin += paint[:, :, None] * (profile - skin)
    skin += bell(c - 126, row - 208, 6, 2.5)[:, :, None] * [8, 12, 10]
    skin -= bell(c - 119, row - 220, 2.3, 4.6)[:, :, None] * [17, 20, 12]
    return q, color


REGISTERED_FOLDS_HASH = (
    "ab1447297612641a6c0aafacd36427501b14bf3b7401cfd67434a78c994c87e6"
)
# r27.1 양쪽 측면과 앞 사선의 정합 카메라에서 찾은 r31 전용 계수다.
PROFILE_DOME_PARAMETERS = (
    107.11531159024689,
    0.011077578478948821,
    0.027236524796018163,
    17.749653990991927,
    1.164100886327735,
    6.632705974440238,
    2.967723923918216,
    5.73851858531998,
    3.9552734496045225,
)


def fit_profile_dome(points):
    """정면 좌표와 정점색을 유지하고, 측면에서 홍채가 가려지는 부분의 깊이만 바꾼다."""
    center, curvature_x, curvature_y, offset, tilt, depth, lower, upper, angle = (
        PROFILE_DOME_PARAMETERS
    )
    x, y, z = points.T
    d = abs(x) - 55
    h = y - 193 + angle * d / 30
    radius = np.hypot(d / 30, h / (14 - 3 * np.minimum(1, abs(d) / 30)))
    weight = (
        smooth((1.68 - radius) / 0.6)
        * smooth((abs(x) - 15) / 18)
        * smooth((z - 55) / 27)
        * smooth((47 - d) / 14)
    )
    dome = (
        center
        - curvature_x * (d + offset) ** 2
        - curvature_y * (h + tilt) ** 2
        - depth * smooth((d - 11) / 16)
    )
    edge = (
        bell(radius - 1.09, 0, 0.19, 1)
        * (0.25 + 0.75 * smooth((d + 29) / 24))
        * (lower + upper * smooth(-h / 8))
    )
    # 눈꼬리와 안와로 넘어갈 때 기존 곡률로 서서히 복귀한다.
    socket = np.hypot(d / 30, (y - 193 + 4 * d / 30) / 14)
    weight *= (1 - 0.49 * smooth((d - 13) / 13)) * (
        1 - 0.65 * smooth((socket - 1.02) / 0.37)
    )
    result = points.copy()
    result[:, 2] += weight * (dome + edge - z)
    return result


def draft(source, rgb, *, depths=None, front=None, views=None, masks=None, prior=None):
    """수동 조형 구역의 인덱스가 달라진 리비전은 편집하지 않는다."""
    source_hash = hashlib.sha256(source).hexdigest()
    if source_hash not in (
        BASE_HASH,
        FOLDED_HASH,
        ROLLED_HASH,
        ANTIHELIX_HASH,
        NECK_HASH,
        RIM_HASH,
        VISIBLE_RIM_HASH,
        BLENDED_LOBE_HASH,
        OPEN_CONCHA_HASH,
        WIDE_CONCHA_HASH,
        PROFILE_HASH,
        VISIBLE_EYE_HASH,
        INNER_FOLD_HASH,
        REDISTRIBUTED_HASH,
        EAR_FOLDS_HASH,
        EAR_LAYER_HASH,
        CONCHA_HASH,
        REAR_EAR_HASH,
        REGISTERED_FOLDS_HASH,
        HELIX_HASH,
        TRACE_HASH,
        LIP_PROFILE_HASH,
        LIP_SEAM_HASH,
        *SCULPT_BY_HASH,
    ):
        raise ValueError("정면 적층 r1~r43의 정점 순서와 일치하지 않습니다.")
    glb = service.parse_binary_model(source)
    _, part, p, faces, _ = surface.read_part(glb, 0)
    base = (p - dc.camera.CAMERA_PIVOT_POINT) * [1550, -1550, 1550] + [0, 207, 0]
    original = glb.read_accessor_values(
        part["attributes"][appearance.VERTEX_COLOR_FIELD]
    )
    linear = original
    if source_hash == REGISTERED_FOLDS_HASH:
        q = fit_profile_dome(base)
    elif source_hash == REAR_EAR_HASH:
        q, colors = register_ear_folds(
            base, original ** (1 / 2.2) * 255, rgb, faces, views
        )
        colors += 0.42 * (blend_ear_views(q, colors, faces, views, rgb, masks) - colors)
        linear = (colors.clip(0, 255) / 255) ** 2.2
    elif source_hash == CONCHA_HASH:
        if prior is None or hashlib.sha256(prior).hexdigest() != EAR_LAYER_HASH:
            raise ValueError("귀 단면 복원에는 r27이 필요합니다.")
        _, _, points, _, _ = surface.read_part(service.parse_binary_model(prior), 0)
        previous = (points - dc.camera.CAMERA_PIVOT_POINT) * [1550, -1550, 1550] + [
            0,
            207,
            0,
        ]
        q = layer_outer_ear(previous, base, depths, masks)
        colors = paint_rear_shell(
            q, original ** (1 / 2.2) * 255, faces, views, rgb, masks
        )
        colors = blend_ear_views(q, colors, faces, views, rgb, masks)
        # 여러 시점의 색을 평균하면서 약해진 귓구멍과 이륜의 명암을 분리한다.
        skin = colors[1:-1].reshape(-1, RING_SIZE, 3)
        row, c = np.indices(skin.shape[:2])
        c = np.minimum(c, RING_SIZE - c)
        inside = np.hypot((row - 217) / 24, (c - 129) / 16)
        shade = smooth((1.03 - inside) / 0.4)
        skin += shade[:, :, None] * np.clip((skin - [236, 161, 99]) * 0.23, -40, 15)
        crest = (
            bell(c - 145, 0, 4, 1) * smooth((row - 184) / 14) * smooth((252 - row) / 13)
        )
        skin += crest[:, :, None] * [8, 13, 10]
        linear = (colors.clip(0, 255) / 255) ** 2.2
    elif source_hash == EAR_LAYER_HASH:
        q, colors = rebuild_concha(base, original ** (1 / 2.2) * 255, rgb, depths)
        colors = blend_ear_views(q, colors, faces, views, rgb, masks)
        linear = (colors.clip(0, 255) / 255) ** 2.2
    elif source_hash == EAR_FOLDS_HASH:
        q, colors = fit_ear_layers(base, original ** (1 / 2.2) * 255, rgb, depths)
        linear = (colors.clip(0, 255) / 255) ** 2.2
    elif source_hash == REDISTRIBUTED_HASH:
        q, colors = refine_ear_folds(base, original ** (1 / 2.2) * 255, rgb, views)
        linear = (colors.clip(0, 255) / 255) ** 2.2
    elif source_hash == INNER_FOLD_HASH:
        if prior is None or hashlib.sha256(prior).hexdigest() != ROUNDED_HELIX_HASH:
            raise ValueError("귀 외곽 복원에는 r23이 필요합니다.")
        _, _, points, _, _ = surface.read_part(service.parse_binary_model(prior), 0)
        previous = (points - dc.camera.CAMERA_PIVOT_POINT) * [1550, -1550, 1550] + [
            0,
            207,
            0,
        ]
        q, colors = restore_ear_outline(base, original ** (1 / 2.2) * 255, previous)
        linear = (colors / 255) ** 2.2
    elif source_hash == VISIBLE_EYE_HASH:
        q = fit_eye_dome(base)
    elif source_hash == PROFILE_HASH:
        q = curve_visible_eye(base)
    elif source_hash == WIDE_CONCHA_HASH:
        q = profile_fit(base, faces, views, masks)
        q, colors = round_rim_section(q, original ** (1 / 2.2) * 255)
        linear = (colors.clip(0, 255) / 255) ** 2.2
    elif source_hash == OPEN_CONCHA_HASH:
        if prior is None or hashlib.sha256(prior).hexdigest() != BLENDED_LOBE_HASH:
            raise ValueError("귀 상하단 복원에는 원본 r15가 필요합니다.")
        _, _, previous, _, _ = surface.read_part(service.parse_binary_model(prior), 0)
        original_points = (previous - dc.camera.CAMERA_PIVOT_POINT) * [
            1550,
            -1550,
            1550,
        ] + [0, 207, 0]
        q = preserve_ear_ends(base, original_points)
    elif source_hash == BLENDED_LOBE_HASH:
        q = open_concha(base)
    elif source_hash == VISIBLE_RIM_HASH:
        q = blend_lobe(base)
        colors = paint_rear_shell(
            q, original ** (1 / 2.2) * 255, faces, views, rgb, masks
        )
        linear = (colors.clip(0, 255) / 255) ** 2.2
    elif source_hash == RIM_HASH:
        q = base + ear_depth_basis(base) @ RIM_DEPTH_WEIGHTS
    elif source_hash == NECK_HASH:
        q = shape_orbit(base)
    elif source_hash == ANTIHELIX_HASH:
        q, colors = rebuild_shell(base, original ** (1 / 2.2) * 255, rgb)
        linear = (colors.clip(0, 255) / 255) ** 2.2
    elif source_hash == HELIX_HASH:
        q = trace_ear_layers(base, faces, depths, masks, views)
        colors = blend_ear_views(
            q, original ** (1 / 2.2) * 255, faces, views, rgb, masks
        )
        linear = (colors.clip(0, 255) / 255) ** 2.2
    elif source_hash == TRACE_HASH:
        q, colors = trace_concha(base, original ** (1 / 2.2) * 255, rgb, views)
        linear = (colors.clip(0, 255) / 255) ** 2.2
    elif source_hash == LIP_PROFILE_HASH:
        q, colors = fold_lip_seam(base, original ** (1 / 2.2) * 255, rgb)
        linear = (colors.clip(0, 255) / 255) ** 2.2
    elif source_hash == LIP_SEAM_HASH:
        q, colors = refine_portrait(
            base, original ** (1 / 2.2) * 255, rgb, faces, views, masks
        )
        linear = (colors.clip(0, 255) / 255) ** 2.2
    elif source_hash in SCULPT_BY_HASH:
        sculpt = SCULPT_BY_HASH[source_hash]
        q, colors = sculpt(base, original ** (1 / 2.2) * 255)
        if source_hash == LID_HASH:
            colors = blend_ear_views(q, colors, faces, views, rgb, masks)
        linear = (colors.clip(0, 255) / 255) ** 2.2
    elif source_hash == ROLLED_HASH:
        q = align_front_rim(base, front)
    elif source_hash == FOLDED_HASH:
        q = roll_rim(base)
    else:
        q = fold_ears(base)
        linear = (paint_ears(original, q, rgb).clip(0, 255) / 255) ** 2.2
    delta = world(q) - p
    selected = np.flatnonzero(
        (np.linalg.norm(delta, axis=1) > 1e-9)
        | (np.linalg.norm(linear - original, axis=1) > 1e-5)
    )
    edit = {
        "part": 0,
        "operation": surface.DISPLACE,
        "indices": selected.tolist(),
        "offsets": delta[selected].round(9).tolist(),
        surface.LINEAR_COLORS: linear[selected].round(7).tolist(),
    }
    if source_hash in (
        REGISTERED_FOLDS_HASH,
        NECK_HASH,
        RIM_HASH,
        BLENDED_LOBE_HASH,
        OPEN_CONCHA_HASH,
        PROFILE_HASH,
        VISIBLE_EYE_HASH,
        BROW_R43_HASH,
    ):
        del edit[surface.LINEAR_COLORS]
    return {"sourceHash": source_hash, "edits": [edit]}


def concha_visibility(base, faces, views):
    """r27.1 정면 적층 좌표 전용이다. 가시 면적은 형상 일치율과 별도로 해석한다."""
    if len(views) != 8 or len(base) != 328 * RING_SIZE + 2:
        raise ValueError("정면 적층 두상과 8개 시점이 필요합니다.")
    row, col = np.indices((328, RING_SIZE))
    col = np.minimum(col, RING_SIZE - col)
    radius = np.hypot((col - 131) / 19, (row - 220) / 29)
    region = (col >= 115) & (col <= 136) & (radius < 0.76)
    vertices = np.r_[False, region.ravel(), False]
    selected = vertices[faces].sum(axis=1) >= 2
    points = world(base)
    result = []
    for slot, view in enumerate(views):
        pixels = dc.project(points, slot, view)
        hit, _ = appearance.visible_triangle_samples(pixels, faces)
        visible = (hit >= 0) & selected[hit]
        # 414px 검수 창의 상단 여백은 103px이다. 정면은 양쪽 귀의 평균을 낸다.
        middle = visible[103 + 210 : 103 + 230]
        width = middle.sum(axis=1).mean() / (2 if slot == 0 else 1)
        result.append(
            {"slot": slot, "areaPx": int(visible.sum()), "middleWidthPx": float(width)}
        )
    return result


PINNA_ANGLE_WINDOWS = {
    "helix": (203, 233, 139, 154),
    "lobule": (234, 247, 119, 147),
}


def ear_section_angles(points, faces):
    """정면 적층 메시의 좌우 단면에서 안쪽 이웃과 이루는 정점 법선 각도를 도 단위로 집계한다."""
    if len(points) != 328 * RING_SIZE + 2:
        raise ValueError("정면 적층 두상의 정점 배열을 확인하세요.")
    normals = modeling.calculate_vertex_normals(points, faces)
    chart = normals[1:-1].reshape(-1, RING_SIZE, 3)
    result = {}
    for name, (top, bottom, first, last) in PINNA_ANGLE_WINDOWS.items():
        indices = np.arange(first, last + 1)
        indices = np.concatenate((indices, -indices))
        current = chart[top : bottom + 1, indices]
        neighbor = chart[top : bottom + 1, indices - np.sign(indices)]
        cosine = (current * neighbor).sum(axis=2)
        angles = np.degrees(np.arccos(cosine.clip(-1, 1)))
        result[name] = {
            "median": float(np.median(angles)),
            "p95": float(np.percentile(angles, 95)),
            "max": float(np.max(angles)),
        }
    return result
