"""r27.48 미간과 눈 앞머리를 대칭 조형하고 0.5mm 격자에서 연결한다."""

import hashlib
from functools import partial
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from . import replay_brow, replay_aperture as ap, replay_lashes as lash, work_review

SOURCE = "replay-brow-r27.48"
DIGEST = "1f0f8e7d64bac3206d760dbac39b6e8f9e582d8c253467a852f1265518bdd759"
STRENGTH_MM = 1.9


def shape(p, strength):
    x, y, z = p.T * 1000
    x = abs(x)
    smooth = ap.smooth
    # 안구와 눈꺼풀은 고정한다.
    mask = (
        smooth((y - 807) / 14)
        * smooth((865 - y) / 12)
        * smooth((z - 70) / 8)
        * smooth((37 - x) / 10)
        * (np.arange(len(p)) < lash.SOCKET_START)
    )
    arc = 12 + 8 * smooth((y - 826) / 25)
    falloff = (x / arc) ** 2 * np.exp(1 - (x / arc) ** 2)
    groove = falloff * np.exp(-(((y - 836) / 17) ** 2))
    inner = np.exp(-(((x - 21) / 7) ** 2) - ((y - 843) / 7) ** 2)
    a = p.copy()
    a[:, 2] -= strength * mask * (groove + 0.36 * inner) * 0.001
    # 좌우를 같은 격자에 투영해 빈 칸을 제외하고 평활화한다.
    if len(p) < lash.SOCKET_START:
        # 외피 전체가 없는 국소 표본에서는 주변 높이 보간을 생략한다.
        return a
    grid = np.stack([(y - 790) * 2, (p[:, 0] * 1000 + 50) * 2])
    use = (
        (abs(x) < 49)
        & (y > 791)
        & (y < 881)
        & (z > 55)
        & (np.arange(len(p)) < lash.SOCKET_START)
    )
    ij = tuple(np.rint(grid[:, use]).astype(int))
    hz = np.zeros((184, 201))
    np.maximum.at(hz, ij, a[use, 2] * 1000)
    h = gaussian_filter(hz, 6.2) / np.maximum(
        1e-9, gaussian_filter((hz > 0).astype(float), 6.2)
    )
    target = map_coordinates(h, grid, order=1)
    mix = (
        use
        * smooth((x - 6) / 9)
        * smooth((36 - x) / 10)
        * smooth((y - 810) / 13)
        * smooth((859 - y) / 10)
        * smooth((z - 69.8) / 5)
    )
    a[:, 2] += 0.80 * mix * (target * 0.001 - a[:, 2])
    return a


def build(blob, strength=STRENGTH_MM):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("r27.48 원본을 확인하세요.")
    return replay_brow.build(blob, partial(shape, strength=strength))


def from_reviews(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.48 검수본이 필요합니다.")
    blob = build(work_review.read_asset(root, item, work_review.MODEL))
    return blob, dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        blinkCheck=lash.verify_blink(blob),
    )
