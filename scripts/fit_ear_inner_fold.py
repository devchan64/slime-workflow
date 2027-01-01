"""r27.1 세분화 두상에서 두피를 고정하고 후연과 내부 접힘을 순서대로 조형한다."""

import hashlib
import json
from dataclasses import asdict, dataclass

import numpy as np

from scripts.ear_section_trace import REAR_SLOT
from scripts.fit_ear_rear_band import SOURCE_HASH
from scripts.review_ear_batch import review
from scripts.review_ear_landmarks import CENTERS, CROP_HALF, CROP_TOP
from workflow.domains.modeling_studio import depth_contours as dc
from workflow.domains.modeling_studio import (
    geometry,
    head_sheet,
    lip_profile,
    replay_brow,
    replay_lid_fit,
    surface,
)
from workflow.domains.modeling_studio.replay_aperture import smooth


@dataclass(frozen=True)
class Fold:
    depth_mm: float
    column_px: float
    lower_fraction: float
    support_mm: float = 0.0

    def __post_init__(self):
        if not (
            0 <= self.depth_mm <= 3
            and 80 <= self.column_px <= 92
            and 0 <= self.lower_fraction <= 1
            and 0 <= self.support_mm <= 1.1
        ):
            raise ValueError("귀 접힘 강도와 위치가 실험 범위를 벗어났습니다.")


def rim(points):
    """ear179의 외곽 보정. 입력은 미터 단위이고 조형 좌표는 mm다."""
    x, y, z = points.T * 1000
    u, b = abs(x), -z
    result = points.copy()
    w = smooth((u - 76) / 5) * smooth((y - 798) / 16) * smooth((849 - y) / 10)
    result[:, 2] -= 0.001 * 0.7 * w * smooth((b - 40) / 5) * smooth((821 - y) / 8)
    root = 2 * w * np.exp(-(((u - 80) / 3.8) ** 2) - ((b - 39) / 6) ** 2)
    edge = (
        0.55
        * smooth((830 - y) / 12)
        * smooth((u - 82) / 8)
        * smooth((y - 782) / 19)
        * smooth((b - 9) / 16)
    )
    inset = (
        2.5
        * w
        * np.exp(-(((b - 38) / 4) ** 2))
        * smooth((u - 81) / 5)
        * smooth((94 - u) / 4)
    )
    result[:, 0] += np.sign(x) * 0.001 * (root + edge - inset)
    return result.astype(np.float32).astype(float)


def fold_field(points, view):
    """좌우를 같은 카메라에 투영하고 반복 후보가 공유하는 위치와 가중치를 계산한다."""
    x, y, z = points.T * 1000
    u, b = abs(x), -z
    xy = dc.project(np.c_[-u, y, -b] * 0.001, REAR_SLOT, view)
    column = xy[:, 0] - (CENTERS[REAR_SLOT] - CROP_HALF)
    row = xy[:, 1] - (dc.FRAME_IMAGE_SHAPE[0] - head_sheet.SIZE) // 2 - CROP_TOP
    curve = -3 * smooth((810 - y) / 11) + 0.005 * (row - 86) ** 2
    weight = (
        smooth((u - 80) / 5)
        * smooth((93 - u) / 4)
        * smooth((b - 27) / 6)
        * smooth((y - 795) / 10)
        * smooth((846 - y) / 10)
    )
    return column, curve, weight, smooth((818 - y) / 11)


def sculpt(points, field, spec):
    """고정 뒤사선 깊이축을 따라 대칭 이동한다. 아래쪽은 단면 폭 보존을 위해 독립 조절한다."""
    column, curve, weight, lower = field
    line = spec.column_px + curve
    delta = (
        weight
        * spec.depth_mm
        * (
            np.exp(-(((column - line) / 4.8) ** 2))
            - 0.48 * np.exp(-(((column - 78) / 5) ** 2))
        )
    )
    delta *= 1 - (1 - spec.lower_fraction) * lower
    result = points.copy()
    result[:, 0] -= np.sign(points[:, 0]) * delta * 0.000766
    result[:, 2] += delta * 0.000643
    result = result.astype(np.float32).astype(float)
    support = weight * lower * spec.support_mm * np.exp(-(((column - 84) / 10) ** 2))
    result[:, 0] += np.sign(points[:, 0]) * support * 0.000766
    result[:, 2] -= support * 0.000643
    return result.astype(np.float32).astype(float)


def shape_many(points, faces, view, presets):
    """변위 가능 정점만 반복 조형한다. 경계에 걸친 면도 원래 순서로 변형 검사에 포함한다."""
    base = rim(points)
    field = fold_field(base, view)
    active = field[2] > 0
    local = base[active]
    local_field = tuple(values[active] for values in field)
    variable = active | np.any(points != base, axis=1)
    region = faces[variable[faces].any(axis=1)]
    for spec in presets:
        candidate = base.copy()
        candidate[active] = sculpt(local, local_field, spec)
        lip_profile.deformation_report(points, candidate, region)
        yield candidate


def inputs(blob, camera):
    """검수와 생성에 동일한 기준 GLB와 고정 카메라만 허용한다."""
    if (
        hashlib.sha256(blob).hexdigest() != SOURCE_HASH
        or hashlib.sha256(camera).hexdigest() != replay_lid_fit.CAMERA_HASH
    ):
        raise ValueError("세분화 두상과 고정 카메라를 확인하세요.")
    points, faces = surface.read_part(
        geometry.parse_binary_model(blob, readonly=True), 0
    )[2:4]
    return points, faces, json.loads(camera)


def candidates(blob, camera, presets):
    """검수한 매개변수의 GLB를 생성한다. 등록과 채택은 수행하지 않는다."""
    points, faces, views = inputs(blob, camera)
    for candidate in shape_many(points, faces, views[REAR_SLOT], presets):
        yield replay_brow.build(blob, lambda _, result=candidate: result)


def preview(blob, camera, presets, masks, depth):
    """후보별 GLB 직렬화 없이 8방향 비교 자료와 재생성에 필요한 매개변수를 반환한다."""
    points, faces, views = inputs(blob, camera)
    specs = tuple(presets)
    models = [points, *shape_many(points, faces, views[REAR_SLOT], specs)]
    reports, panels = review(models, faces, views, masks, depth)
    for report, spec, model in zip(reports, specs, models[1:], strict=True):
        report.update(
            sourceHash=SOURCE_HASH,
            parameters=asdict(spec),
            positionHash=hashlib.sha256(model.astype("<f4").tobytes()).hexdigest(),
        )
    return reports, panels
