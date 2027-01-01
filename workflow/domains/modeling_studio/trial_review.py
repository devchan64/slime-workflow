"""로컬 두상 강도 후보를 다시 생성해 검수 목록에만 추가한다."""

import argparse
import hashlib
import json
import re
from pathlib import Path

import cv2
import numpy as np

from .contract import SILHOUETTE_TARGET_IOU
from . import (
    candidate_batch,
    depth_contours,
    head_sheet,
    region_trial,
    shape_evidence,
    surface,
    work_review,
)

INPUTS = "inputs"
VIEWS = "views.json"
DEPTH = "depth"
RGB = "rgb"
MASK = "mask"
SLOT = "slot"
SAFE = "safeToApply"
REPORT = "report.json"
REVISION = re.compile(r"r[0-9]{2}[.][1-9][0-9]*")
NAME = re.compile(r"[a-z][a-z0-9-]{0,39}")
GROUP = "comparison-"
PNG = ".png"
VIEW_COUNT = head_sheet.COLUMNS * head_sheet.ROWS


def assembled(blob):
    model = surface.parse_binary_model(blob, readonly=True)
    vertices, triangles, colors = [], [], []
    offset = 0
    for index, _ in enumerate(model.collect_mesh_parts()):
        p, f, c, _ = shape_evidence.bind_geometry(blob, index)
        if c is None:
            raise ValueError("정점색이 있는 두상만 비교할 수 있습니다.")
        vertices.append(p)
        triangles.append(f + offset)
        colors.append(c)
        offset += len(p)
    return np.vstack(vertices), np.vstack(triangles), np.vstack(colors)


def compare(blob, inputs):
    views = json.loads((inputs / VIEWS).read_text())
    if [v[SLOT] for v in views] != list(range(VIEW_COUNT)):
        raise ValueError("고정 카메라 8방향 순서를 확인하세요.")
    with np.load(inputs / DEPTH / head_sheet.ARCHIVE) as sheet:
        rgb, masks = sheet[RGB], sheet[MASK].astype(bool)
    p, f, c = assembled(blob)
    normals = surface.calculate_vertex_normals(p, f)
    scores = []
    rows = []
    for slot, view in enumerate(views):
        _, mask, _, shades, corners, weights = shape_evidence.project(p, f, slot, view, normals=normals)
        start = (len(mask) - head_sheet.SIZE) // 2
        crop = slice(start, start + head_sheet.SIZE)
        ref = masks[slot]
        if not ref.any() or ref.shape != mask[crop].shape or not mask[crop].any():
            raise ValueError("두상 원화와 렌더 범위를 확인하세요.")
        scores.append(float((ref & mask[crop]).sum() / (ref | mask[crop]).sum()))
        gray = np.full((*mask.shape, 3), 255, np.uint8)
        color = gray.copy()
        gray[mask] = shades[mask].mean(axis=1, keepdims=True)
        color[mask] = (c[corners] * weights[:, :, None]).sum(axis=1).clip(0, 255)
        rows.append(np.hstack([rgb[slot], gray[crop], color[crop]]))
    ok, encoded = cv2.imencode(PNG, np.vstack(rows)[:, :, ::-1])
    if not ok:
        raise ValueError("비교표를 인코딩하지 못했습니다.")
    return scores, encoded.tobytes()


def store_file(root, path, data):
    """동일한 재시도만 허용하며 중간 산출물은 목록 등록 전까지 비공개다."""
    if path.resolve() != root.resolve() / path.relative_to(root):
        raise ValueError("검수 파일에 링크를 사용할 수 없습니다.")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as file:
            file.write(data)
    except FileExistsError:
        if path.read_bytes() != data:
            raise ValueError("이미 다른 검수 자료가 있습니다.")
    return dict(
        path=str(path.relative_to(root)), sha256=hashlib.sha256(data).hexdigest()
    )


def prepare(root, request, revision, name):
    if not REVISION.fullmatch(revision) or not NAME.fullmatch(name):
        raise ValueError("검수 번호와 후보 이름을 확인하세요.")
    source = work_review.read_asset(
        root, work_review.entries(root)[request[work_review.FIELD]], work_review.MODEL
    )
    spec = request[candidate_batch.FIELD][name]
    preview = candidate_batch.screen(
        source, {**request, candidate_batch.FIELD: {name: spec}}
    )
    measured = preview["candidates"][name]
    if "error" in measured:
        raise ValueError(measured["error"])
    part = request[candidate_batch.PART]
    points, faces, _, _ = shape_evidence.bind_geometry(source, part)
    trial = region_trial.RegionTrial(points, **request[region_trial.TEMPLATE])
    edit = trial.expand(spec)
    output, report = surface.preview(
        source, dict(sourceHash=preview[candidate_batch.SOURCE_HASH], edits=[edit])
    )
    if not report[SAFE]:
        raise ValueError("전체 미리보기 검사에 실패했습니다.")
    actual, indices, _, _ = shape_evidence.bind_geometry(output, part)
    trial.verify(actual)
    if not np.array_equal(faces, indices):
        raise ValueError("메시 연결이 변경됐습니다.")
    scores, png = compare(output, root / INPUTS)
    mean = float(np.mean(scores))
    if mean < SILHOUETTE_TARGET_IOU:
        raise ValueError("실루엣 평균이 하한 미만입니다.")
    folder = root / (GROUP + revision) / name
    record = dict(
        label=f"두상 · {revision} · {name}",
        meanIoU=mean,
        model=store_file(
            root,
            folder / (work_review.MODEL + work_review.SUFFIX[work_review.MODEL]),
            output,
        ),
        comparison=store_file(root, folder / (work_review.COMPARISON + PNG), png),
    )
    summary = dict(
        request=request,
        selected=name,
        screen=measured,
        preview=report,
        iou=scores,
        review=record,
    )
    store_file(
        root,
        folder / REPORT,
        json.dumps(summary, ensure_ascii=False, allow_nan=False, indent=2).encode(),
    )
    return record


def publish(root, request, revision, names):
    """모든 후보가 통과한 뒤 한 번만 목록을 변경한다. 등록 모델은 변경하지 않는다."""
    if not names or len(set(names)) != len(names):
        raise ValueError("중복 없는 후보를 선택하세요.")
    records = {
        f"{revision}-{name}": prepare(root, request, revision, name) for name in names
    }
    work_review.register(root, records)
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("request", type=Path)
    parser.add_argument("revision")
    parser.add_argument("names", nargs="+")
    args = parser.parse_args()
    print(
        publish(
            args.project,
            json.loads(args.request.read_text()),
            args.revision,
            args.names,
        )
    )
