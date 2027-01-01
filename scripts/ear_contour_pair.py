"""고정 카메라의 귀 깊이 등고선과 화면 수평 단면을 같은 좌표로 비교한다."""

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_erosion
from scripts.review_ear_landmarks import CENTERS, CROP_HALF, CROP_TOP
from workflow.domains.modeling_studio import depth_contours as dc

COLORS = ((245, 190, 60), (80, 185, 255), (255, 105, 143))
LABELS = ("Reference (estimated)", "Before", "After")
HEIGHT = 136
ZOOM = 2
HEADER = 24
REFERENCE_ROW = 85
STEP_MM = 4


def compare(
    reference, mask, before, after, slot, *, row=REFERENCE_ROW, interval=STEP_MM
):
    """두 메시의 공통 고정 영역에서 한 번만 깊이를 보정한다. 가려진 위치는 오차 집계에서 제외한다."""
    if not 0 <= row < HEIGHT or not np.isfinite(interval) or interval <= 0:
        raise ValueError("단면 행과 등고선 간격을 확인하세요.")
    a, b = before[0], after[0]
    valid = binary_erosion(mask & before[1] & after[1], iterations=2)
    fixed = (
        binary_erosion(mask & before[1], iterations=2)
        & np.isfinite(reference)
        & np.isfinite(a)
    )
    if not fixed.any():
        raise ValueError("깊이를 정합할 고정 영역이 없습니다.")
    left = CENTERS[slot] - CROP_HALF
    crop = np.s_[CROP_TOP : CROP_TOP + HEIGHT, left : left + CROP_HALF * 2]
    fixed[crop] = False
    scale, offset = dc.fit_relative_depth(reference, a, fixed)
    values = np.stack([(reference * scale + offset)[crop], a[crop], b[crop]])
    common = valid[crop] & np.isfinite(values).all(axis=0)
    if not common[row].any():
        raise ValueError("선택한 단면에 공통 표본이 없습니다.")
    errors = np.abs(values[1:] - values[0])
    return draw(values, common, row, interval), dict(
        slot=slot,
        row=row,
        intervalMm=interval,
        pixels=int(common.sum()),
        rowPixels=int(common[row].sum()),
        cropMaeMm=errors[:, common].mean(axis=1).tolist(),
        rowMaeMm=errors[:, row, common[row]].mean(axis=1).tolist(),
    )


def draw(values, common, row, interval):
    """단면은 가시 표면의 카메라 깊이이며 가려진 뒤쪽 표면과 연결하지 않는다."""
    width = common.shape[1] * ZOOM
    top = HEADER + HEIGHT * ZOOM
    image = Image.new("RGB", (width * 3, top + 166), (15, 22, 32))
    pen = ImageDraw.Draw(image)
    samples = values[:, row, common[row]]
    low, high = samples.min(), samples.max()
    for i, (depth, color, label) in enumerate(zip(values, COLORS, LABELS)):
        x = width * i
        pen.text((x + 6, 4), label, fill=color)
        pixels = np.zeros((*common.shape, 3), np.uint8)
        pixels[common] = (26, 36, 48)
        pixels[dc.contour_lines(depth, common, interval)] = color
        image.paste(
            Image.fromarray(pixels).resize(
                (width, HEIGHT * ZOOM), Image.Resampling.NEAREST
            ),
            (x, HEADER),
        )
        pen.line(
            (x, HEADER + row * ZOOM, x + width - 1, HEADER + row * ZOOM),
            fill=(147, 147, 147),
        )
        previous = None
        for j, valid in enumerate(common[row]):
            if not valid:
                previous = None
                continue
            point = (
                j * ZOOM * 3,
                top + 154 - 120 * (depth[row, j] - low) / max(high - low, 1e-6),
            )
            if previous is not None:
                pen.line((previous, point), fill=color, width=2)
            previous = point
    pen.text(
        (5, top + 5),
        f"Row {row}   |   depth span {high - low:.1f} mm   |   contour step {interval:g} mm   |   nearer = higher",
    )
    return image
