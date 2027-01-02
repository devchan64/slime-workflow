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
    # 동일한 상대 깊이 간격에서 등고선 간격은 깊이 기울기에 반비례한다.
    spans = [
        np.diff(np.percentile(field[valid], [2, 98]))[0] for field in (reference, mesh)
    ]
    if not np.all(np.isfinite(spans)) or min(spans) <= 0:
        raise ValueError("공통 영역의 깊이 범위를 확인하세요.")
    ratio = (spans[1] / sb[keep]) / (spans[0] / sa[keep])
    delta = np.degrees(np.arccos(np.clip(np.cos(a[keep] - b[keep]), -1, 1)))
    return {
        "medianSpacingRatio": float(np.median(ratio)),
        "meanAbsLogSpacing": float(np.mean(np.abs(np.log(ratio)))),
        "meanDegrees": float(delta.mean()),
        "pixels": int(keep.sum()),
        "bandPixels": int(band.sum()),
    }


def sections(reference, mesh, valid):
    """귓불에서 볼 앞으로 향하는 수평 단면과 하악 패스 주변의 미세 굴곡을 분리한다."""
    if valid.shape != (414, 414) or not valid[275:306, 200:251].all():
        raise ValueError("r27.1 정합 단면의 가시 범위를 확인하세요.")

    def changes(field):
        low, high = np.percentile(field[valid], [2, 98])
        if not high > low:
            raise ValueError("깊이 범위를 확인하세요.")
        return [
            round(float((field[row, 250] - field[row, 200]) * 100 / (high - low)), 2)
            for row in (275, 285, 295, 305)
        ]

    y, x = np.indices(valid.shape)
    u, w = np.asarray(GUIDE).T
    band = (x >= 210) & (x < 290) & (abs(y - np.interp(x, u, w)) < 18)
    band &= gaussian_filter(valid.astype(float), 1) > 0.99999
    if not band.any():
        raise ValueError("검수할 메시 단면이 없습니다.")
    residual = np.abs(mesh - gaussian_filter(np.where(valid, mesh, 0.0), 1))
    return {
        "referenceChangePp": changes(reference),
        "meshChangePp": changes(mesh),
        "fineResidualP99Mm": float(np.percentile(residual[band], 99)),
    }


def stroke_residual(before, after, valid):
    """같은 정합 좌표에서 원래 굴곡을 뺀 패스 변위의 고주파 성분을 확인한다."""
    y, x = np.indices(valid.shape)
    u, w = np.asarray(GUIDE).T
    band = (x >= 210) & (x < 290) & (abs(y - np.interp(x, u, w)) < 18)
    band &= gaussian_filter(valid.astype(float), 1) > 0.99999
    if not band.any():
        raise ValueError("검수할 공통 단면이 없습니다.")
    change = np.where(valid, after - before, 0.0)
    residual = np.abs(change - gaussian_filter(change, 1))
    return float(np.percentile(residual[band], 99))


def cheek_rebound(mesh, valid):
    """정합한 볼 중앙의 세로 단면에서 하방으로 다시 돌출한 최대 깊이(mm)를 반환한다."""
    region = np.s_[248:279, 230:251]
    values = mesh[region]
    if (
        values.shape != (31, 21)
        or not valid[region].all()
        or not np.isfinite(values).all()
    ):
        raise ValueError("볼 중앙의 정합 깊이가 누락됐습니다.")
    return float(np.max(values - np.minimum.accumulate(values, axis=0)))


def measure(folder, baseline=None):
    with np.load(folder / match.ARCHIVE) as data:
        args = data[REFERENCE], data[MESH], data[COMMON]
        stats = {**compare(*args), **sections(*args)}
        stats["cheekReboundMm"] = cheek_rebound(data[MESH], data[COMMON])
        if baseline:
            with np.load(baseline / match.ARCHIVE) as base:
                if not np.array_equal(
                    base["coords"], data["coords"]
                ) or not np.array_equal(base[REFERENCE], data[REFERENCE]):
                    raise ValueError("변위 비교에는 동일한 정합 좌표가 필요합니다.")
                stats["strokeResidualP99Mm"] = stroke_residual(
                    base[MESH], data[MESH], base[COMMON] & data[COMMON]
                )
        return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+")
    folders = parser.parse_args().folders
    for folder in folders:
        print(folder, json.dumps(measure(folder, folders[0])))
