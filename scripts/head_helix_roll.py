"""r27.237의 귀 뿌리를 고정하고 이륜 외측을 둥글게 평활화한 뒤 두께를 보완한다."""

import argparse
from hashlib import sha256
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix, diags
from scipy.sparse.linalg import spsolve

from scripts.head_ear_surface import fit, helix

SOURCE_HASH = "f7630ae89231c6da398f55be9bc2af9bed9272fb46d5633ca076c2bf451f03ae"


def diffuse(points, faces, weight, step_mm2):
    """고정 경계 바깥은 풀지 않는다. 매 단계 바뀐 삼각형으로 코탄젠트 가중치를 다시 계산한다."""
    ids = np.flatnonzero(weight > 1e-5)
    if not len(ids) or not 0 < step_mm2 <= 0.5:
        raise ValueError("평활 영역과 확산 강도를 확인하세요.")
    local = faces[weight[faces].any(1)]
    i, j, k = local.ravel(), np.roll(local, 1, 1).ravel(), np.roll(local, 2, 1).ravel()
    result = points.copy()
    for _ in range(4):
        a, b = result[i] - result[k], result[j] - result[k]
        area = np.linalg.norm(np.cross(a, b), axis=1)
        if np.any(area <= 0):
            raise ValueError("이륜에 면적이 없는 삼각형이 있습니다.")
        cotangent = (a * b).sum(1) / area
        adjacency = csr_matrix((cotangent, (i, j)), shape=(len(points), len(points)))
        adjacency = adjacency + adjacency.T
        laplacian = (diags(adjacency.sum(1).A1) - adjacency)[ids]
        mass = np.bincount(i, weights=area, minlength=len(points))[ids] / 3
        if np.any(mass <= 0):
            raise ValueError("연결되지 않은 이륜 정점입니다.")
        inertia = diags(mass / (step_mm2 * 1e-6 * weight[ids]))
        result[ids] += spsolve(laplacian[:, ids] + inertia, -laplacian @ result)
    return result


def sculpt(points, faces, height_mm, step_mm2):
    if not 0 <= height_mm <= 3:
        raise ValueError("앞면 보정량은 0~3 mm로 지정하세요.")
    x, y, z = points.T * 1000
    smooth = fit.smooth
    span = smooth((y - 793) / 13) * smooth((851 - y) / 8)
    weight = (
        smooth((abs(x) - 77) / 7) * span * smooth((-z - 5) / 10) * smooth((z + 46) / 10)
    )
    result = diffuse(points, faces, weight, step_mm2)
    front = (
        smooth((abs(x) - 82) / 9)
        * smooth((y - 794) / 16)
        * smooth((846 - y) / 15)
        * smooth((z + 41) / 5)
        * smooth((-z - 18) / 12)
    )
    result[:, 2] += height_mm * 0.001 * front
    result[:, 0] += np.sign(x) * 0.0005 * smooth((abs(x) - 88) / 6) * span
    fit.region_transfer.verify(points, result, faces, [])
    return result


def build(data, height_mm=2, step_mm2=0.48):
    if sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("r27.237 전체 두상 원본을 확인하세요.")
    model, part, _ = helix.prepare(data, 0)
    result = sculpt(*part[2:4], height_mm, step_mm2)
    return helix.encode(model, part, result, 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--height-mm", type=float, default=2)
    parser.add_argument("--step-mm2", type=float, default=0.48)
    args = parser.parse_args()
    blob = build(
        (args.source / helix.MODEL).read_bytes(), args.height_mm, args.step_mm2
    )
    args.out.mkdir()
    (args.out / helix.MODEL).write_bytes(blob)
