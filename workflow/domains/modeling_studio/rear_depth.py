"""가람 r27.1 원화의 상대 깊이를 현재 후면 가이드와 같은 격자로 변환한다."""
from io import BytesIO

import cv2
import numpy as np
from skimage.measure import find_contours

from . import ear_registration as ear, head_registration as registration

SOURCE = "rear-depth-r27.1.npy"
DIGEST = "16ad2817ce4996649719202d0feaabf0444358d0bffa3fdab7a25aeb79d6d9ca"
HEAD_HASH = "0608ece0da0986dc50e99342cf33c4759841542bfef7a8914d52387155931198"
GRIDS = ((ear.sampling_grid, "ears"), (ear.jaw_grid, "jaw"), (ear.outline_grid, "outline"))


def remap(values, grid):
    """배경과 측정 누락은 보간에서 제외하고 유효 영역을 최근접으로 보존한다."""
    mask = np.isfinite(values).astype(np.float32)
    weights = cv2.remap(mask, *grid, cv2.INTER_LINEAR)
    valid = cv2.remap(mask, *grid, cv2.INTER_NEAREST) > 0
    sampled = cv2.remap(np.where(mask, values, 0), *grid, cv2.INTER_LINEAR)
    return np.divide(sampled, weights, out=np.full_like(values, np.nan), where=valid & (weights > 0))


def load(root, status):
    path = root / SOURCE
    if path.is_symlink() or not path.is_file() or status["headHash"] != HEAD_HASH:
        return None
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if registration.digest(data) != DIGEST:
        return None
    depth = registration.aligned_depth(np.load(BytesIO(data), allow_pickle=False), registration.MATRIX)
    for grid, field in GRIDS:
        depth = remap(depth, grid(depth.shape, status["localRear"][field]))
    return registration.symmetric(depth, *registration.AXES[registration.IMAGE_FIELD])


def trace(depth, x, y, center):
    """목선 시작점을 통과하는 같은 깊이의 연결 성분만 추적한다. 중앙선이나 결측에서 멈춘다."""
    if depth is None or not np.isfinite(depth[y, x]):
        return []
    for curve in find_contours(depth, float(depth[y, x]), mask=np.isfinite(depth)):
        distance = np.hypot(curve[:, 0] - y, curve[:, 1] - x)
        index = int(distance.argmin())
        if distance[index] > 1e-4:
            continue
        if np.array_equal(curve[0], curve[-1]):
            curve = np.vstack((curve[index:-1], curve[:index+1]))
            index = 0
            branches = (curve, curve[::-1])
        else:
            branches = (curve[index:], curve[index::-1])
        for branch in branches:
            if len(branch) < 2 or branch[min(4, len(branch)-1), 0] >= y:
                continue
            outside = (branch[:, 1]-center)*(x-center) <= 0
            stop = np.flatnonzero(outside | (branch[:, 0] > y+1))
            section = branch[:stop[0]] if stop.size else branch
            return section[:, ::-1].round(3).tolist()
    return []


def preview(depth):
    valid = np.isfinite(depth)
    low, high = np.percentile(depth[valid], [1, 99])
    pixels = np.zeros((*depth.shape, 4), np.uint8)
    pixels[valid, :3] = np.clip((depth[valid] - low) * 255 / max(high-low, 1e-8), 0, 255)[:, None]
    pixels[valid, 3] = 255
    return registration.png(pixels)
