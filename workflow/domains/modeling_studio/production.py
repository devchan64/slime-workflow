"""같은 프로젝트의 기준 마스크를 한 번만 만들고 직전본과 후보를 대조한다."""
import hashlib
import json

from . import camera_fit, frozen_review, jawline, motion_review
from .contract import SILHOUETTE_TARGET_IOU
from .geometry import parse_binary_model

FIELD = "productionReview"
REGIONS_FILE = "regions.json"
REFERENCE_KIND = "reference"
POSES = "poses"
MAX_POSES = 3
EDITABLE_PART = "editablePart"
OPTIONS = {"baseline", "compareTo", "regions", POSES, EDITABLE_PART, jawline.FIELD}
PROTECTED_TABLES = ("nodes", "skins", "animations", "materials", "textures", "images", "scenes")
APPEND_ONLY_TABLES = ("accessors", "bufferViews")


def verify_isolated_edit(before, after, editable):
    """기존 버퍼와 본·동작, 대상 이외의 메시 참조를 보존하는 추가 기록 방식만 통과시킨다."""
    source = list(before.collect_mesh_parts())
    target = list(after.collect_mesh_parts())
    if type(editable) is not int or not 0 <= editable < len(source):
        raise ValueError("편집을 허용할 부위 번호를 확인하세요.")
    if len(source) != len(target) or not after.binary.startswith(before.binary):
        raise ValueError("원래 메시 수 또는 기존 바이너리가 변경됐습니다.")
    for key in PROTECTED_TABLES:
        if before.document.get(key) != after.document.get(key):
            raise ValueError(f"보호 대상이 변경됐습니다. {key}")
    for key in APPEND_ONLY_TABLES:
        original = before.document[key]
        if original != after.document[key][:len(original)]:
            raise ValueError(f"기존 데이터 참조가 변경됐습니다. {key}")
    for index, (old, new) in enumerate(zip(source, target, strict=True)):
        if old[0] != new[0] or (index != editable and old[1] != new[1]):
            raise ValueError(f"편집 범위 밖의 부위가 변경됐습니다. {index}")



def motion_plan(model):
    """실제 키 시간의 합집합을 사용해 검사 누락 없이 요청 구간을 나눈다."""
    clips = []
    for index, animation in enumerate(model.document.get("animations", [])):
        try:
            count, *_ = motion_review.sample_clip(model, dict(clip=index, end=1))
        except ValueError as error:
            clips.append(dict(clip=index, error=str(error)))
            continue
        limit = motion_review.MAX_FRAMES
        windows = [dict(clip=index, start=start, end=min(start + limit, count))
                   for start in range(0, count, limit)]
        clips.append(dict(clip=index, name=animation.get("name"), keys=count, windows=windows))
    return clips


def check_poses(model, poses):
    """지정한 위험 자세만 검사한다. 전체 클립 검사를 대신하지 않는다."""
    if not isinstance(poses, list) or len(poses) > MAX_POSES:
        raise ValueError("빠른 검수는 최대 세 자세까지 지정하세요.")
    reports = []
    for pose in poses:
        if not isinstance(pose, dict) or set(pose) != {"clip", "key"} or type(pose["key"]) is not int:
            raise ValueError("클립 번호와 검사할 키 번호를 지정하세요.")
        request = dict(clip=pose["clip"], start=pose["key"], end=pose["key"] + 1)
        report = motion_review.review(model, request)
        reports.append(dict(clip=pose["clip"], flagged=bool(report["flaggedKeys"]), frame=report["frames"][0]))
    return reports


def region_changes(before, after):
    changes = []
    for old, new in zip(before["views"], after["views"], strict=True):
        for name, current in new["regions"].items():
            previous = old["regions"][name]
            start = previous["meanAbsPx"] if previous else None
            end = current["meanAbsPx"] if current else None
            delta = None if start is None or end is None else end - start
            changes.append(dict(view=new["view"], region=name, beforePx=start, afterPx=end, deltaPx=delta,
                                beforeIoU=previous.get("iou") if previous else None,
                                afterIoU=current.get("iou") if current else None))
    return changes


def resolve_regions(root, options):
    if "regions" in options:
        return options["regions"]
    inputs = root / frozen_review.INPUTS
    path = inputs / REGIONS_FILE
    if inputs.is_symlink() or path.is_symlink():
        raise ValueError("측정 창 경로에 링크를 사용할 수 없습니다.")
    return json.loads(path.read_bytes()) if path.is_file() else {}


def review(root, candidate, options, previous, read_model, read_fit):
    """저장된 정합 리비전 또는 프로젝트 고정 입력을 사용한다. 쓰기와 채택은 하지 않는다."""
    if not isinstance(options, dict) or set(options) - OPTIONS:
        raise ValueError("제작 검수 설정을 확인하세요.")
    regions = resolve_regions(root, options)
    if "baseline" in options:
        revision = options["baseline"]
        source, reference, views = read_fit(root, revision)
    else:
        record, source, reference, _ = frozen_review.load_inputs(root, read_model)
        revision = record["revision"]
        views = record[camera_fit.CAMERA_REPORT_FIELD]["views"]
    compare_to = options.get("compareTo", previous or revision)
    if type(compare_to) is not int or compare_to < 1:
        raise ValueError("비교 리비전은 양의 정수로 지정하세요.")
    original = source if compare_to == revision else read_model(root, compare_to)
    masks = frozen_review.aligned_masks(parse_binary_model(source), reference)
    model = parse_binary_model(candidate)
    if EDITABLE_PART in options:
        verify_isolated_edit(parse_binary_model(original), model, options[EDITABLE_PART])
    after = frozen_review.measure(model, masks, views, regions)
    before = after if original == candidate else frozen_review.measure(
        parse_binary_model(original), masks, views, regions
    )
    settings = [views, regions]
    extra = {}
    if jawline.FIELD in options:
        spec = options[jawline.FIELD]
        extra[jawline.FIELD] = jawline.compare(parse_binary_model(original), model, views, spec)
        settings.append(spec)
    configuration = json.dumps(settings, sort_keys=True, allow_nan=False).encode()
    return dict(
        baseline=revision, compareTo=compare_to, **extra,
        baselineHash=hashlib.sha256(source).hexdigest(),
        referenceHash=hashlib.sha256(reference).hexdigest(),
        configurationHash=hashlib.sha256(configuration).hexdigest(),
        beforeHash=hashlib.sha256(original).hexdigest(),
        afterHash=hashlib.sha256(candidate).hexdigest(),
        beforeMean=before["mean"], afterMean=after["mean"],
        silhouetteFloorMet=after["mean"] >= SILHOUETTE_TARGET_IOU,
        views=[dict(view=new["view"], before=old["iou"], after=new["iou"])
               for old, new in zip(before["views"], after["views"], strict=True)],
        regions=region_changes(before, after), motionPlan=motion_plan(model),
        poseChecks=check_poses(model, options.get(POSES, [])),
    )
