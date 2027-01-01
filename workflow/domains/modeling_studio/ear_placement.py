"""같은 원화 좌표계에서 귀 외곽의 위치 차이와 위치 보정 후의 형상 차이를 분리한다."""

import numpy as np
from .outline_distance import compare_outlines, sample_outline


def _frame(points):
    samples = sample_outline(points)
    center = (samples.min(0) + samples.max(0)) / 2
    size = np.ptp(samples, axis=0)
    values, axes = np.linalg.eigh(np.cov(samples.T))
    # 원형에 가까운 외곽은 장축 방향을 특정할 수 없다.
    angle = None
    if values[-1] > 1.1 * values[0]:
        angle = float(np.degrees(np.arctan2(*axes[:, -1])) % 180)
    return center, size, angle


def compare_placement(reference, projected):
    """픽셀 좌표에서 후보에 더할 이동량을 반환한다. 실제 카메라와 정점은 그대로 둔다."""
    target, size, angle = _frame(reference)
    current, actual, tilt = _frame(projected)
    offset = target - current
    difference = None
    if angle is not None and tilt is not None:
        difference = (angle - tilt + 90) % 180 - 90
    return dict(
        offsetPx=offset.tolist(),
        sizeDeltaPx=(size - actual).tolist(),
        tiltDeltaDegrees=difference,
        fixedMeanPx=compare_outlines(reference, projected)["meanPx"],
        centeredMeanPx=compare_outlines(reference, np.asarray(projected) + offset)[
            "meanPx"
        ],
    )


def align_depth(depth, visible, offset_px):
    """원화로 이동한 깊이와 유효 마스크를 반환한다. 가림 경계를 가로지르는 보간은 버린다."""
    from scipy.ndimage import shift

    values = np.asarray(depth, float)
    mask = np.asarray(visible)
    offset = np.asarray(offset_px, float)
    if values.ndim != 2 or values.shape != mask.shape or mask.dtype != bool:
        raise ValueError("깊이와 가시 영역은 같은 크기의 2차원 배열이어야 합니다.")
    if offset.shape != (2,) or not np.isfinite(offset).all():
        raise ValueError("수평·수직 픽셀 이동량이 필요합니다.")
    valid = mask & np.isfinite(values)
    aligned = shift(np.where(valid, values, 0), offset[::-1], order=1)
    coverage = shift(valid.astype(float), offset[::-1], order=1)
    aligned[coverage < 1 - 1e-9] = np.nan
    return aligned, np.isfinite(aligned)


def relative_errors(reference, candidates, regions, *, lock_baseline=False):
    """공통 가시 영역에서 편향을 제거한다. 동일 카메라의 국소 수정은 첫 후보의 편향으로 고정할 수 있다."""
    expected = np.asarray(reference, float)
    stack = np.asarray(candidates, float)
    masks = np.asarray(regions)
    if (
        expected.ndim != 2
        or stack.ndim != 3
        or not len(stack)
        or masks.ndim != 3
        or masks.dtype != bool
        or stack.shape[1:] != expected.shape
        or masks.shape[1:] != expected.shape
    ):
        raise ValueError("기준 깊이, 후보 깊이 목록과 부위 마스크 목록을 확인하세요.")
    valid = np.isfinite(expected) & np.isfinite(stack).all(0)
    if not valid.any():
        return [None] * len(masks)
    delta = expected - stack
    bias = np.median(delta[:, valid], axis=1)[:, None, None]
    delta -= bias[:1] if lock_baseline else bias
    rows = []
    for area in masks:
        usable = area & valid
        count = int(usable.sum())
        if count < 20 or count < area.sum() * 0.45:
            rows.append(None)
            continue
        values = delta[:, usable]
        rows.append(
            dict(
                samples=count,
                meanAbsolute=np.abs(values).mean(1).tolist(),
                signedMedian=np.median(values, axis=1).tolist(),
            )
        )
    return rows


