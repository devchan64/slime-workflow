"""r44 전용 독립 안구 실험. 외부에서 받은 두상에 임의 적용하지 않는다."""

import hashlib

import numpy as np
from scipy.interpolate import LinearNDInterpolator
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import ConvexHull

from . import appearance, modeling, service, surface
from .mannequin_head import bell, dc, smooth, world

BASE_HASH = "12ecbd16a637c67ee9b6aaa79fb58a8268ca6381732716f1248c1fbf1408c401"
PART_NAMES = ("Head", "EyePositiveX", "EyeNegativeX")

EYE_CENTER = np.array([41.0, 192.0, 67.25])
EYE_RADIUS = 39.5


def lid_coordinates(points):
    """안와 절개와 눈꺼풀 채색에 동일한 정면 경계를 적용한다."""
    x, y, z = points.T
    u = (abs(x) - 57) / 27
    h = y - 193 + 4.3 * u
    return u, h, np.where(z > 60, 1 - abs(u) ** 1.6 - (h / 12.25) ** 2, -1)


def shell(base, col, f):
    """눈꺼풀 구멍 둘레에서 구면을 따라 뒤쪽까지 연장해 안와를 닫는다."""
    q = base.copy()
    colors = col.copy()
    x, y, z = q.T
    D = np.sqrt((abs(x) - EYE_CENTER[0]) ** 2 + (y - EYE_CENTER[1]) ** 2)
    _, _, edge = lid_coordinates(base)
    front = (z > 55) & (D < 45)
    target = EYE_CENTER[2] + np.sqrt(np.maximum(0, (EYE_RADIUS + 1.4) ** 2 - D**2))
    z[front] += np.logaddexp(0, (target[front] - z[front]) * 1.6) / 1.6
    keep = (edge[f] <= 0).all(1)
    faces = f[keep]
    edges = np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
    _, index, n = np.unique(
        np.sort(edges, axis=1), axis=0, return_index=True, return_counts=True
    )
    border = edges[index[n == 1]]
    for sign in [-1, 1]:
        center = EYE_CENTER * [sign, 1, 1]
        rim = border[q[border[:, 0], 0] * sign > 0]
        ring = np.unique(rim)
        links = dict(rim.tolist())
        order = [ring[0]]
        for _ in range(len(ring) - 1):
            order.append(links[order[-1]])
        if len(set(order)) != len(ring):
            raise ValueError("눈꺼풀 경계가 닫혀 있지 않습니다.")
        q[order] = gaussian_filter1d(q[order], 1.6, axis=0, mode="wrap")
        pos = q[ring] - center
        unit = pos / np.linalg.norm(pos, axis=1)[:, None]
        axis = unit.mean(0)
        axis /= np.linalg.norm(axis)
        tangent = unit - (unit @ axis)[:, None] * axis
        tangent /= np.linalg.norm(tangent, axis=1)[:, None]
        angles = np.arccos(unit @ axis)
        vec = np.cross(axis, tangent[0])
        angle = np.unwrap(
            np.arctan2(tangent @ vec, tangent @ tangent[0])[
                np.searchsorted(ring, order)
            ]
        )
        if np.any(np.diff(angle) <= 0):
            raise ValueError("안와 경계 방향이 바뀝니다.")
        ids = np.arange(len(ring)) + len(q)
        top = ring
        for t in np.linspace(0, 1, 38, endpoint=False):
            a = angles * (1 - t) + np.pi * t
            layer = center + (EYE_RADIUS + 0.75) * (
                np.cos(a)[:, None] * axis + np.sin(a)[:, None] * tangent
            )
            q = np.vstack([q, layer])
            colors = np.vstack([colors, np.tile([142, 83, 48], (len(layer), 1))])
            ii, jj = np.searchsorted(ring, rim).T
            if sign > 0:
                faces = np.vstack(
                    [
                        faces,
                        np.c_[top[jj], top[ii], ids[ii]],
                        np.c_[top[jj], ids[ii], ids[jj]],
                    ]
                )
            else:
                faces = np.vstack(
                    [
                        faces,
                        np.c_[top[jj], top[ii], ids[jj]],
                        np.c_[top[ii], ids[ii], ids[jj]],
                    ]
                )
            top = ids
            ids = ids + len(ring)
        faces = np.vstack([faces, np.c_[top[jj], top[ii], np.full(len(ii), len(q))]])
        q = np.vstack([q, center - (EYE_RADIUS + 0.75) * axis])
        colors = np.vstack([colors, [142, 83, 48]])
    used, remap = np.unique(faces, return_inverse=True)
    return q[used], remap.reshape(-1, 3), colors[used]


