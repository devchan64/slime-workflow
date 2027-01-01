"""r27.1에서 생성한 귀와 두상을 유지하며 다른 검수본 없이 안면 조형을 연결한다."""

import hashlib
import json
import time

from . import (
    display_glb,
    ear_graft,
    geometry,
    head_replay,
    replay_aperture,
    replay_bridge_fit,
    replay_brow,
    replay_eyeliner,
    replay_fold,
    replay_glabella,
    replay_jaw,
    replay_lashes,
    replay_lid_arc,
    replay_lid_color,
    replay_nares,
    replay_nasion,
    replay_nose,
    section_review,
    surface,
    trial_review,
)


STAGE = "freshHead"


def sculpt_skin(blob):
    """고정된 눈·입 인덱스를 유지한다. 비공 절개 단계에서 전체 법선과 표정 법선을 다시 계산한다."""
    model = geometry.parse_binary_model(blob)
    _, primitive, points, faces, _ = surface.read_part(model, 0)
    brow = replay_brow.shape(points)
    glabella = replay_glabella.shape(brow, replay_glabella.STRENGTH_MM)
    bridge = replay_bridge_fit.adjust(brow, glabella)
    fitted = replay_nasion.fit_profile(bridge, replay_nasion.adjust(bridge))
    nose = replay_nose.shape(fitted)
    jaw = replay_jaw.shape(nose, 1)
    aligned, _ = section_review.align_faces(
        jaw, faces, surface.REFLECTION, surface.PAIR_TOLERANCE, 1
    )
    primitive[display_glb.INDICES] = model.append_accessor_values(
        aligned, geometry.GLB_SCALAR_FORMAT, 5125
    )
    primitive[display_glb.ATTRIBUTES][geometry.VERTEX_POSITION_FIELD] = (
        model.append_accessor_values(
            jaw, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )
    )
    return display_glb.compact(model.serialize_binary_model())


def finish(source, inputs):
    """원화 생성본과 카메라의 해시를 확인한 후 외부 공여 모델 없이 조형한다."""
    if hashlib.sha256(source).hexdigest() != ear_graft.HEAD_HASH:
        raise ValueError("원화에서 재생성한 표준 속눈썹 두상이 필요합니다.")
    cameras = (inputs / trial_review.VIEWS).read_bytes()
    if hashlib.sha256(cameras).hexdigest() != replay_fold.CAMERA_HASH:
        raise ValueError("눈꺼풀 기준 카메라와 다릅니다.")
    view = json.loads(cameras)[0]
    opened = replay_aperture.apply_generated(source)
    arc = replay_lid_arc.apply_generated(opened)
    liner = replay_eyeliner.apply_generated(arc)
    folds = replay_fold.sculpt_fold(replay_fold.fit_rim(liner, view))
    colored = replay_lid_color.apply_generated(folds)
    result = replay_nares.apply_generated(sculpt_skin(colored), inputs)
    replay_aperture.check_closed_lids(result)
    return result


def rebuild(reference, archive):
    """원화와 깊이맵, 카메라만 읽는다. 작업 검수본은 호출자가 별도로 등록한다."""
    start = time.perf_counter()
    source, report = head_replay.rebuild_with_lashes(
        reference, archive, style=replay_lashes.LashStyle()
    )
    result = finish(source, reference.parent)
    report.update(
        blinkCheck=replay_lashes.verify_blink(result),
        freshElapsed=time.perf_counter() - start,
    )
    report["stages"].append(
        dict(
            stage=STAGE,
            sha256=hashlib.sha256(result).hexdigest(),
            elapsed=report["freshElapsed"],
        )
    )
    return result, report
