"""r27.1 측면에서 지정한 귓불 아래·하악각·턱밑·목 앞면을 한 면으로 정리한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

from scripts import head_jaw_flow as flow
from scripts import head_jaw_match as match
from scripts import head_jaw_profile as profile

REVIEW = "review"
COORDS = "coords"


def shape(points, camera, depth, visible, path, *, sigma=8.0, strength=0.95, lift=0.8):
    """측면 패스의 넓은 띠 안에서 좌우 폭만 수정한다. 깊이와 상승량은 mm다."""
    if (
        depth.shape != (414, 414)
        or visible.shape != depth.shape
        or not np.all(np.diff(path[:, 0]) > 0)
    ):
        raise ValueError("정합 측면과 하악 패스 순서를 확인하세요.")
    origin, basis = camera
    u, w = origin[:2, None] + basis[:2, 1:] @ points[:, 1:].T * 1000
    width = np.abs(points[:, 0]) * 1000
    s = match.ear.fresh.head.smooth
    valid = visible & (depth < 65)
    smoothed = gaussian_filter(np.where(valid, depth, 0.0), sigma) / np.maximum(
        gaussian_filter(valid.astype(float), sigma), 1e-9
    )
    y, x = np.indices(depth.shape)
    guide = np.interp(x, *path.T)
    # 사용자가 표시한 영역의 가장자리와 입술 쪽에서 부드럽게 감쇠한다.
    mask = (
        s((x - 142) / 35)
        * s((311 - x) / 42)
        * s((y - 261) / 14)
        * s((381 - y) / 26)
        * s((y - 260 - (x - 236) * 0.63) / 23)
    )
    delta = gaussian_filter(np.where(valid, smoothed - depth, 0.0), 0.7) * strength
    delta += lift * np.exp(-(((y - guide + 10) / 18) ** 2) - ((x - 238) / 37) ** 2)
    # 행별 폭을 강제하면 수평 띠가 생기므로 인접 높이의 폭 변화만 완만하게 상쇄한다.
    domain = visible & (x > 109) & (x < 320)
    current = np.max(np.where(domain, depth + mask * delta, 0), axis=1)
    expected = np.max(np.where(domain, depth, 0), axis=1)
    delta += gaussian_filter1d(expected - current, 8)[:, None]
    surface = map_coordinates(depth, [w, u], order=1)
    weight = (
        s((73 - width) / 15) * s((width - 12) / 23) * s((14 - abs(width - surface)) / 8)
    )
    result = points.copy()
    result[:, 0] += (
        np.sign(points[:, 0])
        * 0.001
        * weight
        * map_coordinates(mask * delta, [w, u], order=1)
    )
    return result


BALANCE_OPTION = "--balance"


def soften_throat(points, faces):
    """턱밑에서 목으로 이어지는 좌우 띠만 완화하고 중심 윤곽과 입 주변을 고정한다."""
    x, y, z = (1000 * points).T
    s = match.ear.fresh.head.smooth
    weight = (
        s((y - 705) / 10)
        * s((755 - y) / 11)
        * s(z / 12)
        * s((72 - z) / 18)
        * s((44 - abs(x)) / 11)
        * s((abs(x) - 3) / 12)
    )
    ids = np.flatnonzero(weight > 0)
    local = faces[np.any(weight[faces] > 0, axis=1)]
    graph = csr_matrix(
        (np.ones(local.size), (local.ravel(), np.roll(local, 1, axis=1).ravel())),
        shape=(len(points),) * 2,
    )
    graph = (graph + graph.T)[ids]
    degree = graph.sum(axis=1).A
    distance, pair = cKDTree(points).query(points * match.jaw.MIRROR)
    if (
        not len(ids)
        or not degree.all()
        or distance.max() > 1e-9
        or not np.array_equal(pair[pair], np.arange(len(points)))
    ):
        raise ValueError("대칭 두상의 턱밑 연결면을 확인하세요.")
    q = points.copy()
    for _ in range(6):
        q[ids] += (graph @ q / degree - q[ids]) * weight[ids, None] * 0.45
    q[ids] = (q[ids] + q[pair[ids]] * match.jaw.MIRROR) / 2
    return q


def balance_width(points, camera, depth, gain):
    """r27.353 측면에서 지정한 두 넓은 브러시로 귀 아래 폭을 볼 앞으로 옮긴다."""
    if depth.shape != (414, 414) or not 0 < gain <= 1:
        raise ValueError("414px 측면과 0 초과 1 이하의 강도가 필요합니다.")
    s = match.ear.fresh.head.smooth
    y, x = np.indices(depth.shape)
    delta = gain * (
        4 * np.exp(-(((x - 244) / 34) ** 2) - ((y - 285) / 38) ** 2)
        - 4.5 * np.exp(-(((x - 195) / 24) ** 2) - ((y - 286) / 30) ** 2)
    )
    delta *= (
        s((y - 252) / 23) * s((x - 138) / 30) * s((305 - x) / 32) * s((338 - y) / 31)
    )
    correction = depth[:, 160:300].max(1) - (depth + delta)[:, 160:300].max(1)
    delta += (
        gaussian_filter1d(correction, 4)[:, None]
        * s((x - 150) / 35)
        * s((305 - x) / 41)
    )
    origin, basis = camera
    u, w = origin[:2, None] + basis[:2, 1:] @ points[:, 1:].T * 1000
    width = abs(points[:, 0]) * 1000
    weight = (
        s((72 - width) / 10)
        * s((width - 18) / 18)
        * s((20 - abs(width - map_coordinates(depth, [w, u], order=1))) / 8)
    )
    result = points.copy()
    result[:, 0] += (
        0.001 * np.sign(points[:, 0]) * weight * map_coordinates(delta, [w, u], order=1)
    )
    return result


CHEEK_OPTION = "--cheek-lift"
PROFILE_OPTION = "--profile-limit"


def blend_cheek(points, camera, depth, lift):
    """r27.354에서 확인한 볼의 세로 굴곡을 완화한다. 폭 보정은 mm 단위다."""
    if depth.shape != (414, 414) or not 0 <= lift <= 3:
        raise ValueError("측면 크기와 볼 보정량을 확인하세요.")
    origin, basis = camera
    u, w = origin[:2, None] + basis[:2, 1:] @ points[:, 1:].T * 1000
    width = abs(points[:, 0]) * 1000
    s = match.ear.fresh.head.smooth
    y, x = np.indices(depth.shape)
    delta = gaussian_filter(depth, (11, 3)) - depth
    delta += lift * np.exp(-(((x - 242) / 27) ** 2) - ((y - 255) / 22) ** 2)
    delta *= (
        s((x - 200) / 22) * s((291 - y) / 17) * s((296 - x) / 24) * s((y - 220) / 21)
    )
    q = points.copy()
    q[:, 0] += (
        0.001
        * np.sign(points[:, 0])
        * s((width - 37) / 13)
        * map_coordinates(delta, [w, u], order=1)
    )
    return q


def run(
    root,
    reference,
    registration,
    source,
    guide,
    out,
    workers,
    balance=None,
    cheek_lift=None,
    profile_limit=None,
):
    data = match.cache.load(root, reference, registration)
    raw = json.loads((root / match.trial.INPUTS / match.trial.VIEWS).read_text())
    views = match.ear.cut.aligned_views(raw)
    blob = (source / match.jaw.neck.MODEL).read_bytes()
    stamp = json.loads((guide / match.GUIDE).read_text())
    if stamp[match.contour_shape.HASH] != hashlib.sha256(blob).hexdigest():
        raise ValueError("하악 패스의 기준 모델이 다릅니다.")
    with np.load(guide / match.ARCHIVE) as archive:
        x, y = np.asarray(flow.GUIDE).T
        path = archive[COORDS][::-1, y, x].T

    def apply(points, faces, _):
        base = points if balance is None else soften_throat(points, faces)
        depth, visible = match.ear.render(base, faces, views, 2)
        camera = match.ear.review.camera(2, views)
        if profile_limit is not None:
            with np.load(guide / match.ARCHIVE) as aligned:
                q = profile.shape(base, camera, depth, aligned, profile_limit)
        elif cheek_lift is not None:
            q = blend_cheek(base, camera, depth, cheek_lift)
        elif balance is not None:
            q = balance_width(base, camera, depth, balance)
        else:
            q = shape(base, camera, depth, visible, path)
        match.contour_shape.region_transfer.verify(points, q, faces, [])
        return q

    updated = match.jaw.neck.build(blob, 1, smoother=apply)
    match.jaw.expression.review(
        updated, raw, out, workers=workers, enforce_ear_lock=True
    )
    p, f = match.cache.warp.rim.read_skin(out)
    match.review_contours(
        data, p, f, views, out / REVIEW, hashlib.sha256(updated).hexdigest()
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "reference", "registration", "source", "guide", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument(match.jaw.expression.WORKERS_OPTION, type=int, default=1)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(BALANCE_OPTION, type=float)
    mode.add_argument(CHEEK_OPTION, type=float)
    mode.add_argument(PROFILE_OPTION, type=float)
    run(**vars(parser.parse_args()))
