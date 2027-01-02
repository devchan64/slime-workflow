"""측면 시트의 전신 정렬을 고정한 두상 전용 검수. 목 절단선은 경계 오차에서 제외한다."""

import base64
from io import BytesIO

import cv2
import numpy as np
from PIL import Image

from . import jaw_boundary
from .silhouette import calculate_mask_overlap

# 두상 측면 칸의 뒷목에서 턱 아래까지 잇는 공통 절단선. 양쪽 마스크에 같은 선을 적용한다.
NECK_CUT = ((82, 380), (195, 407), (280, 473), (300, 510))
PADDING = 48
CHIN_BOTTOM = 526
EDGE_KERNEL = np.ones((3, 3), np.uint8)
BACKGROUND = (15, 29, 42)
OVERLAP = (171, 191, 202)
EXCESS = (255, 86, 61)
DEFICIT = (43, 177, 255)


def project_mask(vertices, triangles, shape, calibration):
    """월드 Y,Z를 두상 원화의 픽셀로 역투영한다. 원화 바깥 돌출도 여백 안에 포함한다."""
    body, head = calibration["bodyFit"], calibration["headFit"]
    unit = body["metresPerPixel"]
    u = (vertices[:, 2] / unit + body["originX"] - head["left"]) / head["scale"]
    v = ((body["height"] - vertices[:, 1]) / unit + body["top"] - head["top"]) / head["scale"]
    projected = np.column_stack((u, v))[triangles]
    faces = projected[projected[:, :, 1].min(axis=1) <= CHIN_BOTTOM]
    if not len(faces) or not np.isfinite(faces).all():
        raise ValueError("두상 투영 범위에 유효한 메시가 없습니다.")
    if faces[:, :, 0].min() < -PADDING or faces[:, :, 0].max() >= shape[1] + PADDING or faces[:, :, 1].min() < -PADDING:
        raise ValueError("두상이 비교 영역을 벗어났습니다. 전신 정렬을 확인하세요.")
    mask = np.zeros((shape[0] + 2 * PADDING, shape[1] + 2 * PADDING), np.uint8)
    for face in np.rint((faces + PADDING) * 256).astype(np.int32):
        cv2.fillConvexPoly(mask, face, 1, shift=8)
    return mask.astype(bool)


def outline(mask, region):
    # 먼저 외곽을 구해야 인위적으로 자른 목 단면이 오차에 들어가지 않는다.
    inside = cv2.erode(mask.astype(np.uint8), EDGE_KERNEL).astype(bool)
    edge = mask & ~inside & region
    if not edge.any():
        raise ValueError("비교할 두상 외곽이 없습니다.")
    return edge


def difference_png(reference, model):
    pixels = np.full((*reference.shape, 3), BACKGROUND, np.uint8)
    pixels[reference & model] = OVERLAP
    pixels[model & ~reference] = EXCESS
    pixels[reference & ~model] = DEFICIT
    buffer = BytesIO()
    Image.fromarray(pixels).save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()


def compare(reference, model, mm_per_pixel, *, preview=False):
    """원화와 모델의 양방향 최근접 외곽 거리와 면적 IoU를 분리해 반환한다."""
    y, x = np.indices(reference.shape) - PADDING
    cut_x, cut_y = zip(*NECK_CUT)
    region = (y <= CHIN_BOTTOM) & ((x > cut_x[-1]) | (y <= np.interp(x, cut_x, cut_y)))
    target_edge = outline(reference, region)
    model_edge = outline(model, region)
    to_target = cv2.distanceTransform((~target_edge).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    to_model = cv2.distanceTransform((~model_edge).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    crown = y < 140
    rear = ~crown & (x < 195)
    jaw = (y >= 420) & ~rear
    parts = dict(crown=crown, rear=rear, face=~(rear | crown | jaw), jaw=jaw)
    peaks = {}
    for name, area in parts.items():
        values = np.concatenate((to_target[area & model_edge], to_model[area & target_edge]))
        peaks[name] = float(values.max()) * mm_per_pixel if len(values) else None
    target = reference & region
    actual = model & region
    report = dict(iou=calculate_mask_overlap(target, actual), maxDistanceMm=peaks,
                  excessPixels=int((actual & ~target).sum()), missingPixels=int((target & ~actual).sum()),
                  mmPerPixel=mm_per_pixel, neckCut=NECK_CUT)
    if preview:
        report["differencePng"] = difference_png(target, actual)
    return report


def inspect(vertices, triangles, foreground, calibration, *, preview=False):
    model = project_mask(vertices, triangles, foreground.shape, calibration)
    unit = calibration["bodyFit"]["metresPerPixel"] * calibration["headFit"]["scale"] * 1000
    report = compare(np.pad(foreground, PADDING), model, unit, preview=preview)
    report["jawBoundary"] = jaw_boundary.inspect(vertices, triangles, calibration)
    report["retention"] = check_retention(report, calibration["retention"])
    return report


def check_retention(report, baseline):
    """후속 조형은 기준과 동점이어도 통과한다. 표시용 반올림 전에 모든 구간을 검사한다."""
    checks = dict(iou=report["iou"] >= baseline["minimumIoU"])
    for region, limit in baseline["maxDistanceMm"].items():
        distance = report["maxDistanceMm"].get(region)
        checks[region] = distance is not None and distance <= limit
    return dict(baseline=baseline, checks=checks, passed=all(checks.values()))


def compare_crown_rear(current, previous, baseline):
    """고정 배치에서만 비교한다. 누락된 구간을 통과시키지 않는다."""
    distances = current["maxDistanceMm"]
    prior = previous["maxDistanceMm"]
    limit = current["mmPerPixel"]
    target = ("crown", "rear")
    protected = ("face", "jaw")
    checks = dict(iou=current["iou"] > previous["iou"])
    for name in (*target, *protected):
        value, before = distances[name], prior[name]
        checks[name] = (value is not None and before is not None and value <= before
                        and (name in protected or value <= limit))
    return dict(baseline=baseline, passed=all(checks.values()), checks=checks,
                targetLimitMm=limit, previousIoU=previous["iou"], previousMaxDistanceMm=prior)
