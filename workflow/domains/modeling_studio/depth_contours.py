"""고정 카메라에서 실제 메시 깊이와 상대 깊이를 비교한다. 전경 밖 값은 평가하지 않는다."""
import base64
import hashlib
import json
import re

import cv2
import numpy as np

from . import camera_fit as camera
from . import contour_flow, frozen_review, silhouette
from .appearance import FRAME_IMAGE_SHAPE, visible_triangle_samples
from .geometry import parse_binary_model

FIELD = "depthContours"
REVIEWS = "reviews"
ARCHIVE = "reference-only.npz"
METADATA = "source.json"
VERSION = re.compile(r"reference-depth-r([0-9]{2})[.]([1-9][0-9]*)")
PNG = ".png"
HEAT_LIMIT_MM = 30
DEFAULT_STEP_MM = 10


def project(vertices, index, view):
    """화면 XY는 픽셀, Z는 배율을 제거한 카메라 방향 거리(mm)다."""
    params = (view["yaw"] - index * camera.NOMINAL_VIEW_STEP, view["elevation"],
              view["scale"] - 1, view["offsetX"], view["offsetY"])
    if view["scale"] <= 0 or not np.isfinite(params).all():
        raise ValueError("고정 카메라 설정을 확인하세요.")
    positions = camera.transform_camera_vertices(vertices, index, params)
    depth = (positions[:, 2] - camera.CAMERA_PIVOT_POINT[2]) * 1000 / view["scale"]
    return np.column_stack((camera.project_camera_pixels(positions), depth))


def rasterize(vertices, faces, index, view):
    projected = project(vertices, index, view)
    triangles, barycentric = visible_triangle_samples(projected, faces)
    mask = triangles >= 0
    corners = faces[triangles[mask]]
    weights = barycentric[mask]
    depth = np.zeros(mask.shape, dtype=np.float32)
    depth[mask] = (projected[corners, 2] * weights).sum(axis=1)
    return depth, mask, corners, weights


def fit_relative_depth(relative, actual, calibration):
    """검증 부위를 제외하고 양의 일차 관계를 적합한다. 가림 경계 이상값의 영향을 줄인다."""
    x = relative[calibration].astype(float)
    y = actual[calibration].astype(float)
    if len(x) < 100 or not np.isfinite(x).all() or not np.isfinite(y).all() or np.ptp(x) < 1e-8:
        raise ValueError("유효한 깊이 정합 표본이 부족합니다.")
    design = np.column_stack((x, np.ones_like(x)))
    weights = np.ones_like(y)
    for _ in range(6):
        parameters, _, rank, _ = np.linalg.lstsq(design * weights[:, None], y * weights, rcond=None)
        if rank != 2:
            raise ValueError("상대 깊이 범위가 부족합니다.")
        residual = y - design @ parameters
        cutoff = max(1., 2 * np.median(np.abs(residual)))
        weights = np.sqrt(cutoff / np.maximum(cutoff, np.abs(residual)))
    scale, offset = parameters
    if scale <= 0:
        raise ValueError("가까운 표면의 값이 더 큰 깊이맵을 확인하세요.")
    return float(scale), float(offset)


def contour_lines(values, mask, interval):
    """같은 전경 안에서만 인접한 두 표본의 등급 차이를 표시한다."""
    levels = np.floor(values / interval)
    edges = np.zeros_like(mask)
    edges[:, 1:] |= mask[:, 1:] & mask[:, :-1] & (levels[:, 1:] != levels[:, :-1])
    edges[1:] |= mask[1:] & mask[:-1] & (levels[1:] != levels[:-1])
    return edges


def read_reference(root, reference, index):
    """현재 원화 해시와 일치하는 최신 로컬 추정본만 읽는다."""
    directory = root / REVIEWS
    if not directory.is_dir() or directory.is_symlink():
        raise ValueError("프로젝트에 원화 상대 깊이 검수 자료를 먼저 준비하세요.")
    versions = {}
    for path in directory.iterdir():
        match = VERSION.fullmatch(path.name)
        if match and path.is_dir() and not path.is_symlink():
            versions[tuple(map(int, match.groups()))] = path
    for version in sorted(versions, reverse=True):
        path = versions[version]
        if any(not file.is_file() or file.is_symlink() for file in (path / METADATA, path / ARCHIVE)):
            continue
        meta = json.loads((path / METADATA).read_bytes())
        if meta["reference"] != hashlib.sha256(reference).hexdigest() or meta["nearIsLarger"] is not True:
            continue
        with np.load(path / ARCHIVE, allow_pickle=False) as data:
            depth, mask = data["full"], data["mask"]
        if (depth.shape != (8, *FRAME_IMAGE_SHAPE) or mask.shape != depth.shape
                or mask.dtype != bool or not np.isfinite(depth).all()):
            raise ValueError("8방향 원화 깊이와 마스크를 확인하세요.")
        return depth[index], mask[index], path.name
    raise ValueError("현재 원화와 일치하는 상대 깊이 검수 자료가 없습니다.")


