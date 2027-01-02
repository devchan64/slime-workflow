"""원화 재생성 명령. 미리보기는 저장하지 않고 명시한 번호에만 검수본을 등록한다."""

from functools import partial
import hashlib
import json
from pathlib import Path

import numpy as np

from . import (
    contract,
    ear_graft,
    eye_opening,
    eye_regressions,
    replay_aperture,
    replay_lid_arc,
    replay_eyeliner,
    replay_fold,
    replay_lid_color,
    replay_brow,
    replay_glabella,
    replay_bridge_fit,
    replay_nose,
    replay_nares,
    replay_jaw,
    replay_auricle,
    replay_concha,
    head_replay,
    head_sequence,
    lip_profile,
    fresh_head,
    fresh_face,
    fresh_finished,
    fresh_balanced,
    fresh_detail,
    fresh_landmarks,
    fresh_consensus,
    fresh_ear,
    rear_ear,
    cheek_volume,
    jaw_balance,
    socket_tone,
    lid_crown,
    facial_detail,
    auricle_fold,
    inner_corner,
    jaw_transition,
    neck_fillet,
    neck_profile,
    lobule_join,
    lobule_width,
    auricle_turn,
    ear_landmarks,
    helix_profile,
    helix_lift,
    concha_fit,
    helix_balance,
    helix_posterior,
    helix_span,
    helix_arc,
    helix_crown,
    jaw_depth_fit,
    jaw_fairing,
    ear_balance,
    antihelix_fairing,
    antihelix_width,
    antihelix_surface,
    tragus_recess,
    auricle_section,
    chin_relief,
    chin_transition,
    jaw_inset,
    antihelix_arch,
    ear_consensus,
    replay_midline,
    replay_inner_brow,
    replay_socket_fit,
    replay_canthus,
    replay_brow_center,
    brow_lighting,
    replay_lashes,
    replay_lower_lid,
    replay_lash_profile,
    replay_mouth_corner,
    replay_lobule,
    replay_ear_join,
    replay_ear_position,
    replay_ear_attachment,
    replay_ear_relief,
    replay_glabella_fit,
    replay_brow_slope,
    replay_eye_spacing,
    replay_lid_fit,
    replay_upper_brow,
    replay_glabella_volume,
    replay_brow_ripple,
    head_sheet,
    production,
    trial_review as trial,
    work_review,
)

