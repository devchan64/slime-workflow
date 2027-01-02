"""정면 적층 두상의 하악각부터 목까지 연결된 면을 따라 잔굴곡을 줄인다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

from scripts import head_expression_preview as expression
from scripts import head_neck_fair as neck

MIRROR = np.array([-1, 1, 1])
MM = 1000


def influence(points):
    """귀와 얼굴 앞면, 목 하단에서 강도를 0으로 줄인다. 좌표는 mm다."""
    x, y, z = points.T
    s = neck.fit.smooth
    return (
        s((y - 708) / 12)
        * s((781 - y) / 14)
        * s((abs(x) - 23) / 12)
        * s((66 - abs(x)) / 8)
        * s((z + 57) / 15)
        * s((58 - z) / 16)
    )


def polish(points, faces, count):
    """인접 정점 평균을 양쪽에 대칭 적용하고 각 단계의 면 방향을 보호한다."""
    base = points * MM
    weight = influence(base)
    distance, pair = cKDTree(base).query(base * MIRROR)
    if (
        not weight.any()
        or distance.max() > 1e-6
        or not np.array_equal(pair[pair], np.arange(len(points)))
        or not 1 <= count <= 80
    ):
        raise ValueError("두상 좌표계와 대칭, 반복 횟수를 확인하세요.")
    ids = np.flatnonzero(weight > 0)
    local = faces[np.any(weight[faces] > 0, axis=1)]
    graph = csr_matrix(
        (np.ones(local.size), (local.ravel(), np.roll(local, 1, axis=1).ravel())),
        shape=(len(points),) * 2,
    )
    graph = (graph + graph.T)[ids]
    degree = graph.sum(axis=1).A
    if not degree.all():
        raise ValueError("연결되지 않은 정점이 있습니다.")
    q = base.copy()
    delta = np.zeros_like(q)
    for _ in range(count):
        delta[ids] = (graph @ q / degree - q[ids]) * weight[ids, None] * 0.48
        delta[ids] = (delta[ids] + delta[pair[ids]] * MIRROR) / 2
        q = neck.constrained_step(q, delta, local, pair)
    q = neck.constrained_step(base, q - base, local, pair)
    result = points.copy()
    result[ids] = q[ids] / MM
    return result


def run(root, source, out, count, workers):
    """복합 표정이 있는 후보를 평활한 뒤 교차와 귀 이동을 검사한 결과만 저장한다."""
    trial = expression.oral.ear.review.trial
    views = json.loads((root / trial.INPUTS / trial.VIEWS).read_text())
    data = neck.build((source / neck.MODEL).read_bytes(), count, smoother=polish)
    expression.review(data, views, out, workers=workers, enforce_ear_lock=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "source", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument("--count", type=int, default=48)
    parser.add_argument(expression.WORKERS_OPTION, type=int, default=1)
    run(**vars(parser.parse_args()))
