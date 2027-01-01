"""r27.86의 눈꺼풀을 여섯 원화 윤곽에 맞추고 감은 눈과 안구 회전축을 보존한다."""

from threading import Lock
import hashlib
import json
import numpy as np
from scipy.ndimage import binary_dilation, distance_transform_edt, gaussian_filter
from . import (
    appearance,
    depth_contours,
    display_glb,
    eye_opening,
    face_motion_review,
    geometry,
    head_sheet,
    replay_aperture,
    replay_canthus,
    replay_inner_brow,
    replay_lashes,
    surface,
    trial_review,
    work_review,
)

SOURCE = "replay-eyeSpacing-r27.86"
DIGEST = "90adbe93d7b1b1de78cb08dbbeaf77edba062fde123fa2b7652541533e6d9a45"
CAMERA_HASH = "efd01a3a3e85d9ccc10b40434413b01f2e61e2f85a80dcc845162440f8de512e"
CENTERS_MM = np.array(
    [[i, j] for i in (20, 26, 34, 43, 51, 56) for j in (823, 830, 837)]
)
REGULARIZATION = 100.0
# r27.86에서 두 사선과 정면의 눈 경계 및 외피 경사를 함께 정합한 안쪽 기저 9개의 보정량이다.
INNER_ADJUSTMENT_MM = (
    -0.14952802684447083,
    -0.3542952149293107,
    -0.13412904055395833,
    0.1621428772817326,
    -0.7,
    0.1349029901600608,
    0.34241529852312663,
    -0.5224935278880681,
    0.35916380825455685,
    -0.29041468558277567,
    0.382871185856516,
    -0.18474322126993659,
    -0.37961861453768647,
    0.29248365632452555,
    -0.08192426543475696,
    -0.23585542896326,
    0.08691471199840098,
    -0.04495968868582949,
    0.1187973863143358,
    0.04266238263252999,
    0.0468528179197474,
    -0.04426851255919445,
    0.0829590209158499,
    -0.03783910903728919,
    0.04482769902255593,
    0.29641167686222936,
    -0.08866828455949116,
)
CORNER_SHIFT_MM = (-0.22, -0.55, 0.32)


def fields(points, pivot):
    """양쪽을 양의 X로 접어 같은 기저를 쓰고 안구 중심 방향의 성분을 제거한다."""
    x, y, z = points.T * 1000
    folded = np.stack([abs(x), y, z], 1)
    rel = folded - pivot * 1000
    radius = np.linalg.norm(rel, axis=1)
    unit = rel / np.maximum(radius, 1e-6)[:, None]
    smooth = replay_aperture.smooth
    weight = (
        smooth((abs(x) - 12) / 7)
        * smooth((65 - abs(x)) / 8)
        * smooth((y - 812) / 8)
        * smooth((847 - y) / 7)
        * smooth((z - 41) / 10)
        * smooth((33 - radius) / 7)
    )
    distance = (folded[:, None, :2] - CENTERS_MM) / [6, 5]
    field = weight[:, None] * np.exp(-np.sum(distance**2, axis=2))
    tangent = np.eye(3) - unit[:, :, None] * unit[:, None, :]
    tangent[:, 0] *= np.sign(x)[:, None]
    return (tangent[:, :, None, :] * field[:, None, :, None]).reshape(
        len(points), 3, 3 * len(CENTERS_MM)
    )


