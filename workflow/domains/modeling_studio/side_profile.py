"""전신에 맞춘 가람 측면 가이드와 검수본의 월드 실루엣을 읽기 전용으로 대조한다."""

from io import BytesIO
import json
from pathlib import Path
from urllib.parse import urlencode

import numpy as np
from PIL import Image

from . import head_silhouette, head_registration, symmetry_review, work_review
from .geometry import parse_binary_model
from .silhouette import collect_world_geometry

CALIBRATION = json.loads(Path(__file__).with_suffix(".json").read_text())
FIELD = CALIBRATION["query"]
COMPARE = "compareReviewId"
SETTINGS = "settings"
SAMPLES = "includeSamples"
VIEW_PATH = "/management/frame/modeling-studio/"
REGIONS = {"forehead": (155, 215), "bridge": (215, 280), "nose": (280, 324),
           "lips": (324, 365), "chin": (365, 408)}
WHITE_LIMIT = 245
MM = 1000


def capabilities():
    return dict(defaults=CALIBRATION["defaults"], ranges=CALIBRATION["ranges"],
                options=[COMPARE, SETTINGS, SAMPLES], regions=list(REGIONS), fixedHeadSilhouette=True, jawBoundary=True, napeReview=True, guideAngles=True, symmetry=True,
                retention=CALIBRATION["retention"], readOnly=True)


def parse_options(options):
    if not isinstance(options, dict) or options.keys() - {COMPARE, SETTINGS, SAMPLES}:
        raise ValueError("sideProfile 옵션을 확인하세요.")
    if type(options.get(SAMPLES, False)) is not bool:
        raise ValueError("includeSamples는 불리언입니다.")
    settings = options.get(SETTINGS, {})
    limits = CALIBRATION["ranges"]
    if not isinstance(settings, dict) or settings.keys() - limits.keys():
        raise ValueError("측면 가이드 설정 이름을 확인하세요.")
    for key, value in settings.items():
        low, high = limits[key]
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"{key} 값은 {low}~{high} 정수입니다.")
    return CALIBRATION["defaults"] | settings


def head_foreground(content):
    left, top, width, height = CALIBRATION["crop"]
    with Image.open(BytesIO(content)) as image:
        tile = image.crop((left, top, left + width, top + height)).convert("RGB")
    return np.asarray(tile).min(axis=2) < WHITE_LIMIT


def reference_rows(content, settings):
    """UI의 두상 확대 중심과 오프셋을 적용한 뒤 원화의 각 행을 월드 Y,Z(mm)로 옮긴다."""
    body, head = CALIBRATION["bodyFit"], CALIBRATION["headFit"]
    foreground = head_foreground(content)
    width = foreground.shape[1]
    guide = CALIBRATION["guide"]
    rows = np.arange(min(a for a, _ in REGIONS.values()), max(b for _, b in REGIONS.values()))
    local_y = guide["origin"][1] + (rows - guide["center"][1]) / guide["scale"]
    lines = foreground[np.rint(local_y).astype(int)]
    if not lines.any(axis=1).all():
        raise ValueError("두상 원화에서 측면 외곽을 찾을 수 없습니다.")
    local_x = width - 1 - lines[:, ::-1].argmax(axis=1)
    pivot_x, pivot_y = CALIBRATION["pivot"]
    zoom = settings["scale"] / 100
    u = head["left"] + head["scale"] * (pivot_x + (local_x - pivot_x) * zoom)
    v = head["top"] + head["scale"] * (pivot_y + (local_y - pivot_y) * zoom)
    y = MM * (body["height"] - (v - body["top"]) * body["metresPerPixel"]) + settings["vertical"]
    z = MM * (u - body["originX"]) * body["metresPerPixel"] + settings["horizontal"]
    return rows, y, z, foreground


