"""정면 좌표에서 양쪽 귓바퀴를 각각 정합한다. 목과 얼굴 중앙은 변형하지 않는다."""
import cv2
import numpy as np

WHITE = 245
LIMIT_PX = 1
CONTROL_COUNT = 4
SIDES = ("화면 왼쪽", "화면 오른쪽")
NAMES = ("귀 상단 Y", "귓불 Y", "귀 바깥 X", "귓불 접합 X")
SUPPORT = (210, 237, 375, 415, 84, 120)


def landmarks(image):
    mask = image.min(axis=2) < WHITE
    if not mask.any() or mask.all():
        raise ValueError("두상 기준점을 식별할 수 없습니다.")
    values = []
    for half in (mask, mask[:, ::-1]):
        upper = np.where(half[195:310, 15:33])[0]
        lower = np.where(half[330:397, 52:71])[0]
        if not len(upper) or not len(lower):
            raise ValueError("귀 위끝 또는 귓불이 누락되었습니다.")
        outer = int(half[255:300].argmax(axis=1).min())
        # 귓불과 볼 사이 오목한 지점. 평탄 구간에서는 안쪽 끝을 쓴다.
        boundary = 399 - half[399:329:-1, 69:88].argmax(axis=0)
        root = int(87 - boundary[::-1].argmin())
        values.extend([195 + int(upper.min()), 330 + int(lower.max()), outer, root])
    widths = mask.shape[1] - 1 - mask.argmax(axis=1) - mask[:, ::-1].argmax(axis=1)
    values.extend([int(np.where(mask)[0].min()), int(widths[100:200].max()), int(widths[460:475].min())])
    return values


def smooth(value):
    t = np.clip(value, 0., 1.)
    return t * t * (3 - 2 * t)


def sampling_grid(shape, offsets):
    """보정 격자에서 기존 후면으로 가는 역매핑. 좌우 기준점은 정면에서 본 순서다."""
    y, x = np.indices(shape, dtype=np.float32)
    a, b, c, d, inner, end = SUPPORT
    extent = smooth((y-a)/(b-a)) * smooth((d-y)/(d-c))
    u, v = x.copy(), y.copy()
    for side, (top, bottom, outer, root) in enumerate(offsets):
        distance = x if side else shape[1] - 1 - x
        weight = extent * smooth((end-distance)/(end-inner))
        blend = smooth((y-275)/88)
        u += (1 if side else -1) * weight * smooth((y-232)/32) * (outer + (root-outer)*blend)
        v += weight * (top + (bottom-top)*smooth((y-246)/115))
    vy, vx = np.gradient(v)
    uy, ux = np.gradient(u)
    if np.min(ux*vy - uy*vx) <= 0:
        raise ValueError("귀 보정 격자가 뒤집혔습니다.")
    return u, v


