"""메시와 독립적으로 정면 원화 좌표를 고정한 뒤 후면·측면 깊이를 다시 표본화한다."""

import argparse
import json
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_erosion, map_coordinates

from scripts import ear_primary_review as review
from scripts import ear_rear_levels as levels
from workflow.domains.modeling_studio import frozen_review

ARCHIVE = "mapped-reference.npz"
CHART = "reference-contours.png"
REPORT = "mapping.json"
MAPPING_FIELDS = ("depth", "mask", "x", "y")


CACHE_RECORD = "mapping-source.json"
MAPPING_VERSION = 1


def identity(depth_bytes, archive_bytes):
    """원화 해시와 추정 모델은 깊이 원본에 포함된다. 기준점과 매핑 규칙도 별도로 고정한다."""
    return {
        "version": MAPPING_VERSION,
        "depthHash": sha256(depth_bytes).hexdigest(),
        "archiveHash": sha256(archive_bytes).hexdigest(),
        "sideAnchors": np.asarray(review.ANCHORS).tolist(),
        "earSearch": list(review.SEARCH),
        "mapperHash": sha256(Path(__file__).read_bytes()).hexdigest(),
    }


def load_fields(root, mapped=None):
    inputs = root / review.trial.INPUTS
    sheet = review.trial.head_sheet
    raw = (inputs / review.trial.DEPTH / sheet.ARCHIVE).read_bytes()
    source = (inputs / frozen_review.REFERENCE).read_bytes()
    saved = mapped.read_bytes() if mapped is not None else None
    record = identity(raw, saved or b"")
    if (
        mapped is not None
        and json.loads(mapped.with_name(CACHE_RECORD).read_text()) != record
    ):
        raise ValueError("매핑 캐시의 입력, 좌표 설정 또는 결과 해시가 다릅니다.")
    return _fields(
        inputs.resolve(), sha256(source).digest(), raw, saved, json.dumps(record)
    )


@lru_cache(maxsize=1)
def _fields(inputs, source_hash, raw, saved, signature):
    """같은 프로세스의 연속 후보에서만 읽기 전용 정합 결과를 공유한다."""
    sheet = review.trial.head_sheet
    with np.load(BytesIO(raw)) as data:
        if bytes.fromhex(str(data[sheet.SOURCE_HASH])) != source_hash:
            raise ValueError("원화 해시 불일치")
        sheet.validate_full_sheet(inputs / frozen_review.REFERENCE, data)
        masks = data[sheet.MASKS].astype(bool)
        depths = data[sheet.DEPTHS] if saved is None else None
    fields = np.zeros_like(masks, dtype=float)
    valid = np.zeros_like(masks)
    if saved is not None:
        with np.load(BytesIO(saved)) as archive:
            for slot in review.VIEWS:
                fields[slot] = archive[f"{MAPPING_FIELDS[0]}{slot}"]
                valid[slot] = archive[f"{MAPPING_FIELDS[1]}{slot}"]
    else:
        for slot in review.VIEWS:
            mask, depth = masks[slot], depths[slot]
            if slot == review.REAR:
                mask, depth = mask[:, ::-1], depth[:, ::-1]
            fields[slot], valid[slot], *_ = remap(
                masks[review.FRONT], mask, depth, slot
            )
    fields[~valid] = 0
    for array in (fields, valid):
        array[review.REAR] = array[review.REAR, :, ::-1].copy()
    for array in (fields, valid, masks):
        array.setflags(write=False)
    return fields, valid, masks


def validate_mapping(root, archive=None):
    """두상 원화의 전체 셀에서 만든 깊이만 허용하고 저장된 좌표와 깊이를 재현한다."""
    inputs = root / review.trial.INPUTS
    sheet = review.trial.head_sheet
    with np.load(inputs / review.trial.DEPTH / sheet.ARCHIVE) as raw:
        sheet.validate_full_sheet(inputs / frozen_review.REFERENCE, raw)
        if archive is None:
            return
        masks, depths = raw[sheet.MASKS], raw[sheet.DEPTHS]
    with np.load(archive) as saved:
        for slot in review.VIEWS:
            mask, depth = masks[slot], depths[slot]
            if slot == review.REAR:
                mask, depth = mask[:, ::-1], depth[:, ::-1]
            fields = remap(masks[review.FRONT], mask, depth, slot)
            for key, expected in zip(MAPPING_FIELDS, fields[:4], strict=True):
                if not np.array_equal(saved[f"{key}{slot}"], expected, equal_nan=True):
                    raise ValueError(f"전체 두상 깊이 매핑 불일치 {slot} {key}")


def anchors(mask, slot):
    rows = np.flatnonzero(mask.any(1))
    ear = review.outline(mask, slot)[0]
    return np.array([rows[0], ear[0], ear[-1], rows[-1]])


