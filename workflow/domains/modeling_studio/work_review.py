"""프로젝트 내부의 명시적으로 등록한 읽기 전용 검수본만 공개한다."""

import base64
import fcntl
import os
import tempfile
import hashlib
import json
import re

from . import display_glb
from .geometry import parse_binary_model
from .modeling import inspect_model_structure

# 독립 구형 안구와 속눈썹을 포함한 읽기 전용 검수본에만 여유를 둔다.
REVIEW_TRIANGLES = 550_000
INDEX = "studio-reviews.json"
FIELD = "reviewId"
MODEL = "model"
COMPARISON = "comparison"
ALLOWED = re.compile(r"(?:reviews/r\d+\.\d+|comparison-r\d+\.\d+(?:/[\w-]+)?)/[\w.-]+")
EVIDENCE = "shapeEvidence"
SHADED = "shadedComparison"
LID_SECTIONS = "lidSections"
IRIS_OPTICS = "irisOptics"
EYE_OPENING = "eyeOpening"
IRIS_FIT = "irisFit"
ORAL_POSES = "oralPoses"
EXPRESSIONS = "expressionPoses"
SILHOUETTE_VIEWS = "silhouetteViews"
COMBINED_POSES = "combinedPoses"
DENTAL_VIEWS = "dentalViews"
EAR_OUTLINES = "earOutlines"
VISIBLE_EAR_OUTLINES = "visibleEarOutlines"
EAR_SECTIONS = "earSections"
EAR_STRUCTURES = "earStructures"
YAW_COMPARISON = "yawComparison"
EAR_PLACEMENT = "earPlacement"
EAR_VOLUME = "earVolume"
EAR_CORRESPONDENCE = "earCorrespondence"
PRIMARY_CONTOURS = "primaryContours"
OVERLAY_LEVELS = "overlayLevels"
OVERLAY_BEFORE = "overlayBefore"
OVERLAY_GAPS = "overlayGaps"
OVERLAY_CONTACTS = "overlayContacts"
GUIDE_SCORES = "guideScores"
GUIDE_VIEW_COUNT = 5
GUIDE_REGION_COUNT = 8
FACE_OUTLINE_SCORES = "faceOutlineScores"
FACE_CONTOURS = "faceContours"
FACE_GUIDES = "faceGuides"
BODY_GUIDES = "bodyGuides"
SIDE_BODY = "sideBodySheet"
SIDE_HEAD = "sideHeadSheet"
CROWN_BASELINE = "crownBaseline"
OPTIONAL_IMAGES = (SIDE_BODY, SIDE_HEAD, FACE_CONTOURS, FACE_GUIDES, BODY_GUIDES, EAR_CORRESPONDENCE, OVERLAY_LEVELS, OVERLAY_BEFORE, OVERLAY_GAPS, OVERLAY_CONTACTS, PRIMARY_CONTOURS, EVIDENCE, SHADED, LID_SECTIONS, IRIS_OPTICS, IRIS_FIT, EYE_OPENING, ORAL_POSES, EXPRESSIONS, SILHOUETTE_VIEWS, COMBINED_POSES, DENTAL_VIEWS, EAR_OUTLINES, VISIBLE_EAR_OUTLINES, EAR_SECTIONS, EAR_STRUCTURES, EAR_PLACEMENT, EAR_VOLUME, YAW_COMPARISON)
LOCK = ".studio-reviews.lock"
SUFFIX = {MODEL: ".glb", COMPARISON: ".png", **dict.fromkeys(OPTIONAL_IMAGES, ".png")}


def entries(root):
    path = root / INDEX
    if path.is_symlink() or not path.is_file():
        return {}
    return json.loads(path.read_text())


def catalog(root):
    return [dict(id=key, label=item["label"]) for key, item in entries(root).items()]


def read_asset(root, item, kind):
    path = item[kind]["path"]
    if not ALLOWED.fullmatch(path) or not path.endswith(SUFFIX[kind]):
        raise ValueError("허용되지 않은 검수 경로입니다.")
    file = root / path
    if file.resolve() != root.resolve() / path or not file.is_file():
        raise ValueError("검수 파일 위치를 확인하세요.")
    data = file.read_bytes()
    if hashlib.sha256(data).hexdigest() != item[kind]["sha256"]:
        raise ValueError("검수 파일이 변경됐습니다. 검수 목록을 갱신하세요.")
    return data


def validate_guide_scores(item):
    """전신 구조선 시트와 같은 순서의 백분율만 UI에 전달한다."""
    if FACE_OUTLINE_SCORES in item:
        values = item[FACE_OUTLINE_SCORES]
        if FACE_GUIDES not in item or not isinstance(values, list) or len(values) != GUIDE_VIEW_COUNT:
            raise ValueError("얼굴 구조선과 5시점 외곽 점수가 필요합니다.")
        if not all(type(x) in (int, float) and 0 <= x <= 100 for x in values):
            raise ValueError("두상 외곽 점수는 0~100 사이여야 합니다.")
    if GUIDE_SCORES not in item:
        return
    rows = item[GUIDE_SCORES]
    if BODY_GUIDES not in item or not isinstance(rows, list) or len(rows) != GUIDE_VIEW_COUNT:
        raise ValueError("전신 구조선과 5시점 점수가 필요합니다.")
    for row in rows:
        if not isinstance(row, list) or len(row) != GUIDE_REGION_COUNT:
            raise ValueError("시점별 8개 구간 점수가 필요합니다.")
        if not all(type(x) in (int, float) and 0 <= x <= 100 for x in row):
            raise ValueError("구간 점수는 0~100 사이여야 합니다.")


