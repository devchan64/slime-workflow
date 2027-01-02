"""정면 적층 두상의 등록된 검수본만 읽어 국소 편집하고 동일한 등록 검사를 수행한다."""

import hashlib
import json
import math
import tempfile
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from . import head_sequence, trial_review, work_review

CHIN = "profileChin"
LIP = "profileLowerLip"
HELIX = "profileHelix"
SOCKET = "profileSocketDepth"
SEAL = "profileLidSeal"
CREASE = "profileLidCrease"
CHEEK = "profileCheek"
EYE_CHAIN = "profileEyeSequence"
CORNER = "profileInnerCorner"
GLOBE = "profileGlobe"
REFINE = "profileCornerDepth"
FULL = "profileEyeRefineSequence"
LINER_HEIGHT = "profileLinerHeight"
EYE_SOURCES = {
    LINER_HEIGHT: "head-profile-r27.229",
    CORNER: "head-profile-r27.224",
    GLOBE: "head-profile-r27.226",
    REFINE: "head-profile-r27.227",
    FULL: "head-profile-r27.217",
    SOCKET: "head-profile-r27.219",
    SEAL: "head-profile-r27.220",
    CREASE: "head-profile-r27.221",
    CHEEK: "head-profile-r27.223",
    EYE_CHAIN: "head-profile-r27.217",
}
ARC = "profileHelixArc"
ROLL = "profileHelixRoll"
CROWN = "profileHelixCrown"
LOBE = "profileHelixLobe"
INNER_EAR = "profileInnerEar"
EAR_FORK = "profileEarFork"
EAR_SWEEP = "profileEarSweep"
CONCHA_SEQUENCE = "profileConchaSequence"
LASH_REFIT = "profileLashRefit"
LID_REFIT = "profileLidRefit"
EYE_SPACING = "profileEyeSpacing"
LASH_DEPTH = "profileLashDepth"
INNER_DEPTH = "profileInnerDepth"
SOCKET_TRIAL = "profileSocketTrial"
CORNER_ARC = "profileCornerArc"
CANTHUS = "profileCanthus"
FRONT_LINER = "profileFrontLiner"
LOWER_ARC = "profileLowerArc"
LOWER_RIM = "profileLowerRim"
IRIS_TONE = "profileIrisTone"
NECK_TRANSITION = "profileNeckTransition"
NECK_BASE = "profileNeckBase"
TRAGUS = "profileTragus"
CONCHA_BASE = "profileConchaBase"
CONCHA = "profileConcha"
EAR_BALANCE = "profileEarBalance"
EAR_FRONT = "profileEarFront"
EAR_POSTERIOR = "profileEarPosterior"
EAR_SEQUENCE = "profileEarSequence"
EAR_REFINEMENTS = (EAR_BALANCE, EAR_FRONT, EAR_POSTERIOR, EAR_SEQUENCE)
EAR_TILT = "profileEarTilt"
HELIX_SEQUENCE = "profileHelixSequence"
SOURCES = {
    **EYE_SOURCES,
    ARC: "head-profile-r27.236",
    ROLL: "head-profile-r27.237",
    CROWN: "head-profile-r27.238",
    LOBE: "head-profile-r27.239",
    INNER_EAR: "head-profile-r27.240",
    EAR_FORK: "head-profile-r27.241",
    EAR_SWEEP: "head-profile-r27.242",
    CONCHA_SEQUENCE: "head-profile-r27.248",
    LASH_REFIT: "head-profile-r27.257",
    LID_REFIT: "head-profile-r27.256",
    EYE_SPACING: "head-profile-r27.255",
    LASH_DEPTH: "head-profile-r27.262",
    INNER_DEPTH: "head-profile-r27.265",
    SOCKET_TRIAL: "head-profile-r27.269",
    CORNER_ARC: "head-profile-r27.263",
    CANTHUS: "head-profile-r27.261",
    FRONT_LINER: "head-profile-r27.260",
    LOWER_ARC: "head-profile-r27.259",
    LOWER_RIM: "head-profile-r27.258",
    IRIS_TONE: "head-profile-r27.254",
    NECK_TRANSITION: "head-profile-r27.253",
    NECK_BASE: "head-profile-r27.252",
    TRAGUS: "head-profile-r27.251",
    CONCHA_BASE: "head-profile-r27.250",
    CONCHA: "head-profile-r27.248",
    EAR_BALANCE: "head-profile-r27.244",
    EAR_FRONT: "head-profile-r27.245",
    EAR_POSTERIOR: "head-profile-r27.246",
    EAR_SEQUENCE: "head-profile-r27.244",
    EAR_TILT: "head-profile-r27.243",
    HELIX_SEQUENCE: "head-profile-r27.236",
}
STAGE = "stage"
PROJECT = "project"
VALUE = "amountMm"
FAIR = "fairRim"
REVISION = "reviewRevision"
EXPECTED = "previewHash"
CAMERA = "ear-primary-r27.174"
TOPOLOGY = "d87c0e8aecf423b28b4d38c615720971e78b64d8a186f934dc0c57ac30d194f9"
MIRRORED_TOPOLOGY = "5cf0127e1a32984ff6338e7bb90ebb422a37ee7ea6dc736662906166fcaf98ba"
RECIPES = {
    ARC: ("이륜 중앙 단면 높이", 0.01, 2, 1),
    ROLL: ("이륜 외측 평활 후 두께 보정", 0, 3, 2),
    CROWN: ("이륜 상단 후퇴와 후방 능선 높이 보정", 0.01, 4, 3),
    LOBE: ("귓불 위 이륜 외측 보정", 0, 4, 3),
    INNER_EAR: ("대이륜 기준 높이 및 이개강·이주 보정", 0.01, 4, 3),
    EAR_FORK: ("대이륜 갈래와 이개강 하단 보정", 0.01, 4, 2.5),
    EAR_SWEEP: ("이륜 두께와 이개강 아래 경계 보정", 0, 4, 3),
    CONCHA_SEQUENCE: ("대이륜·이개강 재현과 이주 후퇴 한도", 0.01, 5, 4),
    LASH_REFIT: ("속눈썹 끝단 축별 최대 보정량", 0.001, 0.6, 0.47444634901212324),
    LID_REFIT: ("안구 고정 눈꺼풀 보정 최대 계수", 0.001, 0.5, 0.17047301263511605),
    EYE_SPACING: ("안구별 외측 이동과 1.5배 후퇴", 0.01, 1.4, 0.8),
    LASH_DEPTH: ("속눈썹 끝단 후퇴량", 0.001, 1.6, 1.6),
    INNER_DEPTH: ("내안각 윗눈꺼풀과 속눈썹 동반 후퇴", 0.001, 0.25, 0.25),
    SOCKET_TRIAL: ("안와·안구 본 동반 후퇴 비교 실험", 0.001, 0.3, 0.3),
    CORNER_ARC: ("내안각 아래 경계 최대 보정 폭", 0.001, 0.4, 0.22),
    CANTHUS: ("내안각 하강 계수", 0.5, 1.5, 1.35),
    FRONT_LINER: ("정면 윗눈꺼풀과 속눈썹 최대 계수", 0.001, 0.5, 0.43603909308632366),
    LOWER_ARC: ("아래 눈꺼풀 중앙 높이 보정", -0.4, 0.6, 0.35),
    LOWER_RIM: ("아래 눈꺼풀 색 감쇠 폭", 3, 9, 6),
    IRIS_TONE: ("홍채 색 보정 반경", 9, 11, 10),
    NECK_TRANSITION: ("턱밑 접힘 복원과 목 평활 반경", 0.01, 2, 1.5),
    NECK_BASE: ("목 하단 외곽 상승 계수", 0.01, 7, 5),
    TRAGUS: ("이주 후퇴 한도", 0.01, 5, 4),
    CONCHA_BASE: ("이개강 하단 깊이", 0.01, 5, 4),
    CONCHA: ("이개강 주변 대이륜 높이", 0.01, 5, 3),
    EAR_BALANCE: ("이륜 표면 보정량", 0, 5, 4),
    EAR_FRONT: ("정면 원화 정합 후 후연 기본 후퇴량", 0, 1.3, 0.65),
    EAR_POSTERIOR: ("귀 후면 평활 반경", 1, 3, 1.5),
    EAR_SEQUENCE: ("이륜 3단계 재현과 후면 평활 반경", 1, 3, 1.5),
    EAR_TILT: ("정면 고정 이륜 측면 기울기 보정", 0.01, 6, 5),
    HELIX_SEQUENCE: ("이륜 일괄 재현 및 귓불 위 외측 보정", 0, 4, 3),
    LINER_HEIGHT: ("윗눈꺼풀과 속눈썹 뿌리 높이 추가 보정", -0.4, 0.4, 0),
    CORNER: ("내안각 조형과 안구 안쪽 이동", 0, 0.25, 0.2),
    GLOBE: ("안구 반경 확대와 비례 후퇴", 0.01, 1.5, 0.8),
    REFINE: ("내안각 위쪽 전진량 보정", -0.55, 2.4, 0),
    FULL: ("눈매 전체 재현과 내안각 위쪽 전진량 보정", -0.55, 2.4, 0),
    SOCKET: ("안와 후퇴", 0, 3, 1.6),
    SEAL: ("폐안 접촉면 하강", 0, 0.1, 0.075),
    CREASE: ("윗눈꺼풀 주름 깊이", 0, 1.5, 0.9),
    CHEEK: ("눈 밑 볼륨", 0, 2, 1.6),
    EYE_CHAIN: ("눈매 일괄 재현 및 눈 밑 볼륨", 0, 2, 1.6),
    CHIN: ("턱 평활 반경", 5, 18, 16),
    LIP: ("아랫입술 가중 폭", 1, 5, 3.5),
    HELIX: ("이륜 전후 이동", -18, 18, 0),
}
FIELDS = {PROJECT, STAGE, VALUE, REVISION, EXPECTED, head_sequence.RESUME}