def fit(front, rear):
    target = landmarks(front)
    before = landmarks(rear[:, ::-1])
    offsets = np.subtract(before[:8], target[:8]).reshape(2, CONTROL_COUNT)
    if np.max(abs(offsets)) > 12:
        raise ValueError("귀 기준점이 국소 보정 범위를 벗어났습니다.")
    u, v = sampling_grid(rear.shape[:2], offsets.tolist())
    result = cv2.remap(rear, u, v, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return result, offsets.tolist()


def compare(front, original, corrected):
    labels = [f"{side} {name}" for side in SIDES for name in NAMES]
    labels.extend(["정수리 Y", "두개골 최대 폭", "목 폭 460–474행"])
    rows = []
    for label, target, before, after in zip(labels, landmarks(front), landmarks(original[:, ::-1]),
                                             landmarks(corrected[:, ::-1]), strict=True):
        rows.append(dict(label=label, target=target, before=before, after=after,
                         errorPx=abs(after-target), control=len(rows) < 8))
    controls = rows[:8]
    return dict(rows=rows, limitPx=LIMIT_PX, passed=all(row["errorPx"] <= LIMIT_PX for row in controls),
                beforeMaePx=sum(abs(row["before"]-row["target"]) for row in controls)/len(controls),
                afterMaePx=sum(row["errorPx"] for row in controls)/len(controls))

# 귓불 아래에서 앞뒤 모두 볼 수 있는 양쪽 외곽만 맞춘다. 턱끝과 목 안쪽 선은 대상에서 제외한다.
JAW_ROWS = (380, 390, 400, 410, 420, 430, 438)
JAW_CHECK = tuple(row for row in range(380, 439) if row not in JAW_ROWS)
JAW_LIMIT = 2


def jaw_edges(image):
    mask = image.min(axis=2) < WHITE
    if not mask[380:439].any(axis=1).all():
        raise ValueError("턱 옆 외곽이 누락되었습니다.")
    return np.stack([mask.argmax(axis=1), mask[:, ::-1].argmax(axis=1)])


def jaw_grid(shape, offsets):
    y, x = np.indices(shape, dtype=np.float32)
    u = x.copy()
    for side, samples in enumerate(offsets):
        distance = x if side else shape[1] - 1 - x
        shift = np.interp(y[:, 0], (374, *JAW_ROWS, 447), (0, *samples, 0))
        weight = smooth((distance-50)/24) * smooth((166-distance)/38)
        u += (1 if side else -1) * weight * shift[:, None]
    if np.min(np.diff(u, axis=1)) <= 0:
        raise ValueError("턱 보정 격자가 뒤집혔습니다.")
    return u, y


# 정수리와 목의 중심 이동과 폭 차이를 별도로 보정한다. 표본 사이 행은 검증용으로 남긴다.
OUTLINE_ROWS = (10, 20, 40, 70, 100, 130, 160, 190, 210, 230, 440, 445, 450, 460,
                480, 500, 520, 540, 550, 560, 570, 580)


def outline_grid(shape, samples):
    y, x = np.indices(shape, dtype=np.float32)
    rows = y[:, 0]
    left, right = [np.interp(rows, OUTLINE_ROWS, values) for values in samples]
    # 정면에서 본 왼쪽은 후면의 오른쪽이다. 두 영역 사이에서 변위를 연속적으로 보간한다.
    weight = smooth((x-145)/150)
    active = 1 - smooth((y-230)/8) + smooth((y-438)/2)
    u = x + active * ((1-weight)*right[:, None] - weight*left[:, None])
    if np.min(np.diff(u, axis=1)) <= 0:
        raise ValueError("두상 외곽 보정 격자가 뒤집혔습니다.")
    return u.astype(np.float32), y


def register(front, rear):
    intermediate, ears = fit(front, rear)
    residual = jaw_edges(intermediate[:, ::-1]) - jaw_edges(front)
    jaw = residual[:, JAW_ROWS]
    if np.max(abs(jaw)) > 12:
        raise ValueError("턱 외곽이 국소 보정 범위를 벗어났습니다.")
    grid = jaw_grid(rear.shape[:2], jaw.tolist())
    corrected = cv2.remap(intermediate, *grid, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    outline = (jaw_edges(corrected[:, ::-1]) - jaw_edges(front))[:, OUTLINE_ROWS]
    if np.max(abs(outline)) > 16:
        raise ValueError("두상 외곽이 국소 보정 범위를 벗어났습니다.")
    grid = outline_grid(rear.shape[:2], outline.tolist())
    corrected = cv2.remap(corrected, *grid, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return corrected, dict(outlineRows=list(OUTLINE_ROWS), outline=outline.tolist(), ears=ears, support=list(SUPPORT), jawRows=list(JAW_ROWS), jaw=jaw.tolist())


def audit(front, original, corrected):
    report = compare(front, original, corrected)
    target = jaw_edges(front)
    before = abs(jaw_edges(original[:, ::-1]) - target)[:, JAW_CHECK]
    after = abs(jaw_edges(corrected[:, ::-1]) - target)[:, JAW_CHECK]
    report.update(jawBeforeMaePx=float(before.mean()), jawMaePx=float(after.mean()),
                  jawMaxPx=int(after.max()), jawLimitPx=JAW_LIMIT, jawSamples=after.size,
                  passed=report["passed"] and int(after.max()) <= JAW_LIMIT)
    return report
