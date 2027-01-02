"""r27.1 측면에서 지정한 귓불 아래·하악각·턱밑·목 앞면을 한 면으로 정리한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates

from scripts import head_jaw_flow as flow
from scripts import head_jaw_match as match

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


def run(root, reference, registration, source, guide, out, workers):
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
        depth, visible = match.ear.render(points, faces, views, 2)
        q = shape(points, match.ear.review.camera(2, views), depth, visible, path)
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
    run(**vars(parser.parse_args()))