def capabilities():
    return [
        {
            "stage": k,
            "label": label,
            "minMm": lo,
            "maxMm": hi,
            "defaultMm": default,
            "requiresReview": True,
            "supportsFairRim": k == HELIX,
            **({"resumeReviewId": SOURCES[k]} if k in SOURCES else {}),
        }
        for k, (label, lo, hi, default) in RECIPES.items()
    ]


def options(request):
    stage = request[STAGE]
    if request.keys() - (FIELDS | ({FAIR} if stage == HELIX else set())):
        raise ValueError("두상 국소 조형 입력을 확인하세요.")
    _, lo, hi, default = RECIPES[stage]
    amount = request.get(VALUE, default)
    fair = request.get(FAIR, False)
    if (
        type(amount) not in (float, int)
        or not lo <= amount <= hi
        or not math.isfinite(amount)
        or type(fair) is not bool
    ):
        raise ValueError("허용 범위의 이동량과 평활 여부를 확인하세요.")
    if stage == HELIX and not amount and not fair:
        raise ValueError("이륜 이동량 또는 평활을 지정하세요.")
    revision = request.get(REVISION)
    if (REVISION in request) != (EXPECTED in request) or (
        REVISION in request
        and (
            not isinstance(revision, str)
            or not trial_review.REVISION.fullmatch(revision)
        )
    ):
        raise ValueError("등록에는 미리보기 해시와 신규 검수 번호가 함께 필요합니다.")
    return amount, fair, revision


