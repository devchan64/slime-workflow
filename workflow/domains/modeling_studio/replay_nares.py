"""r27.53의 양쪽 비공을 절개하고 원래 표면 조각을 안쪽 끝으로 옮겨 연결한다."""

import hashlib
import json

import numpy as np
from scipy.spatial import cKDTree

from . import (
    dentition,
    depth_contours,
    display_glb,
    geometry,
    head_sheet,
    surface,
    trial_review,
    work_review,
)

SOURCE = "replay-nose-r27.53"
DIGEST = "ffd0a6c96cf2ba1625a0bffd40dbd8a485abbf6597c663f0ae27d428475e3399"
# 이 해시에서만 유효한 오른쪽 피부 격자. 왼쪽은 대응 좌표로 찾는다.
GRID = 117639 + 480 * np.arange(3)[:, None] + np.arange(7)
# 입구에서 내부로 이동한 비율과 각 단면의 폭 비율
LAYERS = ((0.045, 0.90), (0.14, 0.85), (0.35, 0.80), (0.65, 0.67), (1.0, 0.48))
AXIS_MM = np.array([0.0, 2.8, -3.6])


def cut(points, faces, *, patch_grid=None):
    """피부 경계의 정점 번호를 보존하고 새 내벽의 속성 복사용 인덱스를 돌려준다."""
    selected = GRID if patch_grid is None else np.asarray(patch_grid)
    if (
        selected.shape != (3, 7)
        or not np.issubdtype(selected.dtype, np.integer)
        or selected.min() < 0
        or selected.max() >= len(points)
        or np.unique(selected).size != 21
    ):
        raise ValueError("비공 절개에는 서로 다른 3×7개 피부 정점이 필요합니다.")
    distances, opposite = cKDTree(points).query(points[selected] * [-1, 1, 1])
    if distances.max() > 1e-6:
        raise ValueError("대칭 비공 위치를 찾지 못했습니다.")
    result = points.copy()
    triangles = faces.copy()
    copies = []
    layers = []
    caps = []
    for grid in (selected, opposite):
        patch = np.isin(faces, grid).all(axis=1)
        if patch.sum() != 24:
            raise ValueError("비공 절개 영역의 면 구성이 다릅니다.")
        ring = np.r_[grid[:, 0], grid[-1, 1:], grid[-2::-1, -1], grid[0, -2:0:-1]]
        inner = grid[1, 1:-1]
        center = points[grid].mean(axis=(0, 1))
        # 16개 경계점을 타원으로 재배치한다. 세로 중심은 안쪽에서 낮아진다.
        angle = np.arange(len(ring)) * 2 * np.pi / len(ring)
        radial = -np.cos(angle - np.pi / 8)
        across = -np.sin(angle - np.pi / 8)
        u = 3 + 2.86 * radial
        rim = np.column_stack(
            [np.interp(u, np.arange(7), points[grid[1], i]) for i in range(3)]
        )
        rim[:, 1] += 0.001 * (0.79 * across + 0.21 - 0.60 * radial**2 + 0.13 * radial)
        rim[:, 2] += 0.001 * (0.66 * across + 0.16)
        result[ring] = rim
        previous = ring
        for distance, scale in LAYERS:
            start = len(result)
            current = np.arange(start, start + len(ring))
            layer = center + scale * (rim - center) + 0.001 * distance * AXIS_MM
            result = np.vstack([result, layer])
            copies.extend(ring)
            layers.extend([distance] * len(ring))
            left = np.roll(previous, -1)
            right = np.roll(current, -1)
            strip = np.vstack(
                [np.c_[previous, left, right], np.c_[previous, right, current]]
            )
            if grid is opposite:
                strip = strip[:, ::-1]
            triangles = np.vstack([triangles, strip])
            previous = current
        # 내부 끝면은 원래 피부의 삼각형 연결을 유지한다.
        result[inner] = (
            center + scale * (points[inner] - center) + 0.001 * distance * AXIS_MM
        )
        caps.extend(inner)
        mapping = np.arange(len(points))
        mapping[ring] = current
        triangles[np.flatnonzero(patch)] = mapping[faces[patch]]
    return result, triangles, np.asarray(copies), np.asarray(layers), caps


