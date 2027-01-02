"""원화 셀 좌표에서 직접 뽑은 등고선의 높이만 변경한다. 3D 배치는 별도 단계다."""

import json
import tempfile
from pathlib import Path

import numpy as np
from skimage.measure import find_contours

from scripts import head_locked_spacing as lock

p = lock.p
head = p.head
SOURCE = head.trial.head_sheet.ARCHIVE
SHAPE_SHA = "bf00065467ffbbff2ee21f6fc7bcdef0ccc9aa730d7c1036ded37610683ba777"
ARCHIVE_SHA = "4ee94f229da679e41e077e7664e34816e57bd94d9976b0ee274201385dc12f06"
EDITS = "heights"
BASE = "base"
REVISION = "revision"
ALLOWED = {BASE, REVISION, EDITS, "project"}
VIEWS = {lock.FRONT_KEY: head.FRONT, "S": head.SIDE}
DENSITY = 100


def extract(field, mask, prefix):
    """고정 간격은 추출할 원시 깊이값만 정한다. 짧은 선과 열린 경계도 모두 보존한다."""
    valid = field[mask]
    if not valid.size or not np.isfinite(valid).all():
        raise ValueError("원화 깊이 누락")
    result = {}
    for tick in range(
        int(np.floor(valid.min() * DENSITY)) + 1, int(np.ceil(valid.max() * DENSITY))
    ):
        level = tick / DENSITY
        for index, path in enumerate(find_contours(field, level, mask=mask)):
            y, x = path.T
            height = np.full_like(x, level)
            key = f"{prefix}{tick}_{index}"
            result[key] = np.column_stack(
                (x, y, height) if prefix == lock.FRONT_KEY else (height, y, x)
            )
    if not result:
        raise ValueError("원화 등고선 없음")
    return result


def source(root):
    path, _ = head.load_source(root)
    if head.cache.digest(path) != ARCHIVE_SHA:
        raise ValueError("원화 깊이 파일 변경")
    curves = {}
    with np.load(path, allow_pickle=False) as data:
        for prefix, slot in VIEWS.items():
            curves.update(
                extract(
                    data[head.DEPTH][slot], data[head.MASK][slot].astype(bool), prefix
                )
            )
    if lock.signature(lock.fingerprints(curves)) != SHAPE_SHA:
        raise ValueError("원화 등고선 재추출 불일치")
    return curves


def axis(key):
    return 2 if key.startswith(lock.FRONT_KEY) else 0


def verify(original, candidate):
    if lock.fingerprints(candidate) != lock.fingerprints(original):
        raise ValueError("원화 등고선 좌표 또는 경로 변경")
    for prefix in VIEWS:
        layers = {}
        for key, line in original.items():
            if key.startswith(prefix):
                col = axis(key)
                layers.setdefault(line[0, col], []).append(candidate[key][0, col])
        previous = -np.inf
        for depth in sorted(layers):
            heights = layers[depth]
            if min(heights) <= previous:
                raise ValueError("레이어 순서 역전 또는 중첩")
            if depth in (min(layers), max(layers)) and any(z != depth for z in heights):
                raise ValueError("양 끝 레이어 이동")
            previous = max(heights)


def adjust(original, base, edits):
    verify(original, base)
    if not isinstance(edits, dict) or edits.keys() - original.keys():
        raise ValueError("원화 경로 ID 확인 필요")
    result = base.copy()
    for key, height in edits.items():
        if type(height) not in (int, float) or not np.isfinite(float(height)):
            raise ValueError("연결선마다 유한한 높이 하나만 허용합니다.")
        result[key] = base[key].copy()
        result[key][:, axis(key)] = height
    verify(original, result)
    return result


def run(root, payload):
    """원본을 매번 재추출하고 저장본 재검증이 끝난 뒤에만 검수 폴더를 공개한다."""
    if payload.keys() - ALLOWED:
        raise ValueError("원화 등고선은 heights 간격 조정만 지원합니다.")
    reviews = root / head.REVIEWS
    revision = payload.get(REVISION)
    base = payload.get(BASE, SOURCE)
    if (
        root.name != head.PROJECT
        or reviews.is_symlink()
        or not isinstance(revision, str)
        or not p.overlay.REVISION.fullmatch(revision)
    ):
        raise ValueError("프로젝트 또는 검수 번호 확인 필요")
    dest = reviews / revision
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    original = source(root)
    start = original
    if base != SOURCE:
        if not isinstance(base, str) or not p.overlay.REVISION.fullmatch(base):
            raise ValueError("잘못된 기준 번호")
        folder = reviews / base
        if folder.is_symlink() or (folder / p.TRACES).is_symlink():
            raise ValueError("연결 경로 불가")
        with np.load(folder / p.TRACES, allow_pickle=False) as data:
            start = dict(data)
    result = adjust(original, start, payload.get(EDITS, {}))
    with tempfile.TemporaryDirectory(dir=reviews) as tmp:
        staged = Path(tmp) / revision
        staged.mkdir()
        np.savez_compressed(staged / p.TRACES, **result)
        with np.load(staged / p.TRACES, allow_pickle=False) as data:
            saved = dict(data)
        verify(original, saved)
        if any(not np.array_equal(saved[key], line) for key, line in result.items()):
            raise ValueError("저장 높이 불일치")
        report = {
            "revision": revision,
            "base": base,
            "archiveHash": ARCHIVE_SHA,
            "verifiedHash": lock.signature(lock.fingerprints(saved)),
            "counts": {
                prefix: sum(k.startswith(prefix) for k in saved) for prefix in VIEWS
            },
            "depthStep": 1 / DENSITY,
            "heights": {
                k: float(v[0, axis(k)])
                for k, v in saved.items()
                if v[0, axis(k)] != original[k][0, axis(k)]
            },
            "sourceCoordinates": True,
            "neckVerified": False,
        }
        (staged / p.REPORT).write_text(json.dumps(report, indent=2, allow_nan=False))
        staged.rename(dest)
    return report
