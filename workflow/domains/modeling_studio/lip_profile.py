"""r27.88 입술 절개선을 고정하고 윗입술과 아랫입술의 외피만 대칭 조형한다."""

from dataclasses import asdict, dataclass, fields
import hashlib
import math
import numpy as np

from . import (
    facial_expression,
    geometry,
    head_sequence,
    replay_brow,
    replay_mouth,
    surface,
    work_review,
)

STAGE = "lipProfile"
OPTIONS = "lipProfile"
SOURCE, DIGEST = head_sequence.STEPS[-1]
ROWS = 11
LIMIT_MM = 1.0


def rims(points, faces):
    """절개 양끝의 입꼬리를 공유하고 복제된 아래쪽 정점이 원래 행 순서로 이어지는지 확인한다."""
    half = replay_mouth.HALF_COUNT
    upper = replay_mouth.SEAM_CENTER + np.arange(-half, half + 1) % replay_mouth.STRIDE
    if upper.max() >= len(points):
        raise ValueError("절개 두상의 정점이 부족합니다.")
    first = upper[0]
    neighbors = np.unique(faces[(faces == first).any(1)])
    starts = neighbors[neighbors > upper.max() + replay_mouth.STRIDE]
    candidates = []
    for start in starts:
        lower = np.r_[first, start + np.arange(len(upper) - 2), upper[-1]]
        if lower.max() >= len(points):
            continue
        if np.max(np.linalg.norm(points[upper] - points[lower], axis=1)) < 0.001:
            candidates.append(lower)
    if len(candidates) != 1:
        raise ValueError("아랫입술의 독립 절개선을 확인하세요.")
    lower = candidates[0]
    for line in (upper, lower):
        local = faces[np.isin(faces, line).sum(1) >= 2]
        edges = np.sort(
            np.vstack([local[:, [0, 1]], local[:, [1, 2]], local[:, [2, 0]]]), axis=1
        )
        for edge in np.sort(np.column_stack((line[:-1], line[1:])), axis=1):
            if np.count_nonzero((edges == edge).all(1)) != 2:
                raise ValueError("외피와 구강 내벽의 연결이 끊겼습니다.")
    return upper, lower


@dataclass(frozen=True)
class Profile:
    upperDepthMm: float = 0.0
    lowerDepthMm: float = 0.0
    cupidBowMm: float = 0.0
    tubercleMm: float = 0.0
    upperRollMm: float = 0.0
    lowerRollMm: float = 0.0

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if (
                type(value) not in (int, float)
                or not -LIMIT_MM <= value <= LIMIT_MM
                or not math.isfinite(value)
            ):
                raise ValueError(f"{field.name}은 ±{LIMIT_MM}mm 이내로 지정하세요.")

    @classmethod
    def parse(cls, raw):
        if (
            not isinstance(raw, dict)
            or not raw
            or raw.keys() - {f.name for f in fields(cls)}
        ):
            raise ValueError("입술 조형 설정과 단위를 확인하세요.")
        return cls(**raw)


FINISHED_PROFILE = Profile(lowerDepthMm=-0.2, lowerRollMm=-0.4)


def profile_grid():
    """절개 양쪽의 동일한 각도 열을 짝지으며 공유 입꼬리와 접촉선은 제외한다."""
    half = replay_mouth.HALF_COUNT
    cols = np.arange(1 - half, half)
    rows = np.r_[-ROWS:0, 1 : ROWS + 1][:, None]
    indices = (
        replay_mouth.SEAM_CENTER
        + rows * replay_mouth.STRIDE
        + cols % replay_mouth.STRIDE
    )
    return indices, rows, abs(cols) / half


def shape(points, profile):
    """외피의 행 방향으로 둥근 단면을 만들고 입술 경계의 접선을 유지한다. 단위는 mm다."""
    indices, rows, lateral = profile_grid()
    result = points.copy()
    fade = facial_expression.smooth((1 - lateral) / 0.44)
    upper = rows < 0
    distance = abs(rows)

    def bell(center, width):
        return np.exp(-(((distance - center) / width) ** 2))

    window = (
        fade
        * facial_expression.smooth((ROWS + 1 - distance) / 5)
        * facial_expression.smooth((distance - 1) / 3)
    )
    # 양 봉우리와 중앙 결절의 높이·전후 방향을 별도로 제어한다.
    peaks = np.exp(-(((lateral - 0.27) / 0.16) ** 2))
    center = np.exp(-((lateral / 0.22) ** 2))
    bow = profile.cupidBowMm * (peaks - 0.45 * center) * bell(5, 2.7)
    depth = np.where(
        upper,
        profile.upperDepthMm * bell(5, 3.4)
        + profile.tubercleMm * center * bell(3, 2.3),
        profile.lowerDepthMm * bell(5, 3.8),
    )
    roll = np.where(upper, profile.upperRollMm, profile.lowerRollMm)
    dy = np.where(upper, bow, 0) + np.sign(rows) * roll * bell(4, 3)
    dz = depth + roll * (bell(3, 2.6) - bell(7, 2.6))
    result[indices, 1] += window * dy / 1000
    result[indices, 2] += window * dz / 1000
    return result


