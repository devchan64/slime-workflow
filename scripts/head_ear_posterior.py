"""r27.246 귀 뒤의 세로 단면을 다듬고 원화의 이륜 후연을 복원한다."""

from hashlib import sha256

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree

from scripts.head_ear_balance import MIRROR, relax
from scripts.head_ear_fork import section
from scripts.head_ear_tilt import LANDMARKS, posterior_edge
from scripts.head_helix_roll import fit, helix
from scripts.head_material_review import blink

SOURCE_HASH = "233c322e5ba5ad2b136e837a9a54e8d4b2752522d4cde9e5e2b1b168ad474f69"
SPARSE_FORMAT = "coo_matrix"
SIDE = 2


def roughness(points, faces):
    """X 79~89 mm의 세로 단면에서 1 mm 간격 깊이의 이차 차분 절댓값을 측정한다."""
    region = faces[(points[faces, 0] > 0.07).all(1)]
    coords = points[:, [2, 0, 1]] * [-1, 1, 1]
    profiles = np.array(
        [section(coords, region, x, np.arange(804, 832)) for x in range(79, 90)]
    )
    differences = abs(np.diff(profiles, 2, axis=1))
    return {
        "p95Mm": float(np.percentile(differences, 95)),
        "maxMm": float(differences.max()),
        "sections": len(profiles),
    }


def target_normals(vertices, faces, sigma):
    a, b, c = vertices[faces].transpose(1, 0, 2)
    normals = np.cross(b - a, c - a)
    centers = vertices[faces].mean(1)
    tree = cKDTree(centers)
    i, j = tree.sparse_distance_matrix(
        tree, sigma * 3, output_type=SPARSE_FORMAT
    ).nonzero()
    i = np.r_[i, np.arange(len(normals))]
    j = np.r_[j, np.arange(len(normals))]
    delta = centers[i] - centers[j]
    kernel = coo_matrix(
        (np.exp(-0.5 * (delta * delta).sum(1) / sigma**2), (i, j)),
        shape=(len(normals), len(normals)),
    )
    target = kernel @ normals
    magnitude = np.linalg.norm(target, axis=1)
    if np.any(magnitude <= 0):
        raise ValueError("후면의 법선 방향을 구할 수 없습니다.")
    return target / magnitude[:, None]


def fit_depth(points, faces, weight, sigma):
    """면의 세 변이 목표 법선에 수직이 되도록 깊이만 푼다. 낮은 가중치는 원래 위치에 고정한다."""
    ids = np.flatnonzero(weight > 1e-6)
    local = faces[np.isin(faces, ids).any(1)]
    keep, inverse = np.unique(local, return_inverse=True)
    local = inverse.reshape(local.shape)
    initial = points[keep] * 1000
    vertices = initial.copy()
    free = np.flatnonzero(weight[keep] > 1e-6) * 3 + 2
    pin = 0.12 / np.repeat(weight[keep], 3)[free]
    a = local.ravel()
    b = np.roll(local, 1, 1).ravel()
    rows = np.arange(len(a)).repeat(3)
    start = a[:, None] * 3 + np.arange(3)
    end = b[:, None] * 3 + np.arange(3)
    for _ in range(5):
        basis = np.repeat(target_normals(vertices, local, sigma), 3, axis=0)
        matrix = coo_matrix(
            (
                np.r_[basis.ravel(), -basis.ravel()],
                (np.r_[rows, rows], np.r_[start.ravel(), end.ravel()]),
            ),
            shape=(len(a), vertices.size),
        ).tocsr()
        active = matrix[:, free]
        change = spsolve(
            active.T @ active + diags(pin), -active.T @ (matrix @ initial.ravel())
        )
        vertices = initial.copy()
        vertices.ravel()[free] += change
    result = points.copy()
    result[keep] = vertices * 0.001
    return result


def guard_spacing(points, result, faces):
    # 같은 위치로 수렴하는 짧은 변은 완화 전의 길이를 일부 유지한다.
    proposed = relax(points, result, faces)
    # 두 끝점이 모두 고정된 변은 원래 길이 그대로다. 중복 변은 같은 조건이므로 정렬을 생략한다.
    moved = np.any((points != result) | (points != proposed), axis=1)
    local = faces[moved[faces].any(axis=1)]
    left = local.ravel()
    right = np.roll(local, 1, axis=1).ravel()
    floor = np.linalg.norm(points[left] - points[right], axis=1) * 0.35
    for fraction in (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1, 0.0):
        candidate = result + fraction * (proposed - result)
        if np.all(np.linalg.norm(candidate[left] - candidate[right], axis=1) >= floor):
            return candidate
    raise ValueError("귀 정점 사이의 최소 간격을 보존할 수 없습니다.")


def build(data, views, sigma=1.5):
    if sha256(data).hexdigest() != SOURCE_HASH or not 1 <= sigma <= 3:
        raise ValueError("r27.246 원본과 1~3 mm 범위를 확인하세요.")
    model, part, _ = helix.prepare(data, 0)
    points, faces = part[2:4]
    x, y, z = points.T * 1000
    smooth = fit.smooth
    weight = (
        smooth((abs(x) - 74) / 7)
        * smooth((93 - abs(x)) / 4)
        * smooth((-z - 34) / 10)
        * smooth((y - 792) / 14)
        * smooth((847 - y) / 13)
    )
    result = fit_depth(points, faces, weight, sigma)
    origin, axes = blink.ear.review.camera(SIDE, views)
    rows, reference = np.array(LANDMARKS).T
    edge = posterior_edge(
        result * 1000 @ axes.T + origin, faces[(points[faces, 0] < -0.076).all(1)], rows
    )
    error = gaussian_filter1d(edge - reference, 1)
    offset = np.interp(origin[1] + axes[1, 1] * y, rows, error)
    result[:, 2] -= 0.001 * weight * offset / axes[0, 2]
    result = guard_spacing(points, result, faces)
    result[:, :2] = (
        points[:, :2]
        + (result[:, :2] - points[:, :2]) * smooth((92 - abs(x)) / 4)[:, None]
    )
    pair = cKDTree(points).query(points * MIRROR)[1]
    result = (result + result[pair] * MIRROR) / 2
    fit.region_transfer.verify(points, result, faces, [])
    return helix.encode(model, part, result, 0)
