"""직접 지정한 하악 패스 주변에서 정합 등고선의 방향 차이를 측정한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter

from scripts import head_jaw_match as match

# r27.1 정합 측면에서 지정한 위치다. 경계 자동 검출에 사용하지 않는다.
GUIDE = (
    (192, 275),
    (198, 289),
    (209, 299),
    (227, 307),
    (247, 313),
    (267, 319),
    (286, 324),
    (301, 327),
)
REFERENCE = "reference"
MESH = "mesh"
COMMON = "common"


def direction(field, valid):
    """가림 영역 밖의 값이 기울기에 섞이지 않도록 정규화한다."""
    weights = gaussian_filter(valid.astype(float), 3)
    smooth = gaussian_filter(np.where(valid, field, 0.0), 3) / np.maximum(
        weights, 1e-10
    )
    dy, dx = np.gradient(smooth)
    return np.arctan2(dy, dx), np.hypot(dx, dy)


def compare(reference, mesh, valid, guide=GUIDE):
    """같은 패스 양쪽 10px 안에서 깊이가 증가하는 방향을 비교한다."""
    if (
        reference.shape != mesh.shape
        or valid.shape != mesh.shape
        or valid.ndim != 2
        or valid.dtype != bool
    ):
        raise ValueError("같은 좌표에 정합한 깊이와 가시 마스크가 필요합니다.")
    u, w = np.asarray(guide).T
    if len(u) < 2 or np.any(np.diff(u) <= 0):
        raise ValueError("귓불에서 턱끝 방향으로 패스를 지정하세요.")
    y, x = np.indices(valid.shape)
    band = valid & (x >= u[0]) & (x < u[-1]) & (abs(y - np.interp(x, u, w)) < 10)
    a, sa = direction(reference, valid)
    b, sb = direction(mesh, valid)
    keep = band & (sa > 1e-9) & (sb > 1e-9)
    if not keep.any():
        raise ValueError("패스에서 비교 가능한 기울기가 없습니다.")
    delta = np.degrees(np.arccos(np.clip(np.cos(a[keep] - b[keep]), -1, 1)))
    return {
        "meanDegrees": float(delta.mean()),
        "pixels": int(keep.sum()),
        "bandPixels": int(band.sum()),
    }


def measure(folder):
    with np.load(folder / match.ARCHIVE) as data:
        return compare(data[REFERENCE], data[MESH], data[COMMON])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    for folder in parser.parse_args().folders:
        print(folder, json.dumps(measure(folder)))