@lru_cache(maxsize=1)
def eye_prefix(data: bytes, stage: str) -> bytes:
    """동일 프로세스의 마지막 고정 조형만 보관한다. 원본 바이트가 다르면 처음부터 검증한다."""
    from scripts import head_upper_arch

    if stage not in (EYE_CHAIN, FULL):
        raise ValueError("일괄 눈매 조형 단계가 필요합니다.")
    blob = head_upper_arch.build(data, 0.6)
    steps = (SOCKET, SEAL, CREASE)
    if stage == FULL:
        steps += (CHEEK, CORNER, GLOBE)
    for step in steps:
        blob = build_eyes(blob, step, RECIPES[step][3])
    return bytes(blob)


def build_eyes(data, stage, amount):
    """기본 단계의 결과 해시는 다음 단계가 입력을 읽을 때 다시 검증한다."""
    from scripts import (
        head_cheek_transition,
        head_eye_balance,
        head_globe_radius,
        head_lid_seal,
        head_liner_fit,
        head_orbital_volume,
        head_socket_depth,
    )

    def refine(blob, offset):
        coefficients = head_eye_balance.EXPANDED_FIT.copy()
        coefficients[20] += offset
        return head_eye_balance.build(blob, coefficients)

    builders = {
        LINER_HEIGHT: head_liner_fit.adjust_height,
        CORNER: lambda blob, inward: head_eye_balance.build(
            blob, head_eye_balance.CORNER_FIT, inward_mm=inward
        ),
        GLOBE: lambda blob, extra: head_globe_radius.build(
            blob, extra, extra * (0.65 / RECIPES[GLOBE][3]), extra
        ),
        REFINE: refine,
        SOCKET: head_socket_depth.build,
        SEAL: head_lid_seal.build,
        CREASE: lambda blob, depth: head_orbital_volume.build(
            blob, 0.35, 0.28, 0, depth
        ),
        CHEEK: head_cheek_transition.build,
    }
    if stage in (FULL, EYE_CHAIN):
        data = eye_prefix(bytes(data), stage)
        stage = REFINE if stage == FULL else CHEEK
    return builders[stage](data, amount)


