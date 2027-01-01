"""r27.1 두상 외곽으로 측면 카메라를 맞춘 뒤 귀를 별도로 검증한다. 파일은 수정하지 않는다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import binary_erosion, distance_transform_edt, map_coordinates
from scipy.optimize import least_squares

from scripts import head_rim_sweep as sweep
from scripts import head_side_yaw as yaw
from workflow.domains.modeling_studio import depth_contours

ear = yaw.ear
SIDE = ear.review.SIDE
REAR = ear.review.REAR


def fit_outline(actual, reference):
    """귀를 포함하는 사각형 내부는 표본에서 제외하고 화면 중심 기준 배율과 평행 이동을 구한다."""
    y, x = np.indices(actual.shape)
    outside = (x < 100) | (x > 218) | (y < 155) | (y > 280)
    boundary = actual & ~binary_erosion(actual)
    target = reference & ~binary_erosion(reference)
    if min((boundary & outside).sum(), (target & outside).sum()) < 100:
        raise ValueError("두상 외곽선 표본이 부족합니다.")
    distance = distance_transform_edt(~target)
    samples = np.array(np.where(boundary & outside))
    center = (np.array(actual.shape)[:, None] - 1) / 2

    def error(params):
        coords = (samples - center) * params[0] + center + params[1:, None]
        return map_coordinates(distance, coords, order=1, mode="nearest")

    fit = least_squares(
        error, [1.0, 0.0, 0.0], bounds=([0.97, -6, -6], [1.03, 6, 6]), loss="soft_l1"
    )
    if not fit.success:
        raise ValueError("외곽 정합이 수렴하지 않았습니다.")
    return fit.x


def resample(depth, mask, params):
    center = (np.array(mask.shape)[:, None, None] - 1) / 2
    coords = (np.indices(mask.shape) - center - params[1:, None, None]) / params[
        0
    ] + center
    support = map_coordinates(mask.astype(float), coords, order=1)
    values = map_coordinates(depth, coords, order=1)
    return values / np.maximum(support, 1e-10), support >= 0.5


def camera_trials(part, candidate, aligned, archive):
    with np.load(archive) as data:
        target, ref = data[yaw.SIDE_MASK], data[yaw.SIDE_DEPTH]
    results = []
    renders = []
    overlap = target.copy()
    for angle in yaw.OFFSETS[::2]:
        trial = list(aligned)
        trial[SIDE] = dict(aligned[SIDE], yaw=aligned[SIDE][yaw.YAW] + angle)
        depth, mask = ear.render(*part, trial, SIDE)
        params = fit_outline(mask, target)
        actual, visible = resample(depth, mask, params)
        edited, edited_mask = resample(*ear.render(*candidate, trial, SIDE), params)
        overlap &= visible & edited_mask
        renders.append((angle, params, actual, visible, edited))
    for angle, params, actual, visible, edited in renders:
        regions = yaw.fixed_regions(overlap)
        corr = yaw.correlations(ref, actual, regions)
        results.append(
            {
                "yawChange": angle,
                "scale": params[0],
                "dx": params[2],
                "dy": params[1],
                "iou": float((visible & target).sum() / (visible | target).sum()),
                "regionCorrelation": float(np.mean(list(corr.values()))),
                "edgeErrorPx": sweep.fill.rim_curve((ref, actual, edited), overlap)[
                    "meanErrorPx"
                ],
                "ridgeErrors": ear.ridge_errors((ref, actual, edited), overlap),
            }
        )
    return results


def rear_calibration(base, candidate, aligned, archive):
    before, mask = ear.render(*base, aligned, REAR)
    after, visible = ear.render(*candidate, aligned, REAR)
    with np.load(archive) as data:
        ref = data[f"{ear.DEPTH_KEY}{REAR}"]
        common = mask & visible & data[f"{ear.cut.MASK_KEY}{REAR}"]
    y, x = np.indices(mask.shape)
    central = (x >= 105) & (x < 309)
    band = (y >= 176) & (y <= 250)
    zone = common & band & (x >= 60) & (x < 95)
    if not zone.any():
        raise ValueError("후면 귀 평가 영역이 비어 있습니다.")
    reports = []
    for calibration in [central, central & band]:
        train = binary_erosion(common, iterations=4) & calibration
        scale, bias = depth_contours.fit_relative_depth(ref, before, train)
        expected = ref[zone] * scale + bias
        reports.append(
            {
                "samples": int(train.sum()),
                "outsideCalibrationFraction": float(
                    np.mean(
                        (ref[zone] < ref[train].min()) | (ref[zone] > ref[train].max())
                    )
                ),
                "scale": scale,
                "offset": bias,
                "earMeanAbsResidualMm": [
                    float(np.abs(field[zone] - expected).mean())
                    for field in (before, after)
                ],
            }
        )
    return reports


def run(root, source, candidate):
    views, archive, _ = ear.inputs(root, source)
    aligned = ear.cut.aligned_views(views)
    base = sweep.read_skin(source)
    edited = sweep.read_skin(candidate)
    return {
        "trials": camera_trials(base, edited, aligned, archive),
        "rear": rear_calibration(base, edited, aligned, archive),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "source", "candidate"):
        parser.add_argument(name, type=Path)
    print(json.dumps(run(**vars(parser.parse_args())), allow_nan=False))