PROJECT = "project"
STAGE = "stage"
REVIEW_REVISION = "reviewRevision"
SPLIT = "split"
LIDS = "lids"
MOUTH = "mouth"
GAZE = "gaze"
LASHES = "lashes"
FRESH = fresh_head.STAGE
MIDLINE = "midline"
INNER_BROW = "innerBrow"
ORBIT = "orbitLight"
SOCKET_FIT = "socketFit"
CANTHUS = "canthus"
CENTER = "browCenter"
BLEND = "browBlend"
BROW_FIT = "browFit"
LOWER_LID = "lowerLid"
LASH_PROFILE = "lashProfile"
MOUTH_CORNER = "mouthCorner"
LOBULE = "lobule"
EAR_JOIN = "earJoin"
EAR_POSITION = "earPosition"
EAR_ATTACHMENT = "earAttachment"
EAR_RELIEF = "earRelief"
EAR_DEPTH = "earDepthMm"
BROW_SPLIT = "browSplit"
BROW_SLOPE = "browSlope"
UPPER_BROW = "upperBrow"
GLABELLA_VOLUME = "glabellaVolume"
BROW_RIPPLE = "browRipple"
GLABELLA_FIT = "glabellaFit"
BROW_STRENGTH = "browStrength"
GRAFT = "earGraft"
EYE_SPACING = "eyeSpacing"
LID_FIT = "lidFit"
LID_BALANCE = "lidBalance"
EYE_STRENGTH = "eyeStrength"
COMPARISON_REVIEW = "comparisonReviewId"
APERTURE = "aperture"
LID_ARC = "lidArc"
EYELINER = "eyeliner"
FOLD = "lidFold"
LID_COLOR = "lidColor"
BROW = "brow"
GLABELLA = "glabella"
BRIDGE_FIT = "bridgeFit"
NASION = "nasion"
NASION_PROFILE = "nasionProfile"
NOSE = "nose"
NARES = "nares"
JAW = "jaw"
AURICLE = "auricle"
CONCHA = "concha"
LOCAL_STRENGTHS = {
    neck_fillet.STRENGTH: (neck_fillet.STAGE, "턱밑 보정 단계에서만 강도를 지정하세요."),
    neck_profile.STRENGTH: (neck_profile.STAGE, "목 앞면 단계에서만 강도를 지정하세요."),
    lobule_join.STRENGTH: (lobule_join.STAGE, "귓불 접합 단계에서만 강도를 지정하세요."),
    lobule_width.STRENGTH: (lobule_width.STAGE, "귓불 폭 단계에서만 강도를 지정하세요."),
    ear_landmarks.STRENGTH: (ear_landmarks.STAGE, "귀 구조선 단계에서만 강도를 지정하세요."),
    helix_profile.STRENGTH: (helix_profile.STAGE, "이륜 후연 굴곡 단계에서만 강도를 지정하세요."),
    helix_lift.STRENGTH: (helix_lift.STAGE, "이륜 상단 단계에서만 강도를 지정하세요."),
    concha_fit.STRENGTH: (concha_fit.STAGE, "이개강 단계에서만 강도를 지정하세요."),
    helix_balance.STRENGTH: (helix_balance.STAGE, "이륜 후연 균형 단계에서만 강도를 지정하세요."),
    helix_posterior.STRENGTH: (helix_posterior.STAGE, "이륜 후연 단계에서만 강도를 지정하세요."),
    helix_span.STRENGTH: (helix_span.STAGE, "이륜 측면 길이 단계에서만 강도를 지정하세요."),
    helix_arc.STRENGTH: (helix_arc.STAGE, "이륜 곡면 단계에서만 강도를 지정하세요."),
    helix_crown.STRENGTH: (helix_crown.STAGE, "이륜 상단 단계에서만 강도를 지정하세요."),
    jaw_depth_fit.STRENGTH: (jaw_depth_fit.STAGE, "턱 아래 깊이 단계에서만 강도를 지정하세요."),
    jaw_fairing.STRENGTH: (jaw_fairing.STAGE, "턱 아래 평활화 단계에서만 강도를 지정하세요."),
    antihelix_fairing.STRENGTH: (antihelix_fairing.STAGE, "대이륜 접힘 완화 단계에서만 강도를 지정하세요."),
    antihelix_width.STRENGTH: (antihelix_width.STAGE, "대이륜 폭 단계에서만 강도를 지정하세요."),
    antihelix_surface.STRENGTH: (antihelix_surface.STAGE, "대이륜 표면 단계에서만 강도를 지정하세요."),
    tragus_recess.STRENGTH: (tragus_recess.STAGE, "이주 보정 단계에서만 강도를 지정하세요."),
    auricle_section.STRENGTH: (auricle_section.STAGE, "귀 구조 보정 단계에서만 강도를 지정하세요."),
    chin_relief.STRENGTH: (chin_relief.STAGE, "턱밑 평활 단계에서만 강도를 지정하세요."),
    chin_transition.STRENGTH: (chin_transition.STAGE, "턱밑 보정 단계에서만 강도를 지정하세요."),
    jaw_inset.STRENGTH: (jaw_inset.STAGE, "목 상부 보정 단계에서만 강도를 지정하세요."),
    antihelix_arch.STRENGTH: (antihelix_arch.STAGE, "대이륜 분기 단계에서만 강도를 지정하세요."),
    ear_consensus.STRENGTH: (ear_consensus.STAGE, "귀 깊이 단계에서만 강도를 지정하세요."),
    jaw_transition.STRENGTH: (jaw_transition.STAGE, "하악 연결 단계에서만 강도를 지정하세요."),
    inner_corner.STRENGTH: (inner_corner.STAGE, "눈 앞머리 단계에서만 강도를 지정하세요."),
    auricle_fold.STRENGTH: (auricle_fold.STAGE, "귀 내부 굴곡 단계에서만 강도를 지정하세요."),
    facial_detail.STRENGTH: (facial_detail.STAGE, "안면 세부 단계에서만 강도를 지정하세요."),
    lid_crown.STRENGTH: (lid_crown.STAGE, "윗눈꺼풀 중앙 단계에서만 강도를 지정하세요."),
    socket_tone.STRENGTH: (socket_tone.STAGE, "안와 색상 단계에서만 강도를 지정하세요."),
    jaw_balance.STRENGTH: (jaw_balance.STAGE, "턱선 정합 단계에서만 강도를 지정하세요."),
    cheek_volume.STRENGTH: (cheek_volume.STAGE, "광대 조형 단계에서만 강도를 지정하세요."),
    rear_ear.STRENGTH: (rear_ear.STAGE, "귀 뒤쪽 평활 단계에서만 강도를 지정하세요."),
}
LOCAL_STAGES = frozenset(stage for stage, _ in LOCAL_STRENGTHS.values())
REVIEW_STAGES = (
    lip_profile.STAGE,
    *head_sequence.SEQUENCE_STAGES,
    GRAFT,
    EYE_SPACING,
    LID_FIT,
    LID_BALANCE,
    APERTURE,
    LID_ARC,
    EYELINER,
    FOLD,
    LID_COLOR,
    BROW,
    GLABELLA,
    BRIDGE_FIT,
    NASION,
    NASION_PROFILE,
    NOSE,
    NARES,
    JAW,
    AURICLE,
    CONCHA,
    MIDLINE,
    INNER_BROW,
    ORBIT,
    SOCKET_FIT,
    CANTHUS,
    CENTER,
    BLEND,
    BROW_FIT,
    LOWER_LID,
    LASH_PROFILE,
    MOUTH_CORNER,
    LOBULE,
    EAR_JOIN,
    EAR_POSITION,
    EAR_ATTACHMENT,
    EAR_RELIEF,
    fresh_ear.STAGE,
    rear_ear.STAGE,
    cheek_volume.STAGE,
    jaw_balance.STAGE,
    socket_tone.STAGE,
    lid_crown.STAGE,
    facial_detail.STAGE,
    auricle_fold.STAGE,
    inner_corner.STAGE,
    jaw_transition.STAGE,
    neck_fillet.STAGE,
    neck_profile.STAGE,
    lobule_join.STAGE,
    lobule_width.STAGE,
    auricle_turn.STAGE,
    ear_landmarks.STAGE,
    helix_profile.STAGE,
    helix_lift.STAGE,
    concha_fit.STAGE,
    helix_balance.STAGE,
    helix_posterior.STAGE,
    helix_span.STAGE,
    helix_arc.STAGE,
    helix_crown.STAGE,
    jaw_depth_fit.STAGE,
    jaw_fairing.STAGE,
    ear_balance.STAGE,
    ear_balance.PROFILE_STAGE,
    ear_balance.TARGET_STAGE,
    ear_balance.TRACK_STAGE,
    antihelix_fairing.STAGE,
    antihelix_width.STAGE,
    antihelix_surface.STAGE,
    tragus_recess.STAGE,
    auricle_section.STAGE,
    chin_relief.STAGE,
    chin_transition.STAGE,
    jaw_inset.STAGE,
    antihelix_arch.STAGE,
    ear_consensus.STAGE,
    GLABELLA_FIT,
    BROW_SPLIT,
    BROW_SLOPE,
    UPPER_BROW,
    GLABELLA_VOLUME,
    BROW_RIPPLE,
)
LASH_STYLE = "lashStyle"
RECIPES = {
    lip_profile.STAGE: (lip_profile.from_reviews, "상하 입술 단면 조형"),
    head_sequence.LIP_STAGE: (head_sequence.rebuild_with_lips, "입술 마감 두상 r27.89 제작 경로 복원"),
    head_sequence.STAGE: (head_sequence.rebuild, "표준 두상 r27.88 제작 경로 복원"),
    CANTHUS: (replay_canthus.from_reviews, "눈구석과 속눈썹 접촉선"),
    CENTER: (replay_brow_center.from_reviews, "미간 중심선과 눈두덩 연결"),
    BLEND: (replay_brow_center.blend_from_reviews, "미간 가로 단면 평활화"),
    BROW_FIT: (replay_brow_center.fit_from_reviews, "미간 중앙과 양 사선 단면 정합"),
    LOWER_LID: (replay_lower_lid.from_reviews, "아래 눈꺼풀과 눈구석 채색"),
    LASH_PROFILE: (replay_lash_profile.from_reviews, "위 속눈썹 돌출과 눈꼬리"),
    MOUTH_CORNER: (replay_mouth_corner.from_reviews, "입꼬리 깊이와 입술 접촉선"),
    LOBULE: (replay_lobule.from_reviews, "귓불 높이와 두상 연결"),
    EAR_JOIN: (replay_ear_join.from_reviews, "이주와 귀 뒤 접합부"),
    EAR_POSITION: (replay_ear_position.from_reviews, "측면 귀 위치와 접합 피부"),
    EAR_ATTACHMENT: (replay_ear_attachment.from_reviews, "귀 부착각과 뒤쪽 두께"),
    EAR_RELIEF: (replay_ear_relief.from_reviews, "이주와 이개강·대이륜 조형"),
    fresh_ear.STAGE: (fresh_ear.from_reviews, "원화 단독 귀 내부 조형"),
    rear_ear.STAGE: (rear_ear.from_reviews, "귓바퀴 뒷면 평활"),
    cheek_volume.STAGE: (cheek_volume.from_reviews, "광대 볼륨"),
    jaw_balance.STAGE: (jaw_balance.from_reviews, "턱선 높이 정합"),
    socket_tone.STAGE: (socket_tone.from_reviews, "안와 내벽 색상"),
    lid_crown.STAGE: (lid_crown.from_reviews, "윗눈꺼풀 중앙과 눈구석"),
    facial_detail.STAGE: (facial_detail.from_reviews, "눈꺼풀 두께와 안면 표면 정리"),
    auricle_fold.STAGE: (auricle_fold.from_reviews, "이주와 대이륜 분리"),
    inner_corner.STAGE: (inner_corner.from_reviews, "눈 앞머리 여섯 영역 정합"),
    jaw_transition.STAGE: (jaw_transition.from_reviews, "귀 아래와 하악·목 연결"),
    neck_fillet.STAGE: (neck_fillet.from_reviews, "턱밑과 귀밑 곡면 보정"),
    neck_profile.STAGE: (neck_profile.from_reviews, "목 앞면 깊이 정합"),
    lobule_join.STAGE: (lobule_join.from_reviews, "귓불 아래와 얼굴 접합"),
    lobule_width.STAGE: (lobule_width.from_reviews, "귓불 측면 깊이 정합"),
    auricle_turn.STAGE: (auricle_turn.from_reviews, "귀 부착각과 이개강 깊이"),
    ear_landmarks.STAGE: (ear_landmarks.from_reviews, "이륜 외곽과 이주 구조선"),
    helix_profile.STAGE: (helix_profile.from_reviews, "이륜 후연 굴곡"),
    helix_lift.STAGE: (helix_lift.from_reviews, "이륜 상단"),
    concha_fit.STAGE: (concha_fit.from_reviews, "이개강"),
    helix_balance.STAGE: (helix_balance.from_reviews, "이륜 후연 균형"),
    helix_posterior.STAGE: (helix_posterior.from_reviews, "이륜 후연"),
    helix_span.STAGE: (helix_span.from_reviews, "이륜 측면 길이"),
    helix_arc.STAGE: (helix_arc.from_reviews, "이륜 곡면과 뒤 테두리"),
    helix_crown.STAGE: (helix_crown.from_reviews, "이륜 상단과 뒤 테두리"),
    jaw_depth_fit.STAGE: (jaw_depth_fit.from_reviews, "턱 아래와 목의 깊이"),
    jaw_fairing.STAGE: (jaw_fairing.from_reviews, "목 하단 고정과 턱 아래 법선 평활화"),
    ear_balance.PROFILE_STAGE: (ear_balance.from_profile, "한쪽 세 시점 귀 단면 정합"),
    ear_balance.TARGET_STAGE: (ear_balance.from_target, "귀 깊이 목표 정합"),
    ear_balance.TRACK_STAGE: (ear_balance.from_tracks, "귀 표면 추적과 뿌리 보호"),
    ear_balance.STAGE: (ear_balance.from_reviews, "이주 뿌리와 대이륜 독립 보정"),
    antihelix_fairing.STAGE: (antihelix_fairing.from_reviews, "대이륜 접힘 완화"),
    antihelix_width.STAGE: (antihelix_width.from_reviews, "대이륜 폭"),
    antihelix_surface.STAGE: (antihelix_surface.from_reviews, "대이륜 표면과 후방 보호"),
    tragus_recess.STAGE: (tragus_recess.from_reviews, "이주와 이개강 입구"),
    auricle_section.STAGE: (auricle_section.from_reviews, "귀 단면 대이륜과 이개강"),
    chin_relief.STAGE: (chin_relief.from_reviews, "외곽 보호 턱밑 평활"),
    chin_transition.STAGE: (chin_transition.from_reviews, "중앙 턱밑과 목 연결"),
    jaw_inset.STAGE: (jaw_inset.from_reviews, "목 상부 폭과 턱 밑 높이"),
    antihelix_arch.STAGE: (antihelix_arch.from_reviews, "대이륜 분기와 이개강"),
    ear_consensus.STAGE: (ear_consensus.from_reviews, "귀 다중 시점 깊이 보정"),
    BROW_SPLIT: (replay_brow_slope.split_from_reviews, "눈두덩 좌우 분리 평가와 대칭 조형"),
    BROW_SLOPE: (replay_brow_slope.from_reviews, "눈썹 아래와 안쪽 눈두덩 경사"),
    UPPER_BROW: (replay_upper_brow.from_reviews, "미간 상부와 콧대 경사 조정"),
    GLABELLA_VOLUME: (replay_glabella_volume.from_reviews, "미간 중앙과 눈두덩 입체 조정"),
    BROW_RIPPLE: (replay_brow_ripple.from_reviews, "미간 세로 음영 완화"),
    GLABELLA_FIT: (replay_glabella_fit.from_reviews, "미간 단면과 눈두덩 경사 보정"),
    SOCKET_FIT: (replay_socket_fit.from_reviews, "안와 내벽과 홍채 채색"),
    ORBIT: (replay_inner_brow.orbit_from_reviews, "안와 곡률과 양방향 조명"),
    INNER_BROW: (replay_inner_brow.from_reviews, "눈두덩 안쪽과 미간 연결"),
    MIDLINE: (replay_midline.from_reviews, "미간 중앙과 콧등 경사"),
    FRESH: (fresh_head.rebuild, "신규 두상과 얼굴 리깅"),
    fresh_face.STAGE: (fresh_face.rebuild, "원화 단독 두상과 안면 마감"),
    fresh_finished.STAGE: (fresh_finished.rebuild, "원화 단독 r27.93 두상 재현"),
    fresh_balanced.STAGE: (fresh_balanced.rebuild, "원화 단독 r27.95 두상 재현"),
    fresh_detail.STAGE: (fresh_detail.rebuild, "원화 단독 r27.103 두상 재현"),
    fresh_landmarks.STAGE: (fresh_landmarks.rebuild, "원화 단독 r27.108 두상 재현"),
    fresh_consensus.STAGE: (fresh_consensus.rebuild, "원화 단독 r27.114 두상 재현"),
    CONCHA: (replay_concha.from_reviews, "이주와 이개강 5시점 정합"),
    AURICLE: (replay_auricle.from_reviews, "귓바퀴 높이별 폭과 귓불"),
    JAW: (replay_jaw.from_reviews, "하악각과 턱끝 5시점 비교"),
    NARES: (replay_nares.from_reviews, "비공 절개와 내부 벽"),
    NOSE: (replay_nose.from_reviews, "코끝과 콧방울 5시점 정합"),
    NASION_PROFILE: (
        partial(replay_bridge_fit.from_reviews, smooth_nasion=True, fit_profile=True),
        "미간 세로 단면과 양쪽 측면",
    ),
    NASION: (
        partial(replay_bridge_fit.from_reviews, smooth_nasion=True),
        "미간과 콧등 세로 단면",
    ),
    BRIDGE_FIT: (replay_bridge_fit.from_reviews, "미간 3시점 정합"),
    GLABELLA: (replay_glabella.from_reviews, "미간과 눈 앞머리 경사"),
    BROW: (replay_brow.from_reviews, "눈두덩과 미간 단면"),
    LID_COLOR: (replay_lid_color.from_reviews, "눈꺼풀 중복 음영 정리"),
    FOLD: (replay_fold.from_reviews, "눈꺼풀 접힘선과 아이라인 정합"),
    EYELINER: (replay_eyeliner.from_reviews, "아이라인 곡선과 색상"),
    LID_ARC: (replay_lid_arc.from_reviews, "눈꺼풀 곡선과 속눈썹 음영"),
    EYE_SPACING: (replay_eye_spacing.from_reviews, "안구 노출과 안와 간격 정합"),
    LID_BALANCE: (replay_lid_fit.balanced_from_reviews, "눈구석과 눈두덩 경사 보정"),
    LID_FIT: (replay_lid_fit.from_reviews, "눈꺼풀 노출 윤곽 자동 정합"),
    APERTURE: (replay_aperture.from_reviews, "눈 간격과 눈꺼풀 개폐 폭"),
    GRAFT: (ear_graft.from_reviews, "귀 · 눈꺼풀 · 구강 통합"),
    SPLIT: (head_replay.rebuild, "독립 안구"),
    LIDS: (head_replay.rebuild_with_lids, "시선과 눈 감기"),
    MOUTH: (head_replay.rebuild_with_mouth, "구강과 표정"),
    GAZE: (head_replay.rebuild_with_gaze, "안구 중심과 반경"),
    LASHES: (head_replay.rebuild_with_lashes, "위 눈꺼풀과 속눈썹"),
}
REFERENCE = contract.STUDIO_FILE_NAMES[production.REFERENCE_KIND]
PREFIX = "replay-"
ARTIFACT_FOLDER = "replay"
REVIEW_BINDING = "review-binding.json"