def encode_png(rgb):
    ok, encoded = cv2.imencode(PNG, cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
    if not ok:
        raise ValueError("등고선 PNG를 만들 수 없습니다.")
    return base64.b64encode(encoded).decode("ascii")


def compare(relative, actual, shared, calibration, step, local=False):
    scale, offset = fit_relative_depth(relative, actual, calibration)
    predicted = relative * scale + offset
    if local:
        # 중심부를 제외한 고리의 평균 편향만 뺀다. 보이는 인접 부품이 섞일 수 있다.
        def ring_sum(values):
            return (cv2.boxFilter(values, cv2.CV_64F, (33, 33), normalize=False)
                    - cv2.boxFilter(values, cv2.CV_64F, (15, 15), normalize=False))

        count = ring_sum(shared.astype(float))
        predicted = predicted + ring_sum((actual - predicted) * shared) / np.maximum(count, 1)
        shared = shared & (count >= 50)
    error = actual - predicted
    validation = shared & ~calibration
    if not validation.any():
        raise ValueError("깊이 검증 영역이 없습니다.")
    overlay = np.full((*shared.shape, 3), [17, 28, 40], dtype=np.uint8)
    heat = overlay.copy()
    overlay[shared] = [54, 64, 77]
    reference_lines = contour_lines(predicted, shared, step)
    mesh_lines = contour_lines(actual, shared, step)
    overlay[reference_lines] = [255, 181, 59]
    overlay[mesh_lines] = [62, 219, 248]
    overlay[mesh_lines & reference_lines] = 255
    strength = np.clip(error[shared] / HEAT_LIMIT_MM, -1, 1)
    heat[shared] = np.column_stack((235 + 190 * np.minimum(strength, 0),
                                    235 - 150 * abs(strength), 235 - 190 * np.maximum(strength, 0)))
    return dict(overlay=encode_png(overlay), heatmap=encode_png(heat), heatLimit=HEAT_LIMIT_MM,
                scale=scale, offset=offset, samples=int(validation.sum()),
                meanAbsMm=float(np.mean(abs(error[validation]))))


def inspect(root, candidate, request, read_revision):
    index = request["view"]
    step = request.get("stepMm", DEFAULT_STEP_MM)
    if type(index) is not int or not 0 <= index < 8 or type(step) is not int or not 1 <= step <= 100:
        raise ValueError("시점은 0~7, 간격은 1~100mm 정수입니다.")
    record, _, reference, settings = frozen_review.load_inputs(root, read_revision)
    vertices, faces, _ = silhouette.collect_world_geometry(parse_binary_model(candidate))
    view = record[camera.CAMERA_REPORT_FIELD]["views"][index]
    depth, mask, corners, weights = rasterize(vertices, faces, index, view)
    xyz = np.zeros((*mask.shape, 3))
    xyz[mask] = (vertices[corners] * weights[..., None]).sum(axis=1)
    if contour_flow.FLOW in request:
        region = request[contour_flow.FLOW]
        center = np.asarray(region["center"], float)
        radius = float(region["radius"])
        if center.shape != (3,) or not np.isfinite(center).all() or not 0 < radius <= 2:
            raise ValueError("분석 중심과 반경(m)을 확인하세요.")
        selected = np.linalg.norm(xyz - center, axis=2) <= radius
        visible = cv2.erode(mask.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        visible &= (cv2.dilate(depth, None) - cv2.erode(depth, None)) < 20
        protected = np.zeros_like(mask)
        landmarks = region.get("protected", [])
        if not isinstance(landmarks, list) or len(landmarks) > 32:
            raise ValueError("보호 구체는 최대 32개입니다.")
        for landmark in landmarks:
            sphere = np.asarray(landmark, float)
            if sphere.shape != (4,) or not np.isfinite(sphere).all() or sphere[3] <= 0:
                raise ValueError("보호 기준점은 [x,y,z,반경]으로 지정하세요.")
            protected |= np.linalg.norm(xyz - sphere[:3], axis=2) <= sphere[3]
        analysis = contour_flow.inspect(depth, selected & visible, protected)
        if request.get("meshOnly") is True:
            analysis.update(view=index, yaw=view["yaw"], settingsHash=settings)
            return analysis
    relative, reference_mask, archive = read_reference(root, reference, index)
    shared = cv2.erode((mask & reference_mask).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
    shared &= (cv2.dilate(depth, None) - cv2.erode(depth, None)) < 20
    # 체형과 배율이 달라도 중앙 하체에서 정합하고 머리와 팔을 검증에 남긴다.
    low, high = np.percentile(vertices[:, 1], [0, 100])
    height = high - low
    calibration = shared & (xyz[..., 1] < low + .68 * height) & (abs(xyz[..., 0]) < .14 * height)
    local = request.get("local", False)
    if type(local) is not bool:
        raise ValueError("주변 편향 제거 여부를 확인하세요.")
    result = compare(relative, depth, shared, calibration, step, local)
    if contour_flow.FLOW in request:
        result.update(analysis)
        result[contour_flow.COMPARE] = contour_flow.compare_regions(depth, relative, selected & shared)
    result["local"] = local
    result.update(view=index, yaw=view["yaw"], stepMm=step, settingsHash=settings, archive=archive)
    return result
