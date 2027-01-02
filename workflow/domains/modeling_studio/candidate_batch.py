"""한 원본의 국소 후보를 선별한다. 저장용 해시 발급은 전체 미리보기 전용이다."""

import hashlib

import numpy as np

from . import (
    contract,
    region_tools,
    region_transfer,
    region_trial,
    surface,
    work_review,
)
from .geometry import parse_binary_model

FIELD = "candidateBatch"
MAX_CANDIDATES = 16
OPERATION = "operation"
PART = "part"
SOURCE_HASH = "sourceHash"
ALLOWED_FIELDS = {
    region_trial.TEMPLATE,
    FIELD,
    PART,
    SOURCE_HASH,
    work_review.FIELD,
    "project",
    "revision",
}
EDIT_FIELDS = {
    PART,
    OPERATION,
    region_tools.PAIRS,
    region_tools.CURVE,
    region_tools.HEIGHTS,
    region_tools.FEATHER,
    region_tools.RADII,
    region_transfer.LOCKS,
    surface.MIRROR_OFFSETS,
    "radius",
    "iterations",
}


def source_for_request(root, request, read_model):
    """검수 ID가 있으면 해당 파일만 읽고 요청 해시 불일치 시 등록본으로 대체하지 않는다."""
    if work_review.FIELD not in request:
        return read_model()
    key = request[work_review.FIELD]
    items = work_review.entries(root)
    if not isinstance(key, str) or key not in items:
        raise ValueError("작업 검수본을 찾을 수 없습니다.")
    return work_review.read_asset(root, items[key], contract.MODEL_KIND)


class CandidateBatch:
    def __init__(self, source, part):
        model = parse_binary_model(source, readonly=True)
        self.part = part
        item = surface.read_part(model, part)
        surface.require_editable(model, item)
        self.points, self.faces = item[2:4]
        self.points.setflags(write=False)
        self.faces.setflags(write=False)
        self.data = surface.surface_data(self.points, self.faces)
        self.solver = region_tools.DeformationBatch(self.points, self.data)

    def coordinates(self, edit):
        if not isinstance(edit, dict) or edit.keys() - EDIT_FIELDS:
            raise ValueError("지원하는 국소 변형 필드를 확인하세요.")
        if (
            type(edit.get(PART)) is not int
            or edit[PART] != self.part
            or edit.get(OPERATION) not in region_tools.OPERATIONS
        ):
            raise ValueError("동일 부품의 ARAP, 경계 보간 또는 패스 높이 조절만 묶을 수 있습니다.")
        mirror = edit.get(surface.MIRROR_OFFSETS, False)
        if type(mirror) is not bool:
            raise ValueError("대칭 복사 여부를 확인하세요.")
        result = self.solver.deform(edit)
        if mirror:
            result = surface.mirror_offsets(self.points, result)
        region_transfer.verify(
            self.points, result, self.faces, edit.get(region_transfer.LOCKS, [])
        )
        return result

    def measure(self, edit, trial=None):
        if trial is not None:
            edit = trial.expand(edit)
        result = self.coordinates(edit)
        if trial is not None:
            trial.verify(result)
        distance = np.linalg.norm(result - self.points, axis=1)
        changed = distance > 1e-8
        # 변 길이 변화는 국소 늘어남을 찾는 참고값이다. 충돌 검사는 별도로 수행한다.
        edges, lengths = self.data[3:5]
        selected = changed[edges].any(axis=1) & (lengths > 0)
        a, b = edges[selected].T
        strain = abs(
            np.linalg.norm(result[a] - result[b], axis=1) / lengths[selected] - 1
        )
        return dict(
            moved=int(changed.sum()),
            maxMove=float(distance.max()),
            edgeStrainP95=float(np.percentile(strain, 95)) if len(strain) else 0.0,
            positionHash=hashlib.sha256(result.tobytes()).hexdigest(),
        )


def screen(source, request):
    if request.keys() - ALLOWED_FIELDS:
        raise ValueError("일괄 선별은 전체 미리보기 또는 저장 요청과 분리하세요.")
    candidates = request[FIELD]
    if not isinstance(candidates, dict) or not 1 <= len(candidates) <= MAX_CANDIDATES:
        raise ValueError("후보 이름과 편집을 1~16개 지정하세요.")
    if hashlib.sha256(source).hexdigest() != request[SOURCE_HASH]:
        raise ValueError("기준 모델 해시가 다릅니다.")
    batch = CandidateBatch(source, request[PART])
    trial = None
    if region_trial.TEMPLATE in request:
        trial = region_trial.RegionTrial(batch.points, **request[region_trial.TEMPLATE])
        if trial.source_hash != request[SOURCE_HASH]:
            raise ValueError("부위 템플릿의 원본이 다릅니다.")
    outputs = {}
    for name, edit in candidates.items():
        try:
            outputs[name] = batch.measure(edit, trial)
        except (
            KeyError,
            TypeError,
            ValueError,
            OverflowError,
            RuntimeError,
            np.linalg.LinAlgError,
        ) as exc:
            outputs[name] = dict(error=str(exc))
    return dict(
        sourceHash=request[SOURCE_HASH],
        candidates=outputs,
        systemPreparations=batch.solver.preparations,
        safeToApply=False,
        requiresFullPreview=True,
    )