def _fingerprints(inputs: Path):
    files = (
        inputs / REFERENCE,
        inputs / trial.DEPTH / head_sheet.ARCHIVE,
        inputs / trial.VIEWS,
    )
    result = {}
    for path in files:
        if path.resolve() != path.absolute() or not path.is_file():
            raise ValueError(
                "프로젝트의 원화, 깊이 캐시와 고정 카메라 파일을 확인하세요."
            )
        result[str(path.relative_to(inputs))] = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
    return result


def _compare_lids(root, stage, strengths, comparison):
    """한 번에 계산한 모든 강도를 같은 카메라로 평가한다. 하한 미달도 비교용으로만 반환한다."""
    inputs = root / trial.INPUTS
    fingerprints = _fingerprints(inputs)
    views = json.loads((inputs / trial.VIEWS).read_text())
    reference = eye_regressions.baseline(root,comparison,fingerprints,views) if comparison is not None else None
    candidates = replay_lid_fit.batch_from_reviews(
        root, strengths, balance=stage == LID_BALANCE
    )
    rows = []
    for blob, report in candidates:
        scores, _ = trial.compare(blob, inputs)
        if len(scores) != trial.VIEW_COUNT or not np.isfinite(scores).all():
            raise ValueError("8방향 실루엣 검사 결과를 확인하세요.")
        mean = float(np.mean(scores))
        openings = eye_opening.compare_openings(blob, views)
        if reference is not None:
            report = dict(report, comparison=eye_regressions.compare(reference, blob, openings, views, inputs))
        rows.append(dict(
            sha256=hashlib.sha256(blob).hexdigest(), iou=scores, meanIoU=mean,
            openings=openings,
            silhouettePassed=mean >= contract.SILHOUETTE_TARGET_IOU, **report,
        ))
    if _fingerprints(inputs) != fingerprints:
        raise ValueError("일괄 비교 중 원화 입력이 변경됐습니다.")
    return dict(stage=stage, inputs=fingerprints, candidates=rows, registered=False)


