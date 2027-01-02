"""고정된 r27.256 안구의 둘레에서 정면과 양 사선 여섯 눈의 가림 경계를 맞춘다."""

from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256

import numpy as np

from scripts import head_eye_balance as balance
from scripts import head_liner_fit as liner
from workflow.domains.modeling_studio import eye_opening as eye

WORKER = None
# 개안 윤곽, 눈앞머리, 아이라인 IoU 순서. 정면 두 눈은 허용폭 없이 비교한다.
OBLIQUE_TOLERANCE = np.array([0.012, 0.04, 0.01])


def review_changes(row, base):
    delta = np.asarray(row) - np.asarray(base)
    if delta.shape != (6, 3) or not np.isfinite(delta).all():
        raise ValueError("여섯 눈의 세 가지 IoU를 확인하세요.")
    front = np.arange(len(delta))[:, None] < 2
    tolerance = np.zeros_like(delta, dtype=float)
    tolerance[2:] = OBLIQUE_TOLERANCE
    return {
        "delta": delta.tolist(),
        "warnings": np.argwhere((delta < 0) & (delta >= -tolerance - 1e-12)).tolist(),
        "review": np.argwhere(front & (delta < -1e-12)).tolist(),
        "mappingRequired": np.argwhere(~front & (delta < -tolerance - 1e-12)).tolist(),
    }


def initialize(folder, views):
    global WORKER
    data = (folder / liner.MODEL).read_bytes()
    if sha256(data).hexdigest() != balance.SPACING_HASH:
        raise ValueError("r27.256 두상이 필요합니다.")
    model = liner.geometry.parse_binary_model(data, readonly=True)
    parts = [liner.surface.read_part(model, i)[2:4] for i in eye.PARTS]
    p, f = parts[0]
    _, y, z = p.T * 1000
    ids, tri = np.unique(
        f[((y > 790) & (y < 868) & (z > 20))[f].any(1)], return_inverse=True
    )
    parts[0] = p[ids], tri.reshape(-1, 3)
    WORKER = (
        parts,
        views,
        [(eye.reference(i), liner.target(i)) for i in range(len(eye.CROPS))],
    )


def score(c):
    parts, views, targets = WORKER
    moved = [
        (balance.move(j, p, c, balance.SPACING_PIVOT), f)
        for j, (p, f) in enumerate(parts)
    ]
    rows = []
    for i, (target, line) in enumerate(targets):
        labels = eye.visible_parts(moved, i, views)
        actual = np.isin(labels, eye.PARTS[1:3])
        lash = np.isin(labels, liner.LASH_PARTS)
        rows.append(
            [
                (actual & target).sum() / (actual | target).sum(),
                eye.inner_corner_iou(actual, target, i),
                (lash & line).sum() / (lash | line).sum(),
            ]
        )
    return np.array(rows)


def quality(row, base):
    """원시 투영은 정면만 순위에 반영한다. 사선은 별도 왜곡 검증 후 참고한다."""
    gain = (row[:2] - base[:2]) * [1, 0.18, 0.2]
    return float(gain.sum() + 0.18 * np.minimum(gain, 0).sum())


def search(folder, views, rounds=8, workers=8):
    rng = np.random.default_rng(256)
    with ProcessPoolExecutor(
        max_workers=workers, initializer=initialize, initargs=(folder, views)
    ) as pool:
        origin = np.zeros(20)
        base = pool.submit(score, origin).result()
        best = [(0.0, origin, base)]
        for step in range(rounds):
            scale = 0.19 * 0.88**step
            center = best[0][1]
            if step % 2 == 0:
                axes = np.eye(20) * scale
                batch = center + np.vstack([axes, -axes])
            else:
                batch = np.array(
                    [
                        best[rng.integers(len(best))][1]
                        + rng.normal(size=20) * scale * 0.42
                        for _ in range(40)
                    ]
                )
            batch = np.clip(batch, -0.85, 0.85)
            scored = [
                (quality(row, base), c, row)
                for c, row in zip(batch, pool.map(score, batch), strict=True)
            ]
            if step % 2 == 0:
                direction = np.array(
                    [a[0] - b[0] for a, b in zip(scored[:20], scored[20:], strict=True)]
                )
                direction /= max(np.linalg.norm(direction), 1e-9)
                for size in (0.5, 1, 2):
                    c = np.clip(center + direction * scale * size, -0.85, 0.85)
                    row = pool.submit(score, c).result()
                    scored.append((quality(row, base), c, row))
            best = sorted(best + scored, key=lambda t: -t[0])[:8]
            print(step, best[0][2].mean(0), flush=True)
    return best