OPEN_IOU = "iou"
CORNER_IOU = "cornerIoU"
BARE_IOU = "noLashesIoU"


def eye_losses(before, after, metric):
    """눈 위치가 서로 다른 표본은 비교하지 않는다."""
    losses = []
    for a, b in zip(before, after, strict=True):
        if (a["slot"], a["centerX"]) != (b["slot"], b["centerX"]):
            raise ValueError("눈 비교 시점과 위치가 다릅니다.")
        if b[metric] < a[metric]:
            losses.append({"slot": b["slot"], "centerX": b["centerX"]})
    return losses


def inspect_eyes(data, blob, views):
    """시점별 개안과 폐안을 따로 기록한다. 사선 퇴행을 평균으로 감추지 않는다."""
    from . import eye_opening

    before = eye_opening.compare_openings(data, views)
    after = eye_opening.compare_openings(blob, views)
    closed = eye_opening.closed_exposure(blob, views)
    return {
        "before": before,
        "after": after,
        "closed": closed,
        "lowerIoU": eye_losses(before, after, OPEN_IOU),
        "lowerCornerIoU": eye_losses(before, after, CORNER_IOU),
        "lowerNoLashesIoU": eye_losses(before, after, BARE_IOU),
        "undistortedSlot": 0,
        "obliqueRequiresMapping": True,
    }


