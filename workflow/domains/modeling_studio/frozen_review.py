"""기준 메시에서 한 번 결정한 원화 정렬과 동일한 카메라로 후보를 평가한다."""
import hashlib
import json

import cv2
import numpy as np

from . import camera_fit as camera, silhouette
from .geometry import parse_binary_model

FIELD = "fixedReview"
INPUTS = "inputs"
BASELINE = "baseline.json"
REFERENCE = "reference.png"
MAX_REGIONS = 64


def outline(mask):
    pixels = mask.astype(np.uint8)
    return pixels - cv2.erode(pixels, camera.BOUNDARY_FILTER_KERNEL)


def region_errors(candidate, reference, boxes):
    """잘린 창 테두리를 윤곽으로 오인하지 않도록 전체 영상에서 양방향 거리를 구한다."""
    if not isinstance(boxes, dict) or len(boxes) > MAX_REGIONS:
        raise ValueError("검수 영역 수를 확인하세요.")
    edges = [outline(mask) for mask in (candidate, reference)]
    if not all(edge.any() for edge in edges):
        raise ValueError("비어 있는 윤곽입니다.")
    distances = [cv2.distanceTransform(1 - edge, cv2.DIST_L2, cv2.DIST_MASK_PRECISE) for edge in edges]
    height, width = candidate.shape
    result = {}
    for name, bounds in boxes.items():
        x, y, right, bottom = bounds
        if not all(type(n) is int for n in bounds) or not (0 <= x < right <= width and 0 <= y < bottom <= height):
            raise ValueError("검수 영역은 화면 내부의 정수 좌표로 지정하세요.")
        window = np.s_[y:bottom, x:right]
        values = []
        for index, target in enumerate((reference, candidate)):
            selected = edges[index][window].astype(bool)
            sign = np.where(target[window][selected], -1, 1)
            values.append(distances[1-index][window][selected] * sign * (1 - 2*index))
        result[name] = None
        if all(len(side) for side in values):
            errors = np.concatenate(values)
            result[name] = dict(iou=silhouette.calculate_mask_overlap(candidate[window], reference[window]),
                                meanAbsPx=float(abs(errors).mean()), biasPx=float(errors.mean()),
                                p95Px=float(np.percentile(abs(errors), 95)), samples=len(errors))
    return result


def aligned_masks(baseline, reference):
    original = silhouette.collect_world_geometry(baseline)
    _, masks = silhouette.compare_reference_views(
        silhouette.project_single_model(*original[:2]), silhouette.split_reference_views(reference)
    )
    return masks


def compare(baseline, candidate, reference, views, regions):
    return measure(candidate, aligned_masks(baseline, reference), views, regions)


def measure(candidate, masks, views, regions):
    if len(views) != 8 or not isinstance(regions, dict) or set(regions) - set(map(str, range(8))):
        raise ValueError("8방향 원화와 카메라 번호를 확인하세요.")
    vertices, faces, _ = silhouette.collect_world_geometry(candidate)
    reports = []
    for index, view in enumerate(views):
        params = (view["yaw"] - index * camera.NOMINAL_VIEW_STEP, view["elevation"],
                  view["scale"] - 1, view["offsetX"], view["offsetY"])
        if not np.isfinite(params).all() or view["scale"] <= 0:
            raise ValueError("카메라 각도, 위치 및 양수 배율을 확인하세요.")
        positions = camera.transform_camera_vertices(vertices, index, params)
        mask = camera.sample_camera_mask(positions, faces)
        if mask is None:
            raise ValueError("고정 카메라의 검수 범위를 벗어났습니다.")
        reports.append(dict(view=index, iou=float(silhouette.calculate_mask_overlap(mask, masks[index])),
                            regions=region_errors(mask, masks[index], regions.get(str(index), {}))))
    return dict(mean=float(np.mean([item["iou"] for item in reports])), views=reports)


def load_inputs(root, read_revision):
    inputs = root / INPUTS
    if any(path.is_symlink() for path in (inputs, inputs / BASELINE, inputs / REFERENCE)):
        raise ValueError("고정 검수 입력은 링크를 허용하지 않습니다.")
    if not all(path.is_file() for path in (inputs / BASELINE, inputs / REFERENCE)):
        raise ValueError("프로젝트의 고정 검수 기준과 원화를 먼저 준비하세요.")
    settings = (inputs / BASELINE).read_bytes()
    record = json.loads(settings)
    source = read_revision(root, record["revision"])
    reference = (inputs / REFERENCE).read_bytes()
    for data, expected in ((source, record["modelSHA256"]), (reference, record["referenceSHA256"])):
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("기준 모델 또는 원화가 변경됐습니다.")
    return record, source, reference, hashlib.sha256(settings).hexdigest()


def inspect(root, candidate, regions, read_revision):
    record, source, reference, settings_hash = load_inputs(root, read_revision)
    result = compare(parse_binary_model(source), parse_binary_model(candidate), reference,
                     record[camera.CAMERA_REPORT_FIELD]["views"], regions)
    result.update(revision=record["revision"], settingsHash=settings_hash)
    return result