def deformation_weights(gains, *, penalty: float, threshold: float = 0.5) -> np.ndarray:
    """시점별·정점별 깊이 편차 감소량으로 후보 변형 비율을 구한다. 가려진 표본은 0이다."""
    values = np.asarray(gains, float)
    if values.ndim != 2 or values.shape[0] < 2 or not np.isfinite(values).all():
        raise ValueError("두 시점 이상의 유한한 정점별 편차 감소량이 필요합니다.")
    if not np.isfinite([penalty, threshold]).all() or penalty < 1 or threshold < 0:
        raise ValueError("퇴행 가중치는 1 이상, 개선 문턱은 0 이상이어야 합니다.")
    support = np.maximum(values, 0).sum(axis=0)
    loss = np.maximum(-values, 0).sum(axis=0)
    ratio = np.clip((support - penalty * loss) / (support + loss + 1), 0, 1)
    enough_views = (values > threshold).sum(axis=0) >= 2
    return ratio * ratio * (3 - 2 * ratio) * enough_views


def depth_guard_vertices(
    original_faces, edited_faces, original_depth, edited_depth, region, *, threshold_mm
):
    """동일 시점의 깊이 급변 픽셀에서 수정 전후에 보이는 두 삼각형의 정점을 보호한다.

    두 렌더는 동일한 정점 번호를 쓰며 배경은 음수로 표시한다.
    한쪽에서만 보이는 영역은 별도 실루엣 검수에 남긴다.
    """
    mask = np.asarray(region)
    before, after = np.asarray(original_faces), np.asarray(edited_faces)
    source, target = np.asarray(original_depth, float), np.asarray(edited_depth, float)
    if (
        mask.ndim != 2
        or mask.dtype != bool
        or source.shape != mask.shape
        or target.shape != mask.shape
    ):
        raise ValueError("같은 크기의 2차원 깊이맵과 부위 마스크가 필요합니다.")
    for faces in (before, after):
        if faces.shape != (*mask.shape, 3) or not np.issubdtype(
            faces.dtype, np.integer
        ):
            raise ValueError("각 픽셀의 정점 번호 세 개가 필요합니다.")
    if not np.isfinite(threshold_mm) or threshold_mm <= 0:
        raise ValueError("양의 깊이 변화 기준이 필요합니다.")
    visible = (
        mask
        & (before >= 0).all(-1)
        & (after >= 0).all(-1)
        & np.isfinite(source)
        & np.isfinite(target)
    )
    changed = np.zeros_like(mask)
    changed[visible] = abs(source[visible] - target[visible]) > threshold_mm
    return np.unique(np.concatenate([before[changed], after[changed]]))


def landmark_consistency(cameras, observations, fit_slots):
    """같은 해부 기준점의 2×4 직교 투영 행렬과 픽셀 좌표를 받는다.

    지정한 시점으로만 3D 위치를 복원하고 나머지는 검증용으로 보존한다.
    좌우 귀를 함께 쓰면 호출자가 대칭 변환과 창 원점을 행렬에 반영해야 한다.
    """
    slots = tuple(fit_slots)
    if (
        len(set(slots)) != len(slots)
        or len(slots) < 2
        or not set(slots) < set(observations)
    ):
        raise ValueError(
            "서로 다른 정합 시점 두 개 이상과 별도 검증 시점이 필요합니다."
        )
    if not observations.keys() <= cameras.keys():
        raise ValueError("기준점에 대응하는 카메라가 없습니다.")
    matrices = {i: np.asarray(cameras[i], float) for i in observations}
    pixels = {i: np.asarray(xy, float) for i, xy in observations.items()}
    for i, matrix in matrices.items():
        if (
            matrix.shape != (2, 4)
            or pixels[i].shape != (2,)
            or not np.isfinite(matrix).all()
            or not np.isfinite(pixels[i]).all()
        ):
            raise ValueError("카메라 행렬과 기준점 좌표를 확인하세요.")
    design = np.vstack([matrices[i][:, :3] for i in slots])
    target = np.concatenate([pixels[i] - matrices[i][:, 3] for i in slots])
    point, _, rank, _ = np.linalg.lstsq(design, target, rcond=None)
    if rank < 3:
        raise ValueError("정합 시점만으로 3차원 위치를 결정할 수 없습니다.")
    errors = []
    for slot, matrix in matrices.items():
        delta = matrix @ np.r_[point, 1] - pixels[slot]
        errors.append(
            dict(
                slot=slot,
                heldOut=slot not in slots,
                deltaPx=delta.tolist(),
                distancePx=float(np.linalg.norm(delta)),
            )
        )
    return dict(pointMm=point.tolist(), errors=errors)
