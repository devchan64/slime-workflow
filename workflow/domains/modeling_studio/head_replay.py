"""r27.1 원화의 깊이 캐시에서 두상과 독립 안구를 재생성한다. 등록본은 읽거나 쓰지 않는다."""

import hashlib
import time
from pathlib import Path

import numpy as np

from . import (
    mannequin_head as head,
    mannequin_pinna as pinna,
    mannequin_socket as socket,
    surface,
)

RESTORE_INPUTS = {
    pinna.OPEN_CONCHA_HASH: pinna.BLENDED_LOBE_HASH,
    pinna.INNER_FOLD_HASH: pinna.ROUNDED_HELIX_HASH,
    pinna.CONCHA_HASH: pinna.EAR_LAYER_HASH,
}
LAST_HEAD_STAGE = 44
SPLIT_HASH = "7669070a5fcf37d7295af7c77fb99336a807a5c56929c2acf1572c14eb5d22da"


def _apply_draft(blob, request):
    """고정 레시피의 단일 변위만 적용한다. 색과 표면의 기록 순서도 해시에 포함된다."""
    (edit,) = request["edits"]
    if edit["operation"] != surface.DISPLACE or edit["part"] != 0:
        raise ValueError("두상 정점 변위만 재생할 수 있습니다.")
    model = surface.parse_binary_model(blob)
    part = surface.read_part(model, 0)
    updated = surface.displace_vertices(part[2], edit)
    if surface.LINEAR_COLORS in edit:
        surface.update_displaced_colors(
            model, part[1], edit["indices"], edit[surface.LINEAR_COLORS]
        )
    surface.write_part(model, part, updated, part[3])
    return model.serialize_binary_model()


def rebuild(reference: Path, archive: Path):
    """단계별 해시가 다르면 즉시 중단한다. 성공하면 GLB와 단계별 누적 시간·해시를 반환한다."""
    started = time.perf_counter()
    if hashlib.sha256(reference.read_bytes()).hexdigest() != head.REFERENCE_HASH:
        raise ValueError("r27.1 두상 원화가 필요합니다.")
    with np.load(archive) as data:
        if str(data["sha256"]) != head.REFERENCE_HASH:
            raise ValueError("깊이 캐시와 원화가 일치하지 않습니다.")
        rgb, masks, depth = data["rgb"], data["mask"], data["depth"]
    base, faces, mirror = head.generate(depth, masks)
    views = [head.match(base[::2], i, masks) for i in range(len(masks))]
    result, _ = head.fit(base, faces, mirror, views, masks, depth)
    blob = head.serialize(result, faces, rgb)
    snapshots = {}
    stages = []
    for stage in range(1, LAST_HEAD_STAGE + 1):
        digest = hashlib.sha256(blob).hexdigest()
        stages.append(
            dict(stage=stage, sha256=digest, elapsed=time.perf_counter() - started)
        )
        if stage == LAST_HEAD_STAGE:
            break
        if digest in RESTORE_INPUTS.values():
            snapshots[digest] = blob
        prior = (
            snapshots.pop(RESTORE_INPUTS[digest]) if digest in RESTORE_INPUTS else None
        )
        request = pinna.draft(
            blob,
            rgb,
            front=masks[0],
            depths=depth,
            masks=masks,
            views=views,
            prior=prior,
        )
        blob = _apply_draft(blob, request)
    result = socket.split_eyes(blob, transfer_paint=True)
    digest = hashlib.sha256(result).hexdigest()
    if digest != SPLIT_HASH:
        raise ValueError("독립 안구 생성 결과가 r27.47과 다릅니다.")
    return result, dict(
        stages=stages, sha256=digest, elapsed=time.perf_counter() - started
    )


def rebuild_with_lids(reference: Path, archive: Path):
    """독립 안구 재생성 뒤 회전 본과 눈 감기 타깃을 추가한다. 채택이나 저장은 하지 않는다."""
    from . import replay_lids

    started = time.perf_counter()
    split, report = rebuild(reference, archive)
    rigged = replay_lids.build(split)
    report.update(
        riggedSha256=hashlib.sha256(rigged).hexdigest(),
        riggedElapsed=time.perf_counter() - started,
    )
    return rigged, report


def rebuild_with_mouth(reference: Path, archive: Path):
    """원화와 깊이 캐시부터 구강과 표정까지 생성한다. 동작 검사는 별도로 실행한다."""
    from . import replay_mouth

    started = time.perf_counter()
    rigged, report = rebuild_with_lids(reference, archive)
    face = replay_mouth.build(rigged)
    report.update(
        faceSha256=hashlib.sha256(face).hexdigest(),
        faceElapsed=time.perf_counter() - started,
    )
    return face, report


def rebuild_with_gaze(reference: Path, archive: Path):
    """구강 재생성 후 독립 안구와 역바인드 행렬을 같은 중심으로 옮긴다."""
    from . import replay_gaze

    started = time.perf_counter()
    face, report = rebuild_with_mouth(reference, archive)
    result = replay_gaze.build(face)
    report.update(
        gazeSha256=hashlib.sha256(result).hexdigest(),
        gazeElapsed=time.perf_counter() - started,
    )
    return result, report


def rebuild_with_lashes(reference: Path, archive: Path, *, style=None):
    """독립 안구를 배치한 다음 위 눈꺼풀 개폐에 연결된 속눈썹을 생성한다."""
    from . import replay_lashes

    started = time.perf_counter()
    face, report = rebuild_with_gaze(reference, archive)
    result = replay_lashes.build(face, style)
    report.update(blinkCheck=replay_lashes.verify_blink(result))
    report.update(
        lashSha256=hashlib.sha256(result).hexdigest(),
        lashElapsed=time.perf_counter() - started,
    )
    return result, report
