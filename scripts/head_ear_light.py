"""전체 두상의 국소 환경광 차폐를 계산해 같은 시점의 이륜 음영을 대조한다."""

import argparse
from pathlib import Path

import numpy as np
from numba import njit
from PIL import Image
from scipy.spatial import cKDTree

from scripts import head_ear_surface_review as review
from scripts import head_material_review as material

SHEET = "ear-light.png"
DISTANCE_MM = 18.0
RAYS = 128
BIAS_MM = 0.03


@njit
def intersect(origin, direction, triangle):
    """양면 삼각형의 광선 교차 거리. 광선 뒤쪽은 호출자가 제외한다."""
    a, b, c = triangle
    ex, ey, ez = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    fx, fy, fz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    dx, dy, dz = direction
    hx, hy, hz = dy * fz - dz * fy, dz * fx - dx * fz, dx * fy - dy * fx
    det = ex * hx + ey * hy + ez * hz
    if abs(det) < 1e-10:
        return np.inf
    sx, sy, sz = origin[0] - a[0], origin[1] - a[1], origin[2] - a[2]
    u = (sx * hx + sy * hy + sz * hz) / det
    if u < 0 or u > 1:
        return np.inf
    qx, qy, qz = sy * ez - sz * ey, sz * ex - sx * ez, sx * ey - sy * ex
    v = (dx * qx + dy * qy + dz * qz) / det
    if v < 0 or u + v > 1:
        return np.inf
    return (fx * qx + fy * qy + fz * qz) / det


def hierarchy(triangles):
    """중심점 트리의 각 노드에 삼각형 전체 경계를 저장해 긴 면도 누락하지 않는다."""
    tree = cKDTree(triangles.mean(1), leafsize=12)
    ordered = triangles[tree.indices]
    bounds = np.empty((tree.size, 2, 3))
    ranges = np.zeros((tree.size, 3), np.int64)

    def visit(node, index):
        if node.split_dim < 0:
            subset = ordered[node.start_idx : node.end_idx].reshape(-1, 3)
            bounds[index] = [subset.min(0), subset.max(0)]
            ranges[index] = [node.start_idx, node.end_idx, index + 1]
            return index + 1
        right = visit(node.lesser, index + 1)
        after = visit(node.greater, right)
        bounds[index, 0] = np.minimum(bounds[index + 1, 0], bounds[right, 0])
        bounds[index, 1] = np.maximum(bounds[index + 1, 1], bounds[right, 1])
        ranges[index, 2] = after
        return after

    visit(tree.tree, 0)
    return ordered, bounds, ranges


@njit
def nearest(origin, direction, triangles, bounds, ranges, limit):
    index = 0
    best = limit
    while index < len(ranges):
        low = 0.0
        high = best
        for axis in range(3):
            d = direction[axis]
            a = bounds[index, 0, axis] - origin[axis]
            b = bounds[index, 1, axis] - origin[axis]
            if d == 0:
                if a > 0 or b < 0:
                    high = -1.0
            else:
                low = max(low, min(a / d, b / d))
                high = min(high, max(a / d, b / d))
            if low > high:
                break
        if low > high:
            index = ranges[index, 2]
            continue
        for j in range(ranges[index, 0], ranges[index, 1]):
            distance = intersect(origin, direction, triangles[j])
            if 0 < distance < best:
                best = distance
        index += 1
    return best


@njit
def visibility(points, normals, triangles, bounds, ranges, directions, limit):
    values = np.ones(len(points))
    for index in range(len(points)):
        normal = normals[index]
        origin = points[index] + normal * BIAS_MM
        total = 0.0
        blocked = 0.0
        for direction in directions:
            weight = (
                normal[0] * direction[0]
                + normal[1] * direction[1]
                + normal[2] * direction[2]
            )
            if weight <= 0:
                continue
            total += weight
            distance = nearest(origin, direction, triangles, bounds, ranges, limit)
            blocked += weight * (1 - distance / limit)
        if total > 0:
            values[index] = 1 - blocked / total
    return values


def sphere(count):
    k = np.arange(count)
    z = 1 - 2 * (k + 0.5) / count
    r = np.sqrt(1 - z * z)
    phi = k * np.pi * (3 - np.sqrt(5))
    return np.column_stack([r * np.cos(phi), r * np.sin(phi), z])


def ambient(mesh):
    p, f, n, _, _ = mesh
    x, y, z = p.T
    selected = np.flatnonzero(
        (abs(x) > 58) & (y > 766) & (y < 860) & (z > -60) & (z < 8)
    )
    result = np.ones(len(p))
    result[selected] = visibility(
        p[selected], n[selected], *hierarchy(p[f]), sphere(RAYS), DISTANCE_MM
    )
    return result


def run(root, camera, candidate, out):
    trial = material.blink.ear.review.trial
    views = material.blink.ear.inputs(root, camera)[0]
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        references = archive[trial.RGB]
    data = (candidate / review.ear.helix.MODEL).read_bytes()
    mesh = material.assemble(
        material.blink.geometry.parse_binary_model(data, readonly=True)
    )
    p, f, n, _, labels = mesh
    exposure = ambient(mesh)
    x, y, z = p.T
    smooth = review.ear.fit.smooth
    weight = (
        smooth((abs(x) - 58) / 8)
        * smooth((y - 766) / 12)
        * smooth((860 - y) / 12)
        * smooth((z + 60) / 10)
        * smooth((8 - z) / 10)
    )
    shade = 1 - weight * (1 - exposure)
    skin = np.broadcast_to(material.SKIN, p.shape)
    rows = []
    for slot, left in enumerate(review.LEFT):
        window = (left, review.TOP, review.ZOOM)
        top = review.TOP
        crop = references[slot, top : top + review.HEIGHT, left : left + review.WIDTH]
        width, height = review.WIDTH * review.ZOOM, review.HEIGHT * review.ZOOM
        ref = np.asarray(Image.fromarray(crop).resize((width, height)))
        _, plain, *_ = material.render(
            (p, f, n, skin, labels), views, slot, window=window
        )
        _, lit, *_ = material.render(
            (p, f, n, skin * shade[:, None], labels), views, slot, window=window
        )
        _, fill, *_ = material.render(
            (p, f, n, skin * shade[:, None], labels),
            views,
            slot,
            window=window,
            light=material.FILL_LIGHT,
        )
        for frame in (plain, lit, fill):
            frame[np.all(frame == 0, axis=2)] = 255
        rows.append(
            np.hstack(
                [
                    ref,
                    plain[:height, :width],
                    lit[:height, :width],
                    fill[:height, :width],
                ]
            )
        )
    out.mkdir(exist_ok=True)
    Image.fromarray(np.vstack(rows)).save(out / SHEET)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "camera", "candidate", "out"):
        parser.add_argument(key, type=Path)
    run(**vars(parser.parse_args()))