def globe(sign):
    n = 26000
    t = np.arange(n)
    z = 1 - 2 * (t + 0.5) / n
    phi = t * np.pi * (3 - np.sqrt(5))
    s = np.sqrt(1 - z * z)
    pts = np.c_[s * np.sin(phi), s * np.cos(phi), z]
    faces = ConvexHull(pts).simplices.copy()
    a, b, c = pts[faces].transpose(1, 0, 2)
    flip = (np.cross(b - a, c - a) * a).sum(1) * sign > 0
    faces[flip] = faces[flip, ::-1]
    q = EYE_CENTER + pts * EYE_RADIUS
    x, y, z = q.T
    d = np.hypot(x - 54.5, y - 192)
    white = (
        np.array([249, 221, 195])
        - np.clip((192 - y) * 3.7, 0, 47)[:, None]
        - 35 * smooth((abs(x - 55) - 19) / 9)[:, None]
    )
    iris = np.array([144, 70, 14]) + np.tanh((y - 194) / 6)[:, None] * [55, 40, 9]
    iris -= bell(d - 14, 0, 1.5, 1)[:, None] * [81, 41, 12]
    iris += (np.array([42, 17, 4]) - iris) * smooth((6.3 - d) / 1.5)[:, None]
    iris += (255 - iris) * bell(x - 52, y - 186, 2.2, 2.1)[:, None]
    colors = (
        white
        + (iris - white)
        * smooth((16.1 - d) / 1.6)[:, None]
        * smooth((z - 80) / 10)[:, None]
    )
    return q * [sign, 1, 1], faces, colors


def assemble(parts):
    q = []
    faces = []
    colors = []
    offset = 0
    for points, tris, tint in parts:
        q.append(points)
        faces.append(tris + offset)
        colors.append(tint)
        offset += len(points)
    return np.vstack(q), np.vstack(faces), np.vstack(colors)


def transfer_globe(points, colors, base, col):
    """정면의 한쪽 눈에서 채취한 색을 양쪽 안구 전면에 대칭으로 옮긴다."""
    x, y, z = base.T
    inside = (z > 65) & (x > 25) & (x < 85) & (y > 171) & (y < 215)
    source = LinearNDInterpolator(base[inside, :2], col[inside])
    u, v, w = points.T
    query = np.c_[np.abs(u) - 0.85, v - 0.25]
    sample = source(query)
    radius = np.hypot(abs(u) - 54.5, v - 192)
    iris = smooth((15.3 - radius) / 2)
    white = smooth((np.nan_to_num(sample[:, 1]) - 151) / 58) * smooth((abs(u) - 32) / 7)
    gate = (
        smooth((w - 76) / 15)
        * smooth((v - 180) / 7)
        * smooth((206 - v) / 5)
        * np.maximum(iris, white)
    )
    transfer = colors + gate[:, None] * (np.nan_to_num(sample) - colors) * 0.98
    transfer[~np.isfinite(sample).all(1)] = colors[~np.isfinite(sample).all(1)]
    return transfer.clip(0, 255)


def lid_color(q, col):
    colors = col.copy()
    z = q[:, 2]
    u, h, edge = lid_coordinates(q)
    gate = (
        smooth((z - 65) / 18)
        * smooth((edge + 0.78) / 0.59)
        * smooth((1.14 - abs(u)) / 0.12)
    )
    lash = smooth((-h - 1) / 5)
    tint = np.array([238, 178, 135]) + lash[:, None] * [-194, -158, -126]
    colors += (
        gate[:, None]
        * (tint - col)
        * (0.94 - 0.55 * smooth((abs(u) - 0.7) / 0.32))[:, None]
    )
    return colors