FIT = np.array(
    [
        0.03253584781116138,
        0.07203599120854223,
        0.08485971920906607,
        -0.06455887650562608,
        -0.12700593920087028,
        0.17047301263511605,
        0.07888129416904609,
        -0.03757377424544734,
        0.02104038177536464,
        0.055258914686195856,
        -0.1097246754878607,
        -0.03341151432016108,
        -0.006508735747632786,
        -0.10322318881910457,
        -0.02780981453611501,
        -0.011785443925855866,
        0.043829880940274554,
        -0.04279371719442879,
        0.0310200017494043,
        -0.07491977151474402,
    ]
)
DEFAULT_MM = float(np.max(np.abs(FIT)))


def build(data, amount_mm):
    if (
        sha256(data).hexdigest() != balance.SPACING_HASH
        or not 0.001 <= amount_mm <= 0.5
    ):
        raise ValueError("r27.256과 눈꺼풀 보정량을 확인하세요.")
    return balance.build(data, FIT * (amount_mm / DEFAULT_MM))


def compare_fit(data, blob, views, openings):
    """실제 GLB 전체의 가림 결과로 탐색 때의 사선 허용폭을 재확인한다."""

    def measures(source, eyes):
        rows, _ = liner.compare(source, views)
        return [
            [row["iou"], row["cornerIoU"], line["linerIoU"]]
            for row, line in zip(eyes, rows, strict=True)
        ]

    return review_changes(
        measures(blob, openings["after"]), measures(data, openings["before"])
    )


LASH_SOURCE = "81b0fb6803bb16cdabdf4f3118b631cfa26b9c5a87321cf5fedbd638cc61f2e6"
LASH_FIT = np.array(
    [
        0.0,
        -0.2979160736425642,
        -0.10870163463982614,
        -0.16365496356741716,
        -0.2889475761642599,
        -0.13589970394220396,
        0.0,
        -0.01735950594538256,
        0.09691872005320518,
        0.06821509235379203,
        -0.05976437964103616,
        -0.34477623597285806,
        0.0,
        0.26909541884405136,
        0.028428960213486135,
        0.08417256127139815,
        -0.3957045159961162,
        -0.47444634901212324,
    ]
)


def build_lashes(data, amount_mm):
    """양쪽 속눈썹 뿌리와 내안각을 고정하고 폐안 종점을 보존한다."""
    if sha256(data).hexdigest() != LASH_SOURCE or not 0.001 <= amount_mm <= 0.6:
        raise ValueError("r27.257 원본과 속눈썹 끝단 보정량을 확인하세요.")
    return liner._apply_strip(data, LASH_FIT * (amount_mm / np.max(np.abs(LASH_FIT))))


FRONT_LINER = np.array(
    [
        0.0,
        -0.29322854186320035,
        -0.03750495107211987,
        -0.3769412195136772,
        0.05819093246421843,
        -0.2326469538777743,
        0.0,
        -0.19377648176013637,
        -0.06794916485628608,
        -0.27588333727001596,
        0.10367066738726405,
        0.04678490942185272,
        0.0,
        0.06,
        0.08435687953907754,
        0.04759710005114708,
        -0.011687217003869613,
        0.17555970503592033,
        0.05587353233878774,
        0.03129945173976098,
        0.3424577900691439,
        -0.24796984301578387,
        -0.43603909308632366,
        -0.21632548831929851,
        0.15811948958411828,
        0.027646919324388404,
        -0.043292689259610856,
        -0.18195973196003887,
    ]
)


def build_front_liner(data, amount_mm):
    """정면 원화에서 맞춘 윗눈꺼풀의 회전과 속눈썹 끝단을 같은 비율로 적용한다."""
    if (
        sha256(data).hexdigest() != balance.LOWER_ARC_HASH
        or not 0.001 <= amount_mm <= 0.5
    ):
        raise ValueError("r27.260 원본과 윗눈꺼풀 계수를 확인하세요.")
    c = FRONT_LINER * (amount_mm / np.max(np.abs(FRONT_LINER)))
    upper = np.r_[c[18:23], np.zeros(5), c[23:], np.zeros(5)]
    return liner._apply_strip(balance.build(data, upper), c[:18])
