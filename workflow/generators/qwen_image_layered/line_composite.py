"""불투명 채색 전경에 겹치는 독립 검은 선화만 보수적으로 결합한다."""
import numpy as np
from PIL import Image


def combine_line_layer(layers):
    """유일한 (채색, 선화) 쌍만 반환한다. 모호한 경우 원본을 보존한다."""
    arrays = [np.asarray(image.convert('RGBA')) for image in layers]
    if not arrays or any(a.shape != arrays[0].shape for a in arrays):
        return None
    total = arrays[0].shape[0] * arrays[0].shape[1]
    masks = [a[:, :, 3] >= 128 for a in arrays]
    pairs = []
    for line_index, (line, line_mask) in enumerate(zip(arrays, masks)):
        line_area = int(line_mask.sum())
        if not total * .002 <= line_area <= total * .15:
            continue
        if np.mean(np.max(line[:, :, :3][line_mask], axis=1) < 45) < .95:
            continue
        for base_index, (base, base_mask) in enumerate(zip(arrays, masks)):
            if base_index == line_index:
                continue
            base_area = int(base_mask.sum())
            if not total * .02 <= base_area <= total * .75 or not .02 <= line_area / max(base_area, 1) <= .35:
                continue
            if np.count_nonzero(line_mask & base_mask) / line_area < .90:
                continue
            if np.mean(np.max(base[:, :, :3][base_mask], axis=1) < 45) > .85:
                continue
            pairs.append((base_index, line_index))
    if len(pairs) != 1:
        return None
    base_index, line_index = pairs[0]
    return Image.alpha_composite(layers[base_index].convert('RGBA'), layers[line_index].convert('RGBA')), base_index, line_index