def tint(points, faces, colors, inputs):
    """가려지지 않은 피부에서만 좌우 공통의 색상 보정량을 구한다."""
    views = json.loads((inputs / trial_review.VIEWS).read_text())
    with np.load(inputs / trial_review.DEPTH / head_sheet.ARCHIVE) as data:
        reference = data[trial_review.RGB]
        masks = data[trial_review.MASK].astype(bool)
    x, y, z = points.T * 1000
    skin = (abs(x) < 16) & (y > 784) & (y < 798) & (z > 84)
    encoded = colors.clip(0, 1) ** (1 / 2.2) * 255
    total = np.zeros_like(encoded)
    mass = np.zeros(len(points))
    for slot in (0, 1, 7, 2, 6):
        projection = depth_contours.project(points, slot, views[slot])
        indices, weights = depth_contours.visible_triangle_samples(projection, faces)
        first = (len(indices) - head_sheet.SIZE) // 2
        crop = slice(first, first + head_sheet.SIZE)
        visible = (indices[crop] >= 0) & masks[slot]
        ids = faces[indices[crop][visible]]
        weights = weights[crop][visible]
        error = reference[slot][visible] - (encoded[ids] * weights[:, :, None]).sum(1)
        if slot == 0:
            weights = 6 * weights
        np.add.at(total, ids, weights[:, :, None] * error[:, None, :].clip(-38, 38))
        np.add.at(mass, ids, weights)
    ids = np.flatnonzero(skin)
    distance, other = cKDTree(points).query(points[ids] * [-1, 1, 1])
    if distance.max() > 1e-6:
        raise ValueError("비공 주변의 대칭 색상 보정에 실패했습니다.")
    shift = (total[ids] + total[other]) / (mass[ids] + mass[other] + 2)[:, None]
    shift *= np.exp(
        -(((abs(x[ids]) - 8) / 5) ** 4)
        - ((y[ids] - 790) / 3.8) ** 4
        - ((z[ids] - 91) / 5) ** 4
    )[:, None]
    colors[ids] = ((encoded[ids] + shift).clip(0, 255) / 255) ** 2.2


def build(blob, inputs):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("r27.53 원본이 필요합니다.")
    return apply_generated(blob, inputs)


def apply_generated(blob, inputs):
    """검증된 생성 파이프라인 안에서만 같은 정점 배치에 적용한다."""
    model = geometry.parse_binary_model(blob)
    _, pr, p, f, _ = surface.read_part(model, 0)
    return _write_cut(model, pr, p, f, GRID, inputs)


