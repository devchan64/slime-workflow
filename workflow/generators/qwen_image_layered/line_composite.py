"""불투명 채색 전경에 겹치는 독립 검은 선화만 보수적으로 결합한다."""
import numpy as np
from PIL import Image, ImageChops
from scipy import ndimage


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
            # 선화는 안티앨리어싱·래스터화 차이로 채색 경계에서 한 픽셀 벗어날 수 있다.
            near_base = ndimage.binary_dilation(base_mask, iterations=1)
            if np.count_nonzero(line_mask & near_base) / line_area < .95:
                continue
            if np.mean(np.max(base[:, :, :3][base_mask], axis=1) < 45) > .85:
                continue
            pairs.append((base_index, line_index))
    if len(pairs) != 1:
        return None
    base_index, line_index = pairs[0]
    return Image.alpha_composite(layers[base_index].convert('RGBA'), layers[line_index].convert('RGBA')), base_index, line_index


def restore_line_over_merged(merged, line):
    """원본 색 복원 후 선화를 다시 얹되 정리된 전경 알파는 바꾸지 않는다."""
    result = merged.convert('RGBA')
    original_alpha = result.getchannel('A')
    overlay = line.convert('RGBA').copy()
    overlay.putalpha(ImageChops.multiply(overlay.getchannel('A'), original_alpha))
    result = Image.alpha_composite(result, overlay)
    result.putalpha(original_alpha)
    return result


def restore_small_internal_holes(source, composite, metrics=None):
    """원본에 전경색이 있는 작은 밀폐 알파 구멍만 병합 전에 복원한다."""
    pixels=np.array(composite.convert('RGBA'))
    rgb=np.asarray(source.convert('RGB'))
    if pixels.shape[:2]!=rgb.shape[:2]: raise ValueError('원본과 전경 크기가 다릅니다.')
    core=pixels[:,:,3]>=128
    holes=ndimage.binary_fill_holes(core) & ~core
    labels,count=ndimage.label(holes,structure=np.ones((3,3)))
    restored=0
    for index,bounds in enumerate(ndimage.find_objects(labels),1):
        if bounds is None: continue
        region=labels[bounds]==index; area=int(region.sum())
        if not 1 <= area <= 128: continue
        # 밝은 눈의 흰자도 포함하도록 해당 구멍에 원본 전경색이 충분한지 확인한다.
        foreground=np.min(rgb[bounds][region],axis=1)<225
        if float(foreground.mean())<0.30: continue
        part=pixels[bounds]
        part[region,:3]=rgb[bounds][region]
        part[region,3]=255
        restored+=area
    if metrics is not None: metrics['internal_alpha_restored']=restored
    return Image.fromarray(pixels)


def merge_line_candidate(source, layers, metrics=None):
    """선화를 전경에 결합한 뒤 원본 경계 병합을 최종 색 처리로 적용한다."""
    from .edge_merge import merge_source_edges
    pair=combine_line_layer(layers)
    if pair is None:
        return None
    composite,base_index,line_index=pair
    composite=restore_small_internal_holes(source,composite,metrics)
    candidate=merge_source_edges(source,composite,metrics)
    return (candidate,base_index,line_index) if candidate is not None else None
