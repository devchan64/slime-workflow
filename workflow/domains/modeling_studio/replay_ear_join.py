"""r27.73 귀의 앞뒤 접합부를 완화하고 고정 원화의 가시 피부색을 대칭 투영한다."""

import hashlib
import json
import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree
from . import (
    appearance,
    depth_contours,
    display_glb,
    geometry,
    head_sheet,
    replay_brow,
    replay_concha as ear,
    surface,
    trial_review as trial,
    work_review,
)
from .replay_aperture import smooth

SOURCE = "replay-lobule-r27.73"
DIGEST = "438d95c1197afe7b81743621a9ffc8c01c708359deb3f542508603ab8b43abaf"
MIRROR = np.array([-1, 1, 1])
FILTER_MODE = ("nearest", "wrap", "nearest")


def paired_rings(points):
    """양쪽 귀의 중심 마감점은 고정하고 링만 일대일로 대응시킨다."""
    left = np.arange(ear.EAR_START, ear.EAR_END - 1)
    distance, right = cKDTree(points).query(points[left] * MIRROR)
    if (
        distance.max() > 1e-7
        or np.unique(right).size != len(left)
        or np.any(points[right, 0] <= 0)
    ):
        raise ValueError("귀 접합부의 대칭 대응을 확인하세요.")
    return left, right


def smooth_join(grid):
    """mm 단위 링에서 앞쪽 경사와 뒤쪽 홈을 따로 완화한다."""
    _, y, z = grid.transpose(2, 0, 1)
    row = np.arange(len(grid))[:, None]
    height = smooth((y - 795) / 10) * smooth((839 - y) / 12)
    rear = smooth((-z - 12) / 10) * smooth(row / 7) * smooth((48 - row) / 16)
    front = smooth((z + 8) / 9) * smooth(row / 16) * smooth((83 - row) / 23)
    result = grid.copy()
    for weight, width in ((rear, 4), (front, 7)):
        filtered = gaussian_filter(grid, (width, 1.15, 0), mode=FILTER_MODE)
        result += 0.85 * (height * weight)[:, :, None] * (filtered - grid)
    return result


def shape(points):
    left, right = paired_rings(points)
    grid = points[right].reshape(-1, ear.RING_SIZE, 3) * 1000
    change = (smooth_join(grid) - grid).reshape(-1, 3) * 0.001
    result = points.copy()
    result[right] += change
    result[left] += change * MIRROR
    return result


def paint_offset(points, faces, colors, pair, views, reference):
    """가려진 삼각형과 배경색은 제외한다. 표본이 없는 곳은 보정량을 0으로 감쇠한다."""
    left, right = pair
    lookup = np.full(len(points), -1)
    lookup[left] = lookup[right] = np.arange(len(left))
    samples = np.zeros((len(left), 4))
    for slot, view in enumerate(views):
        _, mask, tri, weights = depth_contours.rasterize(points, faces, slot, view)
        y, x = np.where(mask)
        selected = (lookup[tri] >= 0).all(1)
        start = (len(mask) - head_sheet.SIZE) // 2
        selected &= (y >= start) & (y < start + head_sheet.SIZE)
        pixels = reference[slot, y[selected] - start, x[selected]].astype(float)
        visible = tri[selected]
        w = weights[selected]
        current = (colors[visible] * w[:, :, None]).sum(1)
        valid = (pixels[:, 0] > 120) & (pixels[:, 1] < 224) & (pixels[:, 2] < 190)
        delta = np.clip(pixels - current, -65, 65)
        target = np.column_stack([delta, np.ones(len(delta))]) * valid[:, None]
        for corner in range(3):
            np.add.at(samples, lookup[visible[:, corner]], w[:, corner, None] * target)
    field = gaussian_filter(
        samples.reshape(-1, ear.RING_SIZE, 4), (2.5, 2.5, 0), mode=FILTER_MODE
    )
    row = np.arange(len(field))[:, None]
    fade = smooth(row / 12) * smooth((len(field) - row) / 6)
    return (0.9 * fade[:, :, None] * field[:, :, :3] / (field[:, :, 3:] + 0.1)).reshape(
        -1, 3
    )


def from_reviews(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.73 귓불 검수본이 필요합니다.")
    source = work_review.read_asset(root, item, work_review.MODEL)
    if hashlib.sha256(source).hexdigest() != DIGEST:
        raise ValueError("귀 접합부 조형 기준본을 확인하세요.")
    model = geometry.parse_binary_model(replay_brow.build(source, shape))
    _, pr, p, f, _ = surface.read_part(model, 0)
    inputs = root / trial.INPUTS
    views = json.loads((inputs / trial.VIEWS).read_text())
    attrs = pr[display_glb.ATTRIBUTES]
    field = appearance.VERTEX_COLOR_FIELD
    values = model.read_accessor_values(attrs[field])
    colors = 255 * np.clip(values, 0, 1) ** (1 / 2.2)
    pair = paired_rings(p)
    with np.load(inputs / trial.DEPTH / head_sheet.ARCHIVE) as archive:
        offset = paint_offset(p, f, colors, pair, views, archive[trial.RGB])
    active = np.any(offset != 0, axis=1)
    for side in pair:
        indices = side[active]
        values[indices] = (
            np.clip(colors[indices] + offset[active], 0, 255) / 255
        ) ** 2.2
    attrs[field] = model.append_accessor_values(
        values, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
    )
    return display_glb.compact_model(model), dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)]
    )