def _write_cut(model, pr, p, f, grid, inputs):
    a, t, ids, depth, caps = cut(p, f, patch_grid=grid)

    def vector(value):
        return model.append_accessor_values(
            value, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    def extend(index):
        base = model.read_accessor_values(index)
        return np.vstack([base, base[ids]])

    attrs = pr[display_glb.ATTRIBUTES]
    for key, code in (
        (geometry.VERTEX_JOINT_FIELD, 5123),
        (geometry.VERTEX_WEIGHT_FIELD, 5126),
    ):
        attrs[key] = model.append_accessor_values(
            extend(attrs[key]), geometry.GLB_QUATERNION_FORMAT, code
        )
    colors = extend(attrs[dentition.COLOR])
    colors[len(p) :] *= np.exp(-1.35 * depth[:, None])
    colors[caps] *= 0.25
    if inputs is not None:
        tint(a, t, colors, inputs)
    attrs[dentition.COLOR] = vector(colors)
    normal = surface.calculate_vertex_normals(a, t)
    attrs.update(POSITION=vector(a), NORMAL=vector(normal))
    pr[display_glb.INDICES] = model.append_accessor_values(
        t, geometry.GLB_SCALAR_FORMAT, 5125
    )
    for target in pr[display_glb.TARGETS]:
        delta = extend(target[geometry.VERTEX_POSITION_FIELD])
        target.update(
            POSITION=vector(delta),
            NORMAL=vector(surface.calculate_vertex_normals(a + delta, t) - normal),
        )
    return display_glb.compact(model.serialize_binary_model())


def from_reviews(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("같은 프로젝트의 r27.53 검수본이 필요합니다.")
    blob = build(
        work_review.read_asset(root, item, work_review.MODEL),
        root / trial_review.INPUTS,
    )
    return blob, {
        "stages": [{"reviewId": SOURCE, "sha256": DIGEST}],
        "wallRings": len(LAYERS),
        "axisMm": AXIS_MM.tolist(),
    }


JAW_SOURCE_HASH = "48853daa11e2380ede53c86aa3c352c847f47f42827aea26e60e4910c0c9d520"
JAW_GRID = 117648 + 480 * np.arange(3)[:, None] + np.arange(7)


def from_jaw_review(blob, *, setback_mm, wing_mm):
    """r27.341의 코 중심선과 정면 투영을 보호한 채 비공을 절개한다. 원화 색 투영은 생략한다."""
    from .facial_expression import smooth

    if hashlib.sha256(blob).hexdigest() != JAW_SOURCE_HASH:
        raise ValueError("r27.341의 하악 웨이트 검수본이 필요합니다.")
    if not 0 <= setback_mm <= 3 or not 0 <= wing_mm <= 1:
        raise ValueError("비공 후퇴량과 콧방울 강도를 확인하세요.")
    model = geometry.parse_binary_model(blob)
    _, primitive, points, faces, _ = surface.read_part(model, 0)
    x, y, z = points.T * 1000
    x = abs(x)
    weight = (
        smooth((z - 80) / 7)
        * smooth((y - 780) / 5)
        * smooth((812 - y) / 9)
        * smooth((23 - x) / 6)
        * smooth(x / 3)
    )
    base = np.exp(-(((x - 9) / 8) ** 2) - ((y - 789) / 8) ** 2) * smooth(x / 7)
    fold = np.exp(-(((x - 14.1) / 1.9) ** 2) - ((y - 791) / 6) ** 2)
    wing = np.exp(-(((x - 11) / 3.2) ** 2) - ((y - 791) / 4) ** 2)
    points[:, 2] += weight * (-base * setback_mm + wing_mm * (wing - fold)) * 0.001
    return _write_cut(model, primitive, points, faces, JAW_GRID, None)


NARES_SOURCE_HASH = "3b0203d0461dddb2e6d5462b04aedce8859eeb6751c8ab26b7bafc5a4d740be9"
# r27.342에서 구강 절개로 생성한 외부 고리, 내벽 및 끝면이다.
ORAL_PATCH = slice(172003, 176270)


def move_openings(points, *, retreat_mm, arch):
    """절개된 내벽과 주변 피부를 함께 이동한다. 구강과 겹치는 정점은 호출자가 제외한다."""
    from .facial_expression import smooth

    if not 0 <= retreat_mm <= 5 or not 0 <= arch <= 1:
        raise ValueError("비공의 후퇴량은 0~5mm, 곡률 강도는 0~1로 지정하세요.")
    x, y, z = points.T * 1000
    x = abs(x)
    region = smooth((y - 777) / 11) * smooth((805 - y) / 13) * smooth((z - 55) / 16)
    influence = smooth(x / 7.8) * smooth((34 - x) / 25) * region
    result = points.copy()
    result[:, 2] -= retreat_mm * influence * 0.001
    u = (x - 8) / 2.45
    bend = (0.36 * u - 0.24 * u * u) * np.exp(
        -((u / 1.5) ** 6) - ((y - 788.6) / 2.4) ** 4
    )
    result[:, 1] += arch * bend * region * smooth(x / 4) * 0.001
    return result


def refine_openings(blob, *, retreat_mm, arch):
    """검수된 비공 절개본에서 위치만 다듬고 각 표정의 법선 변위를 재계산한다."""
    if hashlib.sha256(blob).hexdigest() != NARES_SOURCE_HASH:
        raise ValueError("r27.342 비공 절개본이 필요합니다.")
    model = geometry.parse_binary_model(blob)
    part = surface.read_part(model, 0)
    _, primitive, points, faces, _ = part
    adjusted = move_openings(points, retreat_mm=retreat_mm, arch=arch)
    adjusted[ORAL_PATCH] = points[ORAL_PATCH]
    surface.write_part(model, part, adjusted, faces)
    base = surface.calculate_vertex_normals(adjusted, faces)
    for target in primitive[display_glb.TARGETS]:
        delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        target[geometry.VERTEX_NORMAL_FIELD] = model.append_accessor_values(
            surface.calculate_vertex_normals(adjusted + delta, faces) - base,
            geometry.GLB_VECTOR_FORMAT,
        )
    return display_glb.compact(model.serialize_binary_model())