def run(root: Path, request: dict):
    from . import profile_recipe, garam_jaw

    if request.get(STAGE) == garam_jaw.STAGE:
        from . import jaw_review

        if request.keys() - {PROJECT, STAGE, REVIEW_REVISION}:
            raise ValueError("가람 턱선은 프로젝트, 단계, 새 검수 번호만 지정하세요.")
        return jaw_review.run(root, request.get(REVIEW_REVISION))
    if isinstance(request.get(STAGE), str) and request[STAGE] in profile_recipe.RECIPES:
        return profile_recipe.run(root, request)
    if request.keys() - {
        PROJECT,
        STAGE,
        head_sequence.RESUME,
        lip_profile.OPTIONS,
        *LOCAL_STRENGTHS,
        ear_balance.ROOT, ear_balance.RIDGE,
        auricle_turn.ANGLE, auricle_turn.BOWL,
        REVIEW_REVISION,
        LASH_STYLE,
        EYE_STRENGTH,
        COMPARISON_REVIEW,
        BROW_STRENGTH,
        EAR_DEPTH,
        replay_ear_attachment.ANGLE,
        replay_ear_attachment.THICKNESS,
        *replay_ear_relief.FIELDS,
    }:
        raise ValueError(
            "프로젝트, 재생성 단계, 속눈썹·귀 위치 또는 눈두덩 설정과 검수 번호만 지정하세요."
        )
    stage = request.get(STAGE)
    if not isinstance(stage, str) or stage not in RECIPES:
        raise ValueError("재생성 단계를 지정하세요. " + ", ".join(RECIPES))
    if COMPARISON_REVIEW in request and (not isinstance(request.get(EYE_STRENGTH),list) or not request[COMPARISON_REVIEW]):
        raise ValueError("비교 기준은 눈꺼풀 일괄 검사에서만 지정하세요.")
    if isinstance(request.get(EYE_STRENGTH), list):
        if stage not in (LID_FIT, LID_BALANCE) or request.keys() - {PROJECT, STAGE, EYE_STRENGTH, COMPARISON_REVIEW}:
            raise ValueError("눈꺼풀 일괄 비교에는 조형 강도 목록만 지정하세요.")
        return _compare_lids(root, stage, request[EYE_STRENGTH],request.get(COMPARISON_REVIEW))
    revision = request.get(REVIEW_REVISION)
    if REVIEW_REVISION in request and (
        not isinstance(revision, str) or not trial.REVISION.fullmatch(revision)
    ):
        raise ValueError("검수 번호는 rYY.N 형식입니다.")
    options = {}
    for field, (owner, message) in LOCAL_STRENGTHS.items():
        if field in request:
            if stage != owner:
                raise ValueError(message)
            options = dict(strength=request[field])
    if ear_balance.ROOT in request or ear_balance.RIDGE in request:
        if stage not in (ear_balance.STAGE, ear_balance.PROFILE_STAGE, ear_balance.TARGET_STAGE, ear_balance.TRACK_STAGE):
            raise ValueError("귀 독립 보정 단계에서만 이주와 대이륜 강도를 지정하세요.")
        options = {
            "root_strength": request.get(ear_balance.ROOT, 1.0),
            "ridge_strength": request.get(ear_balance.RIDGE, 1.0),
        }
    if auricle_turn.ANGLE in request or auricle_turn.BOWL in request:
        if stage != auricle_turn.STAGE:
            raise ValueError("귓바퀴 회전 단계에서만 부착각과 이개강 깊이를 지정하세요.")
        options = dict(
            angle=request.get(auricle_turn.ANGLE, auricle_turn.DEFAULT_ANGLE),
            bowl=request.get(auricle_turn.BOWL, auricle_turn.DEFAULT_BOWL),
        )
    if lip_profile.OPTIONS in request or stage == lip_profile.STAGE:
        if stage != lip_profile.STAGE:
            raise ValueError("입술 설정은 입술 조형 단계에만 지정하세요.")
        options = dict(profile=lip_profile.Profile.parse(request.get(lip_profile.OPTIONS)))
    if head_sequence.RESUME in request:
        resume = request[head_sequence.RESUME]
        if stage not in head_sequence.SEQUENCE_STAGES or not isinstance(resume, str) or not resume:
            raise ValueError("표준 두상 단계에만 중간 검수 ID를 지정하세요.")
        options = dict(resume=resume)
    if any(field in request for field in replay_ear_relief.FIELDS):
        if stage not in (EAR_RELIEF, fresh_ear.STAGE):
            raise ValueError(
                "귀 내부 단계에서만 이주·이개강·대이륜을 조절할 수 있습니다."
            )
        relief = fresh_ear if stage == fresh_ear.STAGE else replay_ear_relief
        options = dict(amounts=relief.strengths(request))
    if (
        replay_ear_attachment.ANGLE in request
        or replay_ear_attachment.THICKNESS in request
    ):
        if stage != EAR_ATTACHMENT:
            raise ValueError(
                "귀 부착각 단계에서만 각도와 뒤쪽 깊이를 조절할 수 있습니다."
            )
        angle = request.get(
            replay_ear_attachment.ANGLE, replay_ear_attachment.DEFAULT_ANGLE
        )
        thickness = request.get(
            replay_ear_attachment.THICKNESS, replay_ear_attachment.DEFAULT_THICKNESS
        )
        replay_ear_attachment.validate(angle, thickness)
        options = dict(angle=angle, thickness=thickness)
    if EAR_DEPTH in request:
        if stage != EAR_POSITION:
            raise ValueError("귀 이동량은 귀 위치 단계에서만 지정하세요.")
        options = dict(depth_mm=request[EAR_DEPTH])
    if EYE_STRENGTH in request:
        if stage not in (EYE_SPACING, LID_FIT, LID_BALANCE):
            raise ValueError("안구 간격과 눈꺼풀 정합 단계에서만 안구 강도를 지정하세요.")
        options = dict(strength=replay_inner_brow.validate_strength(request[EYE_STRENGTH]))
    if BROW_STRENGTH in request:
        if stage not in (INNER_BROW, ORBIT, BROW_FIT, GLABELLA_FIT, BROW_RIPPLE, GLABELLA_VOLUME, UPPER_BROW, BROW_SLOPE, BROW_SPLIT):
            raise ValueError("눈두덩과 미간 정합 단계에서만 조형 강도를 지정하세요.")
        options = dict(
            strength=replay_inner_brow.validate_strength(request[BROW_STRENGTH])
        )
    if LASH_STYLE in request:
        values = request[LASH_STYLE]
        if stage != LASHES or not isinstance(values, dict):
            raise ValueError("속눈썹 단계에만 속눈썹 설정 객체를 지정하세요.")
        try:
            options = dict(style=replay_lashes.LashStyle(**values))
        except TypeError as exc:
            raise ValueError("지원하지 않는 속눈썹 설정입니다.") from exc
    inputs = root / trial.INPUTS
    fingerprints = _fingerprints(inputs)
    generate, label = RECIPES[stage]
    if stage in (fresh_detail.STAGE, fresh_landmarks.STAGE, fresh_consensus.STAGE):
        options = dict(camera=(inputs / trial.VIEWS).read_bytes())
    if stage in REVIEW_STAGES:
        blob, report = generate(root, **options)
    else:
        blob, report = generate(
            inputs / REFERENCE, inputs / trial.DEPTH / head_sheet.ARCHIVE, **options
        )
    lighting_sheet = report.pop(brow_lighting.SHEET_NAME, None)
    scores, png = trial.compare(blob, inputs)
    if _fingerprints(inputs) != fingerprints:
        raise ValueError(
            "재생성 중 입력이 바뀌었습니다. 원화를 확인한 뒤 다시 실행하세요."
        )
    mean = float(np.mean(scores))
    if (
        len(scores) != trial.VIEW_COUNT
        or not np.isfinite(scores).all()
        or mean < contract.SILHOUETTE_TARGET_IOU
    ):
        raise ValueError("8방향 평균 실루엣이 검수 기준에 미달했습니다.")
    result = dict(
        stage=stage,
        inputs=fingerprints,
        sha256=hashlib.sha256(blob).hexdigest(),
        iou=scores,
        meanIoU=mean,
        registered=False,
    )
    if revision:
        key = f"{PREFIX}{stage}-{revision}"
        folder = root / (trial.GROUP + revision) / ARTIFACT_FOLDER
        record = dict(
            label=f"{label} · {revision}"
            if stage in REVIEW_STAGES
            else f"원화 재생성 · {label} · {revision}",
            meanIoU=mean,
            model=trial.store_file(
                root, folder / contract.STUDIO_FILE_NAMES[work_review.MODEL], blob
            ),
            comparison=trial.store_file(
                root, folder / contract.STUDIO_FILE_NAMES[work_review.COMPARISON], png
            ),
        )
        if lighting_sheet is not None:
            record[work_review.SHADED] = trial.store_file(
                root, folder / brow_lighting.SHEET_NAME, lighting_sheet
            )
        result.update(reviewId=key, registered=True)
        # 실행마다 달라지는 소요 시간은 응답에만 포함해 동일 입력 재시도를 허용한다.
        evidence = dict(
            stage=stage,
            inputs=fingerprints,
            iou=scores,
            review=record,
            hashes=[row["sha256"] for row in report["stages"]],
        )
        if stage in (EYE_SPACING, LID_FIT, LID_BALANCE, CENTER, BLEND, BROW_FIT, GLABELLA_FIT, BROW_RIPPLE, GLABELLA_VOLUME, UPPER_BROW, BROW_SLOPE, BROW_SPLIT):
            evidence.update(report)
        if stage in (fresh_finished.STAGE, fresh_balanced.STAGE, fresh_detail.STAGE, fresh_landmarks.STAGE, fresh_consensus.STAGE):
            evidence[fresh_finished.PARAMETERS] = report[fresh_finished.PARAMETERS]
        if stage == lip_profile.STAGE or stage in LOCAL_STAGES:
            evidence.update(report)
        if stage in head_sequence.SEQUENCE_STAGES:
            evidence.update(
                sourceReviews=report["sourceReviews"],
                recipe=[step["reviewId"] for step in report["stages"]],
            )
        if stage in (EAR_RELIEF, fresh_ear.STAGE):
            for field in replay_ear_relief.FIELDS:
                evidence[field] = report[field]
        if stage == EAR_ATTACHMENT:
            for field in (replay_ear_attachment.ANGLE, replay_ear_attachment.THICKNESS):
                evidence[field] = report[field]
        if stage == EAR_POSITION:
            evidence[EAR_DEPTH] = report[EAR_DEPTH]
        if stage == CANTHUS:
            evidence[replay_canthus.DEPTH_ERRORS] = report[replay_canthus.DEPTH_ERRORS]
        if stage in (SOCKET_FIT, CANTHUS):
            evidence[replay_socket_fit.METRICS] = report[replay_socket_fit.METRICS]
        if stage == ORBIT:
            evidence[BROW_STRENGTH] = report[BROW_STRENGTH]
            evidence[brow_lighting.REPORT] = report[brow_lighting.REPORT]
        if LASH_STYLE in request:
            evidence[LASH_STYLE] = dict(sorted(request[LASH_STYLE].items()))
        trial.store_file(
            root,
            folder / trial.REPORT,
            json.dumps(
                evidence, ensure_ascii=False, allow_nan=False, indent=2
            ).encode(),
        )
        # 나중에 추가된 검수 이미지도 등록 시 다시 검증한다.
        existing = work_review.entries(root).get(key, {})
        for field in work_review.OPTIONAL_IMAGES:
            if field in existing and field not in record:
                record[field] = existing[field]
        work_review.register(root, {key: record})
    return dict(result, trace=report)
