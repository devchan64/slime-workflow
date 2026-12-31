"""4×2 흰 배경 두상 시트를 독립 프로세스에서 깊이·마스크·등고선으로 변환한다."""

import argparse
import hashlib
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import binary_fill_holes

from . import depth_contours as contours
from . import reference_depth as estimator

SIZE = contours.FRAME_IMAGE_SHAPE[1]
ARCHIVE = "head-sheet.npz"
GUIDES = "guides.png"
COLUMNS = 4
ROWS = 2


def split_sheet(image):
    """홀수 해상도의 나머지 픽셀도 사용한다. 흰 배경과 따뜻한 피부색을 전제한다."""
    tiles = [
        cv2.resize(cell, (SIZE, SIZE), interpolation=cv2.INTER_AREA)
        for row in np.array_split(image, ROWS)
        for cell in np.array_split(row, COLUMNS, axis=1)
    ]
    masks = [
        binary_fill_holes(tile[:, :, 0].astype(float) - tile[:, :, 2] > 18)
        for tile in tiles
    ]
    if any(not mask.any() or mask.all() for mask in masks):
        raise ValueError("시트의 배경과 피부색 분리를 확인하세요.")
    return np.array(tiles), np.array(masks)


def guide_image(depth, mask):
    low, high = np.percentile(depth[mask], [2, 98])
    if high <= low:
        raise ValueError("깊이 범위가 부족합니다.")
    values = (depth - low) / (high - low)
    image = cv2.applyColorMap(np.uint8(255 * values.clip(0, 1)), cv2.COLORMAP_VIRIDIS)
    image[contours.contour_lines(values, mask, 0.025)] = [70, 65, 32]
    image[contours.contour_lines(values, mask, 0.1)] = [100, 220, 255]
    image[~mask] = 255
    return image


def prepare_sheet(source, output, device):
    """기존 결과를 덮어쓰지 않도록 새 출력 위치를 사용한다."""
    raw = source.read_bytes()
    rgb, masks = split_sheet(
        cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)[:, :, ::-1]
    )
    output.mkdir(parents=True, exist_ok=False)
    processor, model = estimator.prepare_mono_estimator(device=device)
    depths = np.stack(
        [
            estimator.infer_mono_depth(processor, model, tile, device=device)[0]
            for tile in rgb
        ]
    )
    guides = [guide_image(d, m) for d, m in zip(depths, masks)]
    if not cv2.imwrite(
        str(output / GUIDES),
        np.vstack([np.hstack(row) for row in np.split(np.array(guides), ROWS)]),
    ):
        raise OSError("등고선 저장 실패")
    np.savez_compressed(
        output / ARCHIVE,
        rgb=rgb,
        mask=masks,
        depth=depths,
        sha256=hashlib.sha256(raw).hexdigest(),
        revision=estimator.DA3_MODEL_REVISION,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--device",
        choices=(estimator.ROCM_DEVICE_NAME, estimator.CPU_DEVICE_NAME),
        default=estimator.ROCM_DEVICE_NAME,
    )
    args = parser.parse_args()
    prepare_sheet(args.source, args.output, args.device)