def boundary_equation(points, faces, parts, pivot, views, index, *, basis=fields):
    """안구 바로 바깥의 피부에서 원화 경계까지 부호 있는 거리와 변위의 투영 미분을 구한다."""
    slot, cx = eye_opening.CROPS[index]
    view = views[slot]
    zoom = eye_opening.ZOOM
    top = (appearance.FRAME_IMAGE_SHAPE[0] - head_sheet.SIZE) // 2 + eye_opening.TOP
    screen = depth_contours.project(points, slot, view)
    screen[:, :2] = (
        screen[:, :2] - [cx - eye_opening.WIDTH // 2, top] + 0.5
    ) * zoom - 0.5
    ids, bary = depth_contours.visible_triangle_samples(screen, faces)
    visible = eye_opening.exposure(parts[:3], index, views)
    target = eye_opening.reference(index)
    border = binary_dilation(visible) & ~visible
    border &= ids[: border.shape[0], : border.shape[1]] >= 0
    if not border.any():
        raise ValueError("안구 경계에서 피부 삼각형을 확인할 수 없습니다.")
    loc = np.where(border)
    samples = (points[faces[ids[loc]]] * bary[loc][:, :, None]).sum(1)
    projection = (
        depth_contours.project(np.eye(3) * 0.001, slot, view)
        - depth_contours.project(np.zeros((3, 3)), slot, view)
    )[:, :2].T
    distance = gaussian_filter(
        distance_transform_edt(~target) - distance_transform_edt(target), 3
    )
    grad = np.stack(np.gradient(distance)[::-1], axis=-1)[loc]
    jacobian = np.einsum("ni,ij,njk->nk", grad, projection, basis(samples, pivot))
    return jacobian, (distance[loc] - 0.5) / zoom


def fit_offsets(model, views, *, balance=False):
    parts, pivots = face_motion_review.pose(model, np.zeros(8))
    points, faces = surface.read_part(model, 0)[2:4]
    equations = [
        boundary_equation(points, faces, parts, pivots[0], views, i)
        for i in range(len(eye_opening.CROPS))
    ]
    matrix = np.vstack([a for a, _ in equations])
    residual = np.concatenate([b for _, b in equations])
    coefficients = np.linalg.solve(
        matrix.T @ matrix + REGULARIZATION * np.eye(matrix.shape[1]),
        -matrix.T @ residual,
    )
    x, y, z = points.T * 1000
    region = (abs(x) > 12) & (abs(x) < 65) & (y > 812) & (y < 847) & (z > 41)
    offsets = np.zeros_like(points)
    offsets[region] = (fields(points[region], pivots[0]) @ coefficients) * 0.001
    if balance:
        offsets += inner_adjustment(points, pivots[0])
    return offsets


def inner_adjustment(points, pivot):
    """안구 중심을 유지하며 눈구석 근처의 접선과 눈물언덕 위치를 좌우 대칭으로 보정한다."""
    x, y, z = points.T * 1000
    region = (abs(x) > 12) & (abs(x) < 65) & (y > 812) & (y < 847) & (z > 41)
    result = np.zeros_like(points)
    weights = np.zeros(3 * len(CENTERS_MM))
    weights[: len(INNER_ADJUSTMENT_MM)] = INNER_ADJUSTMENT_MM
    result[region] = (fields(points[region], pivot) @ weights) * 0.001
    smooth = replay_aperture.smooth
    influence = (
        np.exp(-(((abs(x) - 20) / 4) ** 2) - ((y - 826) / 4) ** 2)
        * smooth((z - 59) / 7)
        * smooth((76 - z) / 6)
    )
    dx, dy, dz = CORNER_SHIFT_MM
    result[:, 0] += 0.001 * dx * np.sign(x) * influence
    result[:, 1] += 0.001 * dy * influence
    result[:, 2] += 0.001 * dz * influence
    return result


def update_part(model, index, delta):
    """각 눈의 폐안 목표에서만 개안 보정을 빼고 다른 표정의 상대 변위는 유지한다."""
    _, primitive, points, faces, _ = surface.read_part(model, index)

    def vector(values):
        return model.append_accessor_values(
            values, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    opened = points + delta
    normals = surface.calculate_vertex_normals(opened, faces)
    primitive[display_glb.ATTRIBUTES].update(
        POSITION=vector(opened), NORMAL=vector(normals)
    )
    for side, target in enumerate(primitive[display_glb.TARGETS]):
        offset = model.read_accessor_values(
            target[geometry.VERTEX_POSITION_FIELD]
        ).copy()
        if index == 0 and side < 2:
            own = points[:, 0] * (1 - 2 * side) > 0
            offset[own] -= delta[own]
        if index != 0:
            offset -= delta
        target.update(
            POSITION=vector(offset),
            NORMAL=vector(
                surface.calculate_vertex_normals(opened + offset, faces) - normals
            ),
        )


_OFFSET_LOCK = Lock()
_OFFSETS = {}


def clear_offsets():
    """독립 실행 성능 측정 전 프로세스 내 변위만 해제한다."""
    with _OFFSET_LOCK:
        _OFFSETS.clear()


def _verified_offsets(source, camera, balance):
    """고정 GLB와 카메라를 매번 검증하고 두 모드별로 읽기 전용 변위만 보관한다."""
    digest = hashlib.sha256(source).hexdigest()
    camera_hash = hashlib.sha256(camera).hexdigest()
    if digest != DIGEST or camera_hash != CAMERA_HASH:
        raise ValueError("r27.86 원본과 r27.1 정합 카메라를 확인하세요.")
    key = (digest, camera_hash, bool(balance))
    with _OFFSET_LOCK:
        if key not in _OFFSETS:
            model = geometry.parse_binary_model(source, readonly=True)
            offsets = fit_offsets(model, json.loads(camera), balance=balance)
            offsets.setflags(write=False)
            _OFFSETS[key] = offsets
        return _OFFSETS[key]


def _inputs(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.86 검수본이 필요합니다.")
    source = work_review.read_asset(root, item, work_review.MODEL)
    camera = (root / trial_review.INPUTS / trial_review.VIEWS).read_bytes()
    return source, camera


def from_reviews(root, strength=1.0, *, balance=False):
    strength = replay_inner_brow.validate_strength(strength)
    source, camera = _inputs(root)
    return _apply(source, _verified_offsets(source, camera, balance), strength)


def _apply(source, offsets, strength):
    result = apply_generated(source, offsets * strength)
    return result, dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        eyeStrength=strength,
        blinkCheck=replay_lashes.verify_blink(result),
    )


def apply_generated(source, delta):
    """지정한 모델에서 계산한 변위를 피부와 속눈썹에 함께 적용한다."""
    model = geometry.parse_binary_model(source)
    update_part(model, 0, delta)
    for side, index in enumerate(replay_canthus.LASH_PARTS):
        roots = replay_lashes.upper_indices(side)
        update_part(
            model, index, np.repeat(delta[roots], replay_canthus.LASH_RING_SIZE, axis=0)
        )
    result = display_glb.compact_model(model)
    replay_aperture.check_closed_lids(result)
    return result


def balanced_from_reviews(root, strength=1.0):
    """기존 lidFit 검수본과 같은 원본에서 추가 보정까지 한 번에 재현한다."""
    return from_reviews(root, strength, balance=True)


MAX_BATCH = 4
START_METHOD = "spawn"


def _candidate(root, offsets, strength):
    source, camera = _inputs(root)
    if (
        hashlib.sha256(source).hexdigest() != DIGEST
        or hashlib.sha256(camera).hexdigest() != CAMERA_HASH
    ):
        raise ValueError("후보 생성 중 원본 또는 카메라가 변경됐습니다.")
    return _apply(source, offsets, strength)


def batch_from_reviews(root, strengths, *, balance=True):
    """고정된 두상에서 변위만 공유한다. 후보별 폐안·교차 검사를 마친 뒤 입력 순서로 반환하며 등록하지 않는다."""
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context
    from itertools import repeat

    if not isinstance(strengths, (list, tuple)) or not 1 <= len(strengths) <= MAX_BATCH:
        raise ValueError(f"조형 강도를 1~{MAX_BATCH}개 지정하세요.")
    values = [replay_inner_brow.validate_strength(v) for v in strengths]
    if len(set(values)) != len(values):
        raise ValueError("강도가 중복됐습니다.")
    if len(values) == 1:
        return [from_reviews(root, values[0], balance=balance)]
    source, camera = _inputs(root)
    offsets = _verified_offsets(source, camera, balance)
    with ProcessPoolExecutor(
        max_workers=len(values), mp_context=get_context(START_METHOD)
    ) as pool:
        return list(pool.map(_candidate, repeat(root), repeat(offsets), values))