def remap(front, mask, depth, slot):
    """입력 후면은 한 번 반전된 상태다. 측면의 수평 좌표는 원본 그대로 유지한다."""
    if (
        slot not in review.VIEWS
        or front.shape != mask.shape
        or depth.shape != mask.shape
    ):
        raise ValueError("기본 방향과 크기를 확인하세요.")
    source = anchors(mask, slot)
    target = anchors(front, review.FRONT)
    if np.any(np.diff(source) <= 0) or np.any(np.diff(target) <= 0):
        raise ValueError("기준 높이가 뒤집혔습니다.")
    y, x = np.indices(front.shape, dtype=float)
    sy = np.interp(y, target, source)
    sx = x.copy()
    if slot == review.REAR:

        def span(field):
            return field.argmax(1), field.shape[1] - 1 - field[:, ::-1].argmax(1)

        left, right = span(front)
        a, b = span(mask)
        # 귀가 시작하거나 끝나는 경계에서 두상과 귀의 폭을 섞지 않는다.
        row = np.rint(sy[:, 0]).astype(int)
        row[: target[1]] = np.minimum(row[: target[1]], source[1] - 1)
        row[target[2] + 1 :] = np.maximum(row[target[2] + 1 :], source[2] + 1)
        fraction = (x - left[:, None]) / np.maximum(1, right - left)[:, None]
        sx = a[row, None] + fraction * (b[row] - a[row])[:, None]
    in_range = (y >= target[0]) & (y <= target[-1])
    valid = mask & np.isfinite(depth)
    support = map_coordinates(valid.astype(float), [sy, sx], order=1)
    sampled = map_coordinates(
        np.where(valid, depth, 0.0).astype(float), [sy, sx], order=1
    )
    keep = in_range & (support > 0.5)
    if slot != review.SIDE:
        keep &= front
    if np.any(np.diff(sx, axis=1)[keep[:, 1:] & keep[:, :-1]] <= 0):
        raise ValueError("가로 좌표 역전")
    return (
        np.divide(sampled, support, out=np.full_like(sampled, np.nan), where=keep),
        keep,
        sx,
        sy,
        source,
        target,
    )


def run(root, out):
    validate_mapping(root)
    sheet = Image.new("RGB", (1242, 456), "#142333")
    pen = ImageDraw.Draw(sheet)
    stats = {}
    arrays = {}
    with np.load(
        root
        / review.trial.INPUTS
        / review.trial.DEPTH
        / review.trial.head_sheet.ARCHIVE
    ) as data:
        front = data[review.trial.MASK][review.FRONT].astype(bool)
        for i, (slot, (name, _)) in enumerate(review.VIEWS.items()):
            mask = data[review.trial.MASK][slot].astype(bool)
            depth = data[review.trial.DEPTH][slot]
            if slot == review.REAR:
                mask, depth = mask[:, ::-1], depth[:, ::-1]
            field, keep, sx, sy, source, target = remap(front, mask, depth, slot)
            inner = binary_erosion(keep, iterations=2)
            values, traces = levels.levels(field, inner)
            tone = np.where(keep, np.clip(65 + values * 115, 30, 210), 14).astype(
                np.uint8
            )
            rgb = np.repeat(tone[:, :, None], 3, 2)
            for j, line in enumerate(traces):
                rgb[line] = (255, 203, 45) if j == 4 else (63, 218, 213)
            rgb[keep & ~binary_erosion(keep)] = (255, 245, 170)
            sheet.paste(Image.fromarray(rgb), (414 * i, 36))
            pen.text((414 * i + 10, 10), name, fill="white")
            stats[slot] = {
                "source": source.tolist(),
                "front": target.tolist(),
                "valid": int(keep.sum()),
                "maxYShift": float(
                    abs(sy[keep] - np.indices(front.shape)[0][keep]).max()
                ),
            }
            arrays.update(
                {
                    f"depth{slot}": field,
                    f"mask{slot}": keep,
                    f"x{slot}": sx,
                    f"y{slot}": sy,
                }
            )
    out.mkdir(exist_ok=False)
    sheet.save(out / CHART)
    np.savez_compressed(out / ARCHIVE, **arrays)
    (out / REPORT).write_text(json.dumps(stats, indent=2))
    validate_mapping(root, out / ARCHIVE)
    raw = (
        root
        / review.trial.INPUTS
        / review.trial.DEPTH
        / review.trial.head_sheet.ARCHIVE
    ).read_bytes()
    record = identity(raw, (out / ARCHIVE).read_bytes())
    (out / CACHE_RECORD).write_text(json.dumps(record, indent=2))
    print(stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    run(**vars(parser.parse_args()))
