"""가람 턱 보정 재현과 검수 등록. 명시한 새 번호에만 저장한다."""

import hashlib
import json
from io import BytesIO

from PIL import Image, ImageDraw

from . import depth_contours, garam_jaw, geometry, head_silhouette, side_profile, trial_review, work_review

MODEL_FILE = "garam.glb"
SHEET_FILE = "views.png"
REPORT_FILE = "metrics.json"
PNG = "PNG"


def comparison(content, reports):
    """원화에서 같은 위치의 추정선과 누락 단면을 전후로 비교한다."""
    left, top, _, _ = side_profile.CALIBRATION["crop"]
    with Image.open(BytesIO(content)) as image:
        tile = image.crop((left + 150, top + 330, left + 310, top + 486)).convert("RGB")
    result = Image.new("RGB", (960, 508), (18, 35, 48))
    draw = ImageDraw.Draw(result)
    for index, (label, report) in enumerate(reports):
        offset = index * 480
        result.paste(tile.resize((480, 468), Image.Resampling.LANCZOS), (offset, 40))
        draw.text((offset + 18, 14), f"{label}    MAE {report['maeMm']:.2f} mm", fill="white")
        previous = None
        for sample in report["samples"]:
            x = offset + (sample["u"] - 150) * 3
            y = 40 + (sample["referenceV"] - 330) * 3
            draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill=(0, 105, 100))
            if sample["modelV"] is None:
                previous = None
                draw.ellipse((x - 6, y - 6, x + 6, y + 6), outline="yellow", width=2)
                continue
            point = (x, 40 + (sample["modelV"] - 330) * 3)
            if previous is not None:
                draw.line((previous, point), fill=(175, 0, 72), width=3)
            previous = point
    buffer = BytesIO()
    result.save(buffer, format=PNG)
    return buffer.getvalue()


def register(root, key, source, binary, sheet, report):
    folder = root / depth_contours.REVIEWS
    if folder.is_symlink():
        raise ValueError("검수 폴더 연결을 사용할 수 없습니다.")
    target = folder / key
    if key in work_review.entries(root) or target.exists() or target.is_symlink():
        raise ValueError("새 검수 번호를 지정하세요.")
    target.mkdir()
    written = []

    def write(name, data):
        path = target / name
        with path.open("xb") as stream:
            written.append(path)
            stream.write(data)
        return dict(path=str(path.relative_to(root)), sha256=hashlib.sha256(data).hexdigest())

    try:
        item = {kind: source[kind] for kind in side_profile.CALIBRATION["hashes"]}
        item.update(label=f"가람 턱선과 하악 리그 · {key}", meanIoU=report["headSilhouette"]["iou"],
                    model=write(MODEL_FILE, binary), comparison=write(SHEET_FILE, sheet))
        write(REPORT_FILE, json.dumps(report, indent=2, allow_nan=False).encode())
        work_review.register(root, {key: item})
    except Exception:
        if key not in work_review.entries(root):
            for path in written:
                path.unlink(missing_ok=True)
            target.rmdir()
        raise


def run(root, key=None):
    if key is not None and (not isinstance(key, str) or not trial_review.REVISION.fullmatch(key)):
        raise ValueError("검수 번호는 rYY.N 형식입니다.")
    source = work_review.entries(root).get(garam_jaw.SOURCE)
    calibration = side_profile.CALIBRATION
    if not source or any(source.get(k, {}).get("sha256") != h for k, h in calibration["hashes"].items()):
        raise ValueError("r27.16의 전신·두상 원화 등록을 확인하세요.")
    work_review.read_asset(root, source, work_review.SIDE_BODY)
    content = work_review.read_asset(root, source, work_review.SIDE_HEAD)
    original = work_review.read_asset(root, source, work_review.MODEL)
    binary = garam_jaw.build(original, calibration)
    model = geometry.parse_binary_model(binary, readonly=True)
    vertices, faces, _ = side_profile.collect_world_geometry(model)
    before, _, _ = side_profile.collect_world_geometry(geometry.parse_binary_model(original, readonly=True))
    head = head_silhouette.inspect(vertices, faces, side_profile.head_foreground(content), calibration)
    boundary = head["jawBoundary"]
    rig = garam_jaw.inspect_rig(model, boundary)
    normals = garam_jaw.face_vectors(before, faces)
    reversed_count = int(((normals * garam_jaw.face_vectors(vertices, faces)).sum(axis=1) <= 0).sum())
    if reversed_count or not rig or not rig["passed"] or not head["retention"]["passed"]:
        raise ValueError("턱 본과 측면 유지 기준 또는 면 방향 검사를 통과하지 못했습니다.")
    report = dict(sourceHash=garam_jaw.SOURCE_HASH, candidateHash=hashlib.sha256(binary).hexdigest(),
                  reviewId=key, headSilhouette=head, jawRig=rig, reversedFaces=reversed_count)
    if key is not None:
        prior = garam_jaw.jaw_boundary.inspect(before, faces, calibration)
        sheet = comparison(content, [(garam_jaw.SOURCE, prior), (key, boundary)])
        register(root, key, source, binary, sheet, report)
    return report
