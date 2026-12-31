"""저장된 검수본과 고정된 DA3 정합값으로 등고선 중첩을 재생성한다."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import binary_erosion

from . import depth_contours as contours
from . import head_sheet, mannequin_head, service, surface

OVERLAY = "overlay.png"
EAR_DETAIL = "ears.png"
EAR_LEFT = (24, 30, 85, 215, 24, 55, 194, 249)
INTERVALS = (2, 4)


def overlay(relative, actual, common, interval):
    """금색은 원화, 청록은 메시, 흰색은 픽셀 위치가 겹친 곳이다."""
    valid = binary_erosion(common, iterations=2)
    reference = contours.contour_lines(relative, valid, interval)
    model = contours.contour_lines(actual, valid, interval)
    image = np.zeros((*valid.shape, 3), dtype=np.uint8)
    image[common] = [49, 36, 26]
    image[reference] = [32, 189, 255]
    image[model] = [220, 220, 23]
    image[reference & model] = 255
    return image


def render_overlay(archive, model, review):
    """비교 중에는 카메라와 깊이 계수를 다시 정합하지 않는다."""
    with np.load(archive) as data:
        masks, depths = data["mask"], data["depth"]
    views = json.loads((review / mannequin_head.VIEW_FILE).read_text())
    calibration = json.loads((review / mannequin_head.CALIBRATION).read_text())
    vertices, faces = surface.read_part(
        service.parse_binary_model(model.read_bytes()), 0
    )[2:4]
    offset = (contours.FRAME_IMAGE_SHAPE[0] - head_sheet.SIZE) // 2
    crop = slice(offset, offset + head_sheet.SIZE)
    rows = []
    for i, view in enumerate(views):
        depth, mask, _, _ = contours.rasterize(vertices, faces, i, view)
        scale, bias = calibration[i]
        reference = depths[i] * scale + bias
        valid = mask[crop] & masks[i]
        rows.append(
            np.hstack(
                [overlay(reference, depth[crop], valid, step) for step in INTERVALS]
            )
        )
    if not cv2.imwrite(str(review / OVERLAY), np.vstack(rows)):
        raise OSError("등고선 중첩을 저장하지 못했습니다.")
    # 같은 행 범위에서 세 열을 함께 잘라 후보마다 귀 위치가 임의로 이동하지 않게 한다.
    comparison = cv2.imread(str(review / mannequin_head.COMPARISON))
    size = head_sheet.SIZE
    if comparison is None or comparison.shape[:2] != (8 * size, 3 * size):
        raise ValueError("8방향 원화·무채색·정점색 비교본을 확인하세요.")
    crops = []
    for i, left in enumerate(EAR_LEFT):
        tile = comparison[i * size + 143 : i * size + 291]
        crops.append(
            np.hstack(
                [
                    tile[:, start + left : start + left + 135]
                    for start in range(0, 3 * size, size)
                ]
            )
        )
    if not cv2.imwrite(str(review / EAR_DETAIL), np.vstack(crops)):
        raise OSError("귀 대조 이미지를 저장하지 못했습니다.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("review", type=Path)
    args = parser.parse_args()
    render_overlay(args.archive, args.model, args.review)