def inspect_preview(register, root, source, before, blob, temp, workers, data, views):
    """쓰기 없는 미리보기에서만 눈 확대 검사를 병행한다. 예외 시에도 완료를 기다린다."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        eyes = pool.submit(inspect_eyes, data, blob, views)
        register.inspect_candidate(root, source, before, blob, temp, workers)
        return eyes.result()


@lru_cache(maxsize=1)
def helix_prefix(data: bytes) -> bytes:
    """동일한 r27.236 입력의 귓불 보정 전 결과만 재사용한다."""
    from scripts import head_helix_arc, head_helix_crown, head_helix_roll

    arc = head_helix_arc.build(data, RECIPES[ARC][3])
    roll = head_helix_roll.build(arc, RECIPES[ROLL][3])
    return head_helix_crown.build(roll, RECIPES[CROWN][3])


def build_helix_sequence(data, amount):
    from scripts import head_helix_lobe

    return head_helix_lobe.build(helix_prefix(data), amount)


@lru_cache(maxsize=1)
def concha_prefix(data: bytes) -> bytes:
    """원본 바이트가 같을 때만 이주 조형 직전의 불변 GLB를 재사용한다."""
    from scripts import head_concha, head_concha_base

    ridge = head_concha.build(data, RECIPES[CONCHA][3])
    return head_concha_base.build(ridge, RECIPES[CONCHA_BASE][3])


def build_concha_sequence(data, amount):
    from scripts import head_tragus

    return head_tragus.build(concha_prefix(data), amount)


def refine_ear(data, root, views, stage, amount):
    """일괄 실행은 중간 등록 없이 검증된 기본값으로 다음 단계의 입력 해시를 재현한다."""
    from threadpoolctl import threadpool_limits

    from scripts import head_ear_balance, head_ear_front, head_ear_posterior

    with threadpool_limits(limits=1, user_api="blas"):
        if stage == EAR_SEQUENCE:
            data = head_ear_balance.build(data, RECIPES[EAR_BALANCE][3])
            data = head_ear_front.build(
                data, root, views, setback_mm=RECIPES[EAR_FRONT][3]
            )
            stage = EAR_POSTERIOR
        if stage == EAR_BALANCE:
            return head_ear_balance.build(data, amount)
        if stage == EAR_FRONT:
            return head_ear_front.build(data, root, views, setback_mm=amount)
        if stage == EAR_POSTERIOR:
            return head_ear_posterior.build(data, views, sigma=amount)
        raise ValueError("귀 조형 단계를 확인하세요.")


def run(root, request):
    from scripts import (
        head_canthus,
        head_concha,
        head_concha_base,
        head_corner_arc,
        head_ear_fork,
        head_ear_inner,
        head_ear_sweep,
        head_ear_tilt,
        head_eye_spacing,
        head_helix_arc,
        head_helix_crown,
        head_helix_lobe,
        head_helix_roll,
        head_inner_depth,
        head_iris,
        head_lash_depth,
        head_lid_refit,
        head_lower_arc,
        head_lower_rim,
        head_neck_base,
        head_neck_transition,
        head_socket_depth,
        head_tragus,
    )
    from scripts import head_chin_polish as chin
    from scripts import head_helix_shear as helix
    from scripts import head_lower_lip as lip
    from scripts import head_profile_register as register

    amount, fair, revision = options(request)
    key = request.get(head_sequence.RESUME)
    entries = work_review.entries(root)
    if (
        not isinstance(key, str)
        or key not in entries
        or not key.startswith(register.KEY_PREFIX)
        or CAMERA not in entries
    ):
        raise ValueError("정면 적층 원본과 카메라 검수본을 확인하세요.")
    camera = entries[CAMERA]
    work_review.read_asset(root, camera, work_review.MODEL)
    source = (root / camera[work_review.MODEL]["path"]).parent
    data = work_review.read_asset(root, entries[key], work_review.MODEL)
    model = helix.geometry.parse_binary_model(data, readonly=True)
    faces = helix.surface.read_part(model, 0)[3]
    if hashlib.sha256(faces.astype("<u4").tobytes()).hexdigest() not in (
        TOPOLOGY,
        MIRRORED_TOPOLOGY,
    ):
        raise ValueError("이 두상의 정점 연결 구조를 지원하지 않습니다.")
    stage = request[STAGE]
    builders = {
        ARC: head_helix_arc.build,
        ROLL: head_helix_roll.build,
        CROWN: head_helix_crown.build,
        LOBE: head_helix_lobe.build,
        INNER_EAR: head_ear_inner.build,
        CONCHA: head_concha.build,
        CONCHA_BASE: head_concha_base.build,
        CONCHA_SEQUENCE: build_concha_sequence,
        NECK_BASE: head_neck_base.build,
        LASH_REFIT: head_lid_refit.build_lashes,
        LID_REFIT: head_lid_refit.build,
        EYE_SPACING: lambda blob, mm: head_eye_spacing.build(blob, mm, 1.5 * mm),
        LASH_DEPTH: head_lash_depth.build,
        INNER_DEPTH: head_inner_depth.build,
        SOCKET_TRIAL: head_socket_depth.build,
        CORNER_ARC: head_corner_arc.build,
        CANTHUS: head_canthus.build,
        FRONT_LINER: head_lid_refit.build_front_liner,
        LOWER_ARC: head_lower_arc.build,
        LOWER_RIM: head_lower_rim.build_band,
        IRIS_TONE: head_iris.build,
        NECK_TRANSITION: head_neck_transition.build,
        TRAGUS: head_tragus.build,
        EAR_FORK: head_ear_fork.build,
        EAR_SWEEP: head_ear_sweep.build,
        EAR_TILT: head_ear_tilt.build,
        HELIX_SEQUENCE: build_helix_sequence,
        CHIN: chin.build,
        LIP: lip.build,
        HELIX: lambda blob, value: helix.build(blob, value, fair),
    }
    if stage in SOURCES and key != SOURCES[stage]:
        raise ValueError(f"이 단계는 {SOURCES[stage]} 검수본에서 시작합니다.")
    if stage in EAR_REFINEMENTS:
        views = register.ear.inputs(root, source)[0]
        blob = refine_ear(data, root, views, stage, amount)
    elif stage in EYE_SOURCES:
        blob = build_eyes(data, stage, amount)
    else:
        blob = builders[stage](data, amount)
    digest = hashlib.sha256(blob).hexdigest()
    if revision and digest != request[EXPECTED]:
        raise ValueError("미리보기와 조형 결과가 다릅니다.")
    extra = {}
    if stage in (INNER_DEPTH, SOCKET_TRIAL):
        extra["protectedEarVertices"] = register.check_project_ears(root, blob)
        if not revision:
            register.check_blink_strips(blob)
        from scripts import head_corner_consistency

        views = register.ear.inputs(root, source)[0]
        comparison = head_corner_consistency.compare(root, views, data, blob)
        extra["cornerConsistency"] = comparison
        extra["requiresIndependentMapping"] = True
        extra["oppositeCornerIndices"] = [
            row["index"] for row in comparison["eyes"] if row["opposite"]
        ]
    if stage == LOWER_ARC:
        extra["lowerArc"] = head_lower_arc.compare(data, blob)
    if stage in (
        EYE_SPACING,
        LID_REFIT,
        LASH_REFIT,
        LOWER_ARC,
        FRONT_LINER,
        CANTHUS,
        CORNER_ARC,
        INNER_DEPTH,
        SOCKET_TRIAL,
        LASH_DEPTH,
    ):
        views = register.ear.inputs(root, source)[0]
        extra["eyeReview"] = inspect_eyes(data, blob, views)
        extra["originalProjection"] = head_iris.projected_poles(data, views)
        if stage == LASH_DEPTH:
            extra["mappedLiner"] = head_lash_depth.compare(root, views, data, blob)
        if stage == CORNER_ARC:
            extra["cornerArc"] = head_corner_arc.compare(data, blob)
        if stage in (CANTHUS, CORNER_ARC, INNER_DEPTH, SOCKET_TRIAL):
            extra["canthus"] = {
                "before": head_canthus.inspect(data, views),
                "after": head_canthus.inspect(blob, views),
            }
        if stage in (
            LID_REFIT,
            LASH_REFIT,
            LOWER_ARC,
            FRONT_LINER,
            CANTHUS,
            CORNER_ARC,
            LASH_DEPTH,
        ):
            extra["lidTolerance"] = head_lid_refit.compare_fit(
                data, blob, views, extra["eyeReview"]
            )
    if stage in (
        LOWER_RIM,
        IRIS_TONE,
        EYE_SPACING,
        LID_REFIT,
        LASH_REFIT,
        LOWER_ARC,
        FRONT_LINER,
        CANTHUS,
        CORNER_ARC,
        INNER_DEPTH,
        SOCKET_TRIAL,
        LASH_DEPTH,
    ):
        views = register.ear.inputs(root, source)[0]
        extra["pupilProjection"] = head_iris.projected_poles(blob, views)
    if stage == NECK_TRANSITION:
        extra["neckAngles"] = head_neck_transition.compare(data, blob)
    if stage in (NECK_BASE, NECK_TRANSITION):
        views = register.ear.inputs(root, source)[0]
        extra["neckBase"] = head_neck_base.compare(root, views, data, blob)
    if stage in (EAR_FORK, CONCHA, CONCHA_BASE):
        extra["earSections"] = head_ear_fork.compare(data, blob)
    if stage in (TRAGUS, CONCHA_SEQUENCE):
        extra["tragusProfile"] = {
            "before": head_tragus.measure(data),
            "after": head_tragus.measure(blob),
        }
    if stage in (CONCHA_BASE, TRAGUS, CONCHA_SEQUENCE):
        extra["earLandmarks"] = {
            "before": head_concha_base.landmarks(data),
            "after": head_concha_base.landmarks(blob),
        }
    if stage == EAR_SWEEP:
        extra["earThickness"] = head_ear_sweep.compare(data, blob)
    if stage == EAR_TILT:
        views = register.ear.inputs(root, source)[0]
    if stage == EAR_TILT or stage in EAR_REFINEMENTS:
        extra["earProfile"] = head_ear_tilt.compare(data, blob, views)
    if stage in EYE_SOURCES:
        views = register.ear.inputs(root, source)[0]
        if revision:
            extra["eyeReview"] = inspect_eyes(data, blob, views)
    with tempfile.TemporaryDirectory(dir=root) as folder:
        temp = Path(folder)
        before = temp / "before"
        before.mkdir()
        (before / register.stage.MODEL).write_bytes(data)
        workers = register.expression.MAX_WORKERS
        if revision:
            (temp / register.stage.MODEL).write_bytes(blob)
            register.run(root, source, before, temp, revision, workers=workers)
            result_dir = root / (register.stage.REVISION_PREFIX + revision)
        else:
            if stage in EYE_SOURCES:
                extra["eyeReview"] = inspect_preview(
                    register, root, source, before, blob, temp, workers, data, views
                )
            else:
                register.inspect_candidate(root, source, before, blob, temp, workers)
            result_dir = temp / register.VIEW_DIR
        report = json.loads((result_dir / register.blink.REPORT).read_text())
    return {
        **extra,
        "stage": stage,
        "sourceHash": hashlib.sha256(data).hexdigest(),
        "sha256": digest,
        "meanIoU": report["meanIoU"],
        "iou": [row["iou"] for row in report["views"]],
        "registered": bool(revision),
        "reviewId": register.KEY_PREFIX + revision if revision else None,
    }