def load(root, key):
    if not isinstance(key, str) or key not in (items := entries(root)):
        raise ValueError("등록된 작업 검수본을 선택하세요.")
    item = items[key]
    data = display_glb.compact(read_asset(root, item, MODEL))
    image = read_asset(root, item, COMPARISON)
    model = parse_binary_model(data, readonly=True)
    result = dict(
        reviewId=key,
        label=item["label"],
        meanIoU=item["meanIoU"],
        structure=inspect_model_structure(model, triangle_limit=REVIEW_TRIANGLES),
        data=base64.b64encode(data).decode(),
        comparison=base64.b64encode(image).decode(),
        sha256=hashlib.sha256(data).hexdigest(),
        sourceHash=item[MODEL]["sha256"],
    )

    validate_guide_scores(item)
    if FACE_OUTLINE_SCORES in item:
        result[FACE_OUTLINE_SCORES] = item[FACE_OUTLINE_SCORES]
    if GUIDE_SCORES in item:
        result[GUIDE_SCORES] = item[GUIDE_SCORES]
    from . import side_profile, head_silhouette, head_registration, symmetry_review
    from .silhouette import collect_world_geometry

    calibrated = all(item.get(field, {}).get("sha256") == digest
                     for field, digest in side_profile.CALIBRATION["hashes"].items())
    for kind in OPTIONAL_IMAGES:
        if kind in item:
            content = read_asset(root, item, kind)
            result[kind] = base64.b64encode(content).decode()
            if kind == SIDE_HEAD and calibrated:
                vertices, triangles, _ = collect_world_geometry(model)
                foreground = side_profile.head_foreground(content)
                result["headSilhouette"] = head_silhouette.inspect(
                    vertices, triangles, foreground,
                    side_profile.CALIBRATION, preview=True,
                )
                from . import garam_jaw

                result["jawRig"] = garam_jaw.inspect_rig(model, result["headSilhouette"]["jawBoundary"])
                result[symmetry_review.FIELD] = symmetry_review.inspect(model)
                head_registration.attach(result, root, content, read_asset(root, item, SIDE_BODY),
                                         vertices, triangles, side_profile.CALIBRATION, preview=True)
    if calibrated and CROWN_BASELINE in item:
        baseline = item[CROWN_BASELINE]
        previous = items.get(baseline)
        if not previous or any(previous.get(field, {}).get("sha256") != digest
                               for field, digest in side_profile.CALIBRATION["hashes"].items()):
            raise ValueError("동일한 전신·두상 시트의 비교 기준본을 확인하세요.")
        source = parse_binary_model(read_asset(root, previous, MODEL), readonly=True)
        vertices, triangles, _ = collect_world_geometry(source)
        prior = head_silhouette.inspect(vertices, triangles, foreground, side_profile.CALIBRATION)
        report = result["headSilhouette"]
        report["crownReview"] = head_silhouette.compare_crown_rear(report, prior, baseline)
    return result


def register(root, additions):
    """로컬 검수 도구가 완성된 파일을 한 번에 등록한다. 기존 모델과 비교표는 교체하지 않는다."""
    index = root / INDEX
    with os.fdopen(
        os.open(root / LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600), "r+"
    ) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if index.is_symlink():
            raise ValueError("검수 목록에 링크를 사용할 수 없습니다.")
        current = entries(root)
        for key, item in additions.items():
            validate_guide_scores(item)
            if not key or not item["label"] or not 0 <= item["meanIoU"] <= 1:
                raise ValueError("검수 ID와 이름, 실루엣을 확인하세요.")
            if key in current and any(
                item.get(k) != v for k, v in current[key].items()
            ):
                raise ValueError("동일 ID의 검수 자료를 덮어쓸 수 없습니다.")
            for kind in SUFFIX:
                if kind not in OPTIONAL_IMAGES or kind in item:
                    payload = read_asset(root, item, kind)
                    if kind == MODEL:
                        display = display_glb.compact(payload)
                        inspect_model_structure(parse_binary_model(display, readonly=True), triangle_limit=REVIEW_TRIANGLES)
            current[key] = item
        with tempfile.NamedTemporaryFile(mode="w", dir=root, delete=False) as tmp:
            try:
                json.dump(current, tmp, ensure_ascii=False, indent=2, allow_nan=False)
                tmp.flush()
                os.fsync(tmp.fileno())
                os.replace(tmp.name, index)
            finally:
                if os.path.exists(tmp.name):
                    os.unlink(tmp.name)