def outer_depths(vertices, triangles, heights):
    """각 수평면과 삼각형 변의 교점 중 가장 앞선 Z를 구한다. 누락 행은 보간하지 않는다."""
    faces = vertices[triangles]
    faces = faces[(faces[:, :, 1].max(1) >= heights.min()) & (faces[:, :, 1].min(1) <= heights.max())]
    start = faces.reshape(-1, 3)
    end = np.roll(faces, -1, axis=1).reshape(-1, 3)
    rising = start[:, 1] < end[:, 1]
    # 한 방향으로만 연결된 경계 변도 포함한다.
    low = np.where(rising[:, None], start, end)
    high = np.where(rising[:, None], end, start)
    depths = []
    for height in heights:
        hit = (low[:, 1] <= height) & (height < high[:, 1])
        if not hit.any():
            raise ValueError("측면 검사 높이에 메시가 없습니다. 두상 배치를 확인하세요.")
        a = low[hit]
        delta = high[hit] - a
        depths.append(np.max(a[:, 2] + (height - a[:, 1]) * delta[:, 2] / delta[:, 1]))
    return np.asarray(depths)


def measure(root, key, entry, reference, content, settings, samples):
    data = work_review.read_asset(root, entry, work_review.MODEL)
    from . import garam_jaw

    model = parse_binary_model(data, readonly=True)
    vertices, triangles, _ = collect_world_geometry(model)
    rows, heights, targets, foreground = reference
    actual = outer_depths(vertices * MM, triangles, heights)
    error = actual - targets

    def sample(index):
        return dict(row=int(rows[index]), yMm=round(float(heights[index]), 3),
                    targetZMm=round(float(targets[index]), 3), modelZMm=round(float(actual[index]), 3),
                    moveZMm=round(float(-error[index]), 3))

    regions = {}
    for name, (first, stop) in REGIONS.items():
        selected = np.flatnonzero((rows >= first) & (rows < stop))
        distances = np.abs(error[selected])
        regions[name] = dict(maeMm=float(distances.mean()), peak=sample(selected[distances.argmax()]))
    query = urlencode(dict(project=root.name, review=key, **{FIELD: key}, **settings))
    guides = {name: sample(row - int(rows[0])) for name, row in CALIBRATION["heights"].items()
              if rows[0] <= row <= rows[-1]}
    result = dict(reviewId=key, sourceHash=entry[work_review.MODEL]["sha256"],
                  viewPath=VIEW_PATH + "?" + query, maeMm=float(np.abs(error).mean()),
                  regions=regions, guideRows=guides, rowCount=len(rows),
                  headSilhouette=head_silhouette.inspect(vertices, triangles, foreground, CALIBRATION))
    head_registration.attach(result, root, content, work_review.read_asset(root, entry, work_review.SIDE_BODY),
                             vertices, triangles, CALIBRATION)
    if garam_jaw.JAW in model.names:
        result[symmetry_review.FIELD] = symmetry_review.inspect(model)
        result["jawRig"] = garam_jaw.inspect_rig(model, result["headSilhouette"]["jawBoundary"])
    if samples:
        result["samples"] = [sample(i) for i in range(len(rows))]
    return result


def run(root, payload):
    options = payload[FIELD]
    settings = parse_options(options)
    entries = work_review.entries(root)
    keys = [payload.get(work_review.FIELD)]
    if COMPARE in options:
        keys.append(options[COMPARE])
    reports = []
    reference = None
    for key in keys:
        if not isinstance(key, str) or key not in entries:
            raise ValueError("등록된 측면 검수본을 지정하세요.")
        item = entries[key]
        for kind, digest in CALIBRATION["hashes"].items():
            if item.get(kind, {}).get("sha256") != digest:
                raise ValueError("가람 전신·두상 기준 시트가 연결된 검수본만 지원합니다.")
            content = work_review.read_asset(root, item, kind)
            if kind == work_review.SIDE_HEAD and reference is None:
                reference = reference_rows(content, settings)
                head_content = content
        reports.append(measure(root, key, item, reference, head_content, settings, options.get(SAMPLES, False)))
    result = dict(settings=settings, referenceHashes=CALIBRATION["hashes"], current=reports[0])
    if len(reports) == 2:
        result["headIoUChange"] = reports[0]["headSilhouette"]["iou"] - reports[1]["headSilhouette"]["iou"]
        result["crownReview"] = head_silhouette.compare_crown_rear(
            reports[0]["headSilhouette"], reports[1]["headSilhouette"], keys[1])
        result.update(previous=reports[1], improvementMm=reports[1]["maeMm"] - reports[0]["maeMm"])
    return result
