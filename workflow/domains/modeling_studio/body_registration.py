"""정면 기준으로 반전 후면의 윤곽 거리를 맞춘다. 원화 색은 마지막에 한 번만 보간한다."""
import cv2
import numpy as np

PAD = 24
SCALES = (9, 5, 3, 2, 1.5)
ITERATIONS = 7
WHITE = 245
# 흰 배경과의 선형 보간으로 외곽이 번지는 양을 픽셀 단위로 보상한다.
EDGE_BIAS = .18


def distance(image):
    mask = (image.min(axis=2) < WHITE).astype(np.uint8)
    if not mask.any():
        raise ValueError("전신 외곽을 찾지 못했습니다.")
    inside = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
    outside = cv2.distanceTransform(1-mask, cv2.DIST_L2, 5)
    return inside - outside


def blur(field, sigma):
    return cv2.GaussianBlur(field, (0, 0), sigma)


def sample(field, u, v):
    return cv2.remap(field, u, v, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def registration_grid(front, mirrored):
    """정면 픽셀마다 후면에서 읽을 좌표를 구한다. 손가락 사이의 빈 영역도 거리장에 포함한다."""
    target, source = distance(front), distance(mirrored)
    y, x = np.indices(target.shape, dtype=np.float32)
    u, v = x.copy(), y.copy()
    for sigma in SCALES:
        for _ in range(ITERATIONS):
            warped = sample(source, u, v)
            gy, gx = np.gradient(warped)
            region = np.exp(-np.square(target/(sigma+1)) - np.square(warped/(sigma+2)))
            step = np.clip(target-warped-EDGE_BIAS, -3, 3) * region / (gx*gx + gy*gy + .5)
            sx = x + .75 * blur(step * gx, sigma)
            sy = y + .75 * blur(step * gy, sigma)
            u = x + blur(sample(u, sx, sy) - x, .75)
            v = y + blur(sample(v, sx, sy) - y, .75)
    uy, ux = np.gradient(u)
    vy, vx = np.gradient(v)
    minimum = float((ux*vy - uy*vx).min())
    movement = float(np.hypot(u-x, v-y).max())
    if not minimum > 0 or not movement < PAD:
        raise ValueError("전신 보정 격자의 뒤집힘 또는 이동 범위 초과")
    return u, v, dict(minJacobian=minimum, maxShiftPx=movement, scales=list(SCALES),
                      iterations=ITERATIONS, edgeBiasPx=EDGE_BIAS, padding=PAD)


def register(front, rear):
    padded = [cv2.copyMakeBorder(image, PAD, PAD, PAD, PAD, cv2.BORDER_CONSTANT,
                                value=(255, 255, 255)) for image in (front, rear[:, ::-1])]
    u, v, stats = registration_grid(*padded)
    corrected = sample(padded[1], u, v)[PAD:-PAD, PAD:-PAD]
    return corrected[:, ::-1], stats
