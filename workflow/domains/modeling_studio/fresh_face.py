"""원화 단독 제작본의 귀를 유지하며 눈·미간·입술 마감을 재현한다."""

import hashlib
import json
from functools import partial
from time import perf_counter

from . import (
    fresh_head,
    geometry,
    lip_profile,
    replay_brow,
    replay_brow_center,
    replay_brow_ripple,
    replay_brow_slope,
    replay_canthus,
    replay_eye_spacing,
    replay_inner_brow,
    replay_lash_profile,
    replay_lashes,
    replay_lid_fit,
    replay_lower_lid,
    replay_midline,
    replay_mouth_corner,
    replay_socket_fit,
    replay_upper_brow,
    trial_review,
    surface,
)

STAGE = "freshFace"
RESULT_HASH = "ea15181388b708dbf17fc4232486e845d0d4ceeab7e6d09a06c7a4eac1481cf5"
BASE_HASH = "06f46b6e5116cce1f9e638f19d595b78c293e1a2d07748100665a5ce6ece6dbd"


def finish(source, camera):
    """표준 안면 인덱스를 확인하고 공여 귀의 인덱스를 참조하는 단계는 실행하지 않는다."""
    if (
        hashlib.sha256(source).hexdigest() != BASE_HASH
        or hashlib.sha256(camera).hexdigest() != replay_lid_fit.CAMERA_HASH
    ):
        raise ValueError("원화 단독 생성 두상과 고정 카메라를 확인하세요.")
    blob = source
    for sculpt in (
        replay_midline.shape,
        replay_inner_brow.shape,
        partial(replay_inner_brow.shape, orbit=True),
    ):
        blob = replay_brow.build(blob, sculpt)
    blob = replay_brow.build(
        replay_socket_fit.paint_eyes(blob),
        partial(replay_socket_fit.fit_wall, strength=0.9),
    )
    blob = replay_canthus.apply_generated(blob)
    blob = replay_brow.build(blob, replay_brow_center.fit_sections)
    blob = replay_lower_lid.apply_generated(blob)
    blob = replay_lash_profile.apply_generated(blob)
    for sculpt in (
        replay_mouth_corner.shape,
        replay_brow_ripple.shape,
        replay_upper_brow.shape,
        partial(replay_brow_slope.shape, offsets=replay_brow_slope.SPLIT_OFFSETS_MM),
    ):
        blob = replay_brow.build(blob, sculpt)
    blob = replay_eye_spacing.apply_generated(blob)
    offsets = replay_lid_fit.fit_offsets(
        geometry.parse_binary_model(blob, readonly=True),
        json.loads(camera),
        balance=True,
    )
    blob = replay_lid_fit.apply_generated(blob, offsets)
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    lip_profile.rims(points, faces)
    shaped = lip_profile.shape(points, lip_profile.FINISHED_PROFILE)
    lip_profile.deformation_report(points, shaped, faces)
    return replay_brow.build(blob, lambda _: shaped)


def rebuild(reference, archive):
    start = perf_counter()
    source, report = fresh_head.rebuild(reference, archive)
    blob = finish(source, (reference.parent / trial_review.VIEWS).read_bytes())
    if hashlib.sha256(blob).hexdigest() != RESULT_HASH:
        raise ValueError("원화 단독 안면 마감 결과가 검증한 기준과 다릅니다.")
    report.update(blinkCheck=replay_lashes.verify_blink(blob))
    report["stages"].append(
        dict(
            stage=STAGE,
            sha256=hashlib.sha256(blob).hexdigest(),
            elapsed=perf_counter() - start,
        )
    )
    return blob, report