def deformation_report(points, adjusted, faces):
    """편집 영역 주변의 뒤집힘과 국소 면적 붕괴를 내보내기 전에 차단한다."""
    moved = np.any(points != adjusted, axis=1)
    region = faces[moved[faces].any(1)]
    if not len(region):
        return dict(vertices=0, minAreaRatio=1.0, maxAreaRatio=1.0)

    def vectors(mesh):
        a, b, c = mesh[region].transpose(1, 0, 2)
        return np.cross(b - a, c - a)

    before, after = vectors(points), vectors(adjusted)
    ratio = np.linalg.norm(after, axis=1) / np.maximum(
        np.linalg.norm(before, axis=1), 1e-20
    )
    if (
        not np.isfinite(ratio).all()
        or np.any((before * after).sum(1) <= 0)
        or ratio.min() < 0.25
        or ratio.max() > 4
    ):
        raise ValueError(
            "조형 영역의 면이 뒤집히거나 과도하게 늘어났습니다. 조형량을 낮추세요."
        )
    return dict(
        vertices=int(moved.sum()),
        minAreaRatio=float(ratio.min()),
        maxAreaRatio=float(ratio.max()),
    )


def from_reviews(root, *, profile):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.88 기준본이 필요합니다.")
    blob = work_review.read_asset(root, item, work_review.MODEL)
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("입술 조형 기준본의 해시가 다릅니다.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    upper, lower = rims(points, faces)
    adjusted = shape(points, profile)
    seam = np.r_[upper, lower]
    if not np.array_equal(adjusted[seam], points[seam]):
        raise ValueError("입술 절개선이 이동했습니다.")
    metrics = deformation_report(points, adjusted, faces)
    metrics.update(before=prominence(points, faces), after=prominence(adjusted, faces))
    result = (
        replay_brow.build(blob, lambda _: adjusted) if metrics["vertices"] else blob
    )
    return result, dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        lipProfile=asdict(profile),
        deformation=metrics,
    )


SECTION_X_MM = (0, 5, 12, 18)


def sections(points, faces):
    """얼굴 중심부터 입꼬리까지 X 고정 평면으로 실제 삼각형을 잘라 YZ 선분을 반환한다."""
    xyz = points * 1000
    # 창 안에 정점이 없는 긴 면도 보존한다.
    local = faces[
        (xyz[:, 1][faces].min(1) < 780)
        & (xyz[:, 1][faces].max(1) > 757)
        & (xyz[:, 2][faces].max(1) > 68)
    ]
    triangles = xyz[local]
    for x in SECTION_X_MM:
        side = triangles[:, :, 0] > x
        ids = side.any(1) & ~side.all(1)
        a = triangles[ids]
        b = np.roll(a, 1, axis=1)
        cross = (a[:, :, 0] > x) != (b[:, :, 0] > x)
        starts, ends = a[cross], b[cross]
        t = (x - starts[:, 0]) / (ends[:, 0] - starts[:, 0])
        lines = (starts[:, 1:] + t[:, None] * (ends[:, 1:] - starts[:, 1:])).reshape(
            -1, 2, 2
        )
        yield x, lines


def prominence(points, faces):
    """절개 높이에서 약 1~9mm 떨어진 상하 구간의 최전방 Z를 측정한다. 조직 두께와 구별한다."""
    rows = []
    for x, lines in sections(points, faces):
        a, b = lines.transpose(1, 0, 2)

        def front(low, high):
            samples = [
                a[:, 1][(a[:, 0] >= low) & (a[:, 0] <= high)],
                b[:, 1][(b[:, 0] >= low) & (b[:, 0] <= high)],
            ]
            for y in (low, high):
                crossing = (a[:, 0] > y) != (b[:, 0] > y)
                p, q = a[crossing], b[crossing]
                samples.append(
                    p[:, 1] + (y - p[:, 0]) * (q[:, 1] - p[:, 1]) / (q[:, 0] - p[:, 0])
                )
            values = np.concatenate(samples)
            if not len(values):
                raise ValueError("입술 단면 표본이 없습니다.")
            return float(values.max())

        rows.append(dict(xMm=x, upperZmm=front(770, 778), lowerZmm=front(760, 767)))
    return rows