def split_eyes(raw, *, transfer_paint=False):
    """원본은 유지하고 각 안구의 중심을 자체 회전축으로 설정한 GLB를 반환한다."""
    if hashlib.sha256(raw).hexdigest() != BASE_HASH:
        raise ValueError("두상 r44 전용 원본을 확인하세요.")
    model = service.parse_binary_model(raw)
    _, primitive, p, f, _ = surface.read_part(model, 0)
    base = (p - dc.camera.CAMERA_PIVOT_POINT) * [1550, -1550, 1550] + [0, 207, 0]
    col = (
        model.read_accessor_values(
            primitive["attributes"][appearance.VERTEX_COLOR_FIELD]
        )
        ** (1 / 2.2)
        * 255
    )
    out = service.StudioBinaryModel()
    for name, sign in zip(PART_NAMES, (0, 1, -1), strict=True):
        q, faces, tint = globe(sign) if sign else shell(base, col, f)
        if transfer_paint:
            tint = transfer_globe(q, tint, base, col) if sign else lid_color(q, tint)
        pivot = world(EYE_CENTER * [sign, 1, 1]) if sign else np.zeros(3)
        idx = modeling.append_mesh_geometry(
            out, name, world(q) - pivot, faces, [1, 1, 1, 1]
        )
        out.document["nodes"][idx]["translation"] = pivot.tolist()
        out.meshes[-1]["primitives"][0]["attributes"][appearance.VERTEX_COLOR_FIELD] = (
            out.append_accessor_values(
                (tint.clip(0, 255) / 255) ** 2.2, modeling.GLB_VECTOR_FORMAT
            )
        )
    return out.serialize_binary_model()


def rotation_clearance(head, faces, globe_points, pivot):
    """안구 중심이 고정된 회전에서 안와까지 남는 거리의 하한을 모델 단위로 반환한다."""
    radius = np.linalg.norm(globe_points - pivot, axis=1).max()
    a, b, c = (head[faces] - pivot).transpose(1, 0, 2)
    normal = np.cross(b - a, c - a)
    length = np.linalg.norm(normal, axis=1)
    if not np.isfinite(length).all() or np.any(length == 0) or not np.isfinite(radius):
        raise ValueError("안와의 퇴화 면과 안구 좌표를 확인하세요.")
    normal /= length[:, None]

    def dot(x, y):
        return np.einsum("ij,ij->i", x, y)

    # 수선의 발이 삼각형 밖이면 세 선분 중 가장 가까운 점을 사용한다.
    inside = np.ones(len(a), bool)
    nearest = np.full(len(a), np.inf)
    for start, end in [(a, b), (b, c), (c, a)]:
        edge = end - start
        inside &= dot(np.cross(edge, -start), normal) >= 0
        param = (-dot(start, edge) / dot(edge, edge)).clip(0, 1)
        nearest = np.minimum(
            nearest, np.linalg.norm(start + edge * param[:, None], axis=1)
        )
    nearest[inside] = np.abs(dot(normal, a)[inside])
    return float(nearest.min() - radius)


def render_eye_details(pts, faces, colors, views, scale=4):
    """원본 정점의 투영 좌표를 확대해 눈 주위만 다시 래스터화한다. 출력은 RGB다."""
    if scale not in (1, 2, 3, 4) or len(views) != 8:
        raise ValueError("1~4배 확대와 8개의 정합 카메라가 필요합니다.")
    normals = modeling.calculate_vertex_normals(pts, faces)
    rows = []
    for i, x in [(0, 112), (1, 160), (2, 243), (6, 64), (7, 145)]:
        pix = dc.project(pts, i, views[i])
        pix[:, :2] = (pix[:, :2] - [x, 268] + 0.5) * scale - 0.5
        bounds = pix[faces, :2]
        visible = (
            (bounds.max(1) >= 0) & (bounds.min(1) < [90 * scale, 55 * scale])
        ).all(1)
        tris = faces[visible]
        if not len(tris):
            raise ValueError("검사 영역에 메시가 없습니다.")
        hit, bary = appearance.visible_triangle_samples(pix, tris)
        sl = np.s_[: 55 * scale, : 90 * scale]

        def sample(values, tris=tris, hit=hit, sl=sl, bary=bary):
            return (values[tris[hit[sl]]] * bary[sl][..., None]).sum(2)

        axes = dc.project(np.eye(3), i, views[i]) - dc.project(
            np.zeros((3, 3)), i, views[i]
        )
        light = (
            sample(normals)
            @ (axes / np.linalg.norm(axes, axis=0))
            @ [-0.32, -0.5, 0.80]
        )
        image = sample(colors) * np.clip(0.89 + 0.15 * light, 0.58, 1.04)[:, :, None]
        image[hit[sl] < 0] = 255
        rows.append(image.clip(0, 255).astype(np.uint8))
    return np.vstack(rows)
