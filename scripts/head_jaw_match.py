"""정합 측면의 하악 등고선을 검수하고 지정된 패스만 조형한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, gaussian_filter1d

from scripts import head_ear_depth_cache as cache
from scripts import head_jaw_fair as jaw
from scripts import head_jaw_ridge as ridge
from workflow.domains.modeling_studio import contour_shape

ear = cache.ear
trial = cache.trial
COLUMNS = (199, 268)
MEASURED = 38
REPORT = "jaw-match.json"
REFERENCE = "depth2"
MASK = "mask2"
VISIBLE = "visible2"


def trace(depth, visible):
    return ridge.trace_ridge(depth, visible, COLUMNS, (278, 335), sigma=3, margin=6)


def adjust(points, camera, target, gain, offset):
    """정합한 측면의 높이를 따라 폭만 조절한다. 뒤쪽 목과 턱끝을 제외한다."""
    origin, basis = camera
    u, w = origin[:2, None] + basis[:2, 1:] @ points[:, 1:].T * 1000
    width = abs(points[:, 0]) * 1000
    center = np.interp(
        u, np.arange(*COLUMNS), gaussian_filter1d(target.astype(float), 3)
    )
    s = ear.fresh.head.smooth
    window = (
        s((u - 178) / 21)
        * s((256 - u) / 22)
        * s((w - 266) / 24)
        * s((351 - w) / 18)
        * s((width - 18) / 17)
    )
    q = points.copy()
    q[:, 0] += (
        gain
        * window
        * np.sign(points[:, 0])
        * 0.001
        * np.exp(-(((w - center + offset) / 10) ** 2))
    )
    return q


def choose(points, faces, views, target, front):
    camera = ear.review.camera(2, views)

    def score(q):
        line = trace(*ear.render(q, faces, views, 2))
        error = abs(target[:MEASURED] - line[:MEASURED]).mean()
        missing = np.count_nonzero(front ^ ear.render(q, faces, views, 0)[1])
        return float(error), int(missing)

    before = score(points)
    results = []
    for offset in (4, 6, 8, 10, 12):
        for gain in (1, 1.5, 2):
            results.append(
                (*score(adjust(points, camera, target, gain, offset)), gain, offset)
            )
    eligible = [row for row in results if row[0] < before[0] and row[1] < before[1]]
    if not eligible:
        raise ValueError("정면과 하악선을 동시에 개선하는 후보가 없습니다.")
    best = min(eligible)
    return adjust(points, camera, target, *best[2:]), {
        "before": before,
        "best": best,
        "trials": results,
    }


def under_lobe_relief(depth_mm, visible):
    """414px 측면의 귓불 아래 연속면에서 국소 굴곡 크기만 측정한다. 경계나 편집 방향은 추정하지 않는다."""
    region = np.s_[269:303, 171:217]
    if (
        depth_mm.shape != (414, 414)
        or visible.shape != depth_mm.shape
        or not visible[region].all()
    ):
        raise ValueError("정합 측면의 귓불 아래 가시 영역을 확인하세요.")
    patch = depth_mm[region].astype(float)
    if not np.isfinite(patch).all():
        raise ValueError("메시 깊이 누락")
    residual = (patch - gaussian_filter(patch, 1, truncate=4))[4:-4, 4:-4]
    return float(np.percentile(abs(residual), 95))


PATH_OPTION = "--path-request"
CHART = "jaw-contours.png"
ARCHIVE = "jaw-aligned.npz"
GUIDE = "jaw-guide.json"


def review_contours(data, points, faces, views, out, source_hash):
    """원화 좌표에서 실루엣·이륜을 정합한 다음에만 등고선을 생성한다."""
    field, mask = data[REFERENCE], data[MASK]
    depth, visible = ear.render(points, faces, views, 2)
    mapped, valid, coords, stats = cache.warp.align(
        field, mask, depth, visible, facial=True
    )
    stats["underLobeResidualP95Mm"] = under_lobe_relief(depth, visible)
    stats[contour_shape.HASH] = source_hash
    common = mask & valid
    side = cache.warp.side
    lines = []
    for values in (field, mapped):
        lo, hi = np.percentile(values[common], [2, 98])
        if not hi > lo:
            raise ValueError("측면 깊이 범위를 확인하세요.")
        lines.append(
            side.traces(np.where(common, (values - lo) / (hi - lo), 0), common, 0.025)
            > 0
        )
    rect = (140, 230, 344, 370)
    size = (408, 280)
    sheet = Image.new("RGB", (816, 560))
    sheet.paste(Image.fromarray(data["rgb2"]).crop(rect).resize(size))
    for i in (1, 2, 3):
        canvas = np.full((*lines[0].shape, 3), side.DARK, dtype=np.uint8)
        if i & 1:
            canvas[lines[0]] = side.GOLD
        if i & 2:
            canvas[lines[1]] = side.CYAN
        if i == 3:
            canvas[lines[0] & lines[1]] = 255
        sheet.paste(
            Image.fromarray(canvas).crop(tuple(x * 4 for x in rect)).resize(size),
            ((i % 2) * 408, (i // 2) * 280),
        )
    out.mkdir(exist_ok=False)
    np.savez_compressed(
        out / ARCHIVE, reference=field, mesh=mapped, common=common, coords=coords
    )
    sheet.save(out / CHART)
    (out / GUIDE).write_text(json.dumps(stats, indent=2, allow_nan=False))


def run(root, reference, registration, source, out, workers, path_request=None):
    data = cache.load(root, reference, registration)
    raw = json.loads((root / trial.INPUTS / trial.VIEWS).read_text())
    views = ear.cut.aligned_views(raw)
    source_blob = (source / jaw.neck.MODEL).read_bytes()
    digest = hashlib.sha256(source_blob).hexdigest()
    p, f = cache.warp.rim.read_skin(source)
    if path_request is None:
        return review_contours(data, p, f, views, out, digest)
    request = json.loads(path_request.read_text())
    if request[contour_shape.HASH] != digest:
        raise ValueError("패스 기준 모델 해시가 다릅니다.")

    def apply(points, faces, _):
        return contour_shape.preview_stroke(
            (points, faces), request[contour_shape.PREVIEW]
        )[0]

    blob = jaw.neck.build(source_blob, 1, smoother=apply)
    jaw.expression.review(blob, raw, out, workers=workers, enforce_ear_lock=True)
    (out / REPORT).write_text(json.dumps(request, indent=2))
    q, g = cache.warp.rim.read_skin(out)
    review_contours(data, q, g, views, out / "review", hashlib.sha256(blob).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "reference", "registration", "source", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument(jaw.expression.WORKERS_OPTION, type=int, default=1)
    parser.add_argument(PATH_OPTION, type=Path)
    run(**vars(parser.parse_args()))
