"""분리 레이어의 윤곽과 알파를 유지하고 내부에 입력 색을 복원한다."""
import numpy as np
from PIL import Image
from scipy import ndimage


INSET_PX = 2
BLEND_PX = 2


def merge_source_edges(source, layer):
    source_rgb = np.asarray(source.convert('RGB'), dtype=float)
    alpha = np.asarray(layer.getchannel('A'), dtype=float) / 255
    inside = alpha >= 0.5
    distance = ndimage.distance_transform_edt(inside) - ndimage.distance_transform_edt(~inside)
    # 기존 윤곽 일치 검사는 병합 대상 선별에만 사용한다.
    band = np.abs(distance) <= 3
    if not (band.any() and (distance < -5).any() and (distance > 3).any()):
        return None

    def nearest_color(region):
        indices = ndimage.distance_transform_edt(~region, return_distances=False, return_indices=True)
        return source_rgb[tuple(indices)]

    background = nearest_color(distance < -5)
    color_direction = background - nearest_color(distance > 3)
    projection = ((background - source_rgb) * color_direction).sum(axis=2)
    coverage = np.clip(projection / np.maximum(1, (color_direction ** 2).sum(axis=2)), 0, 1)
    sy, sx = np.gradient(ndimage.gaussian_filter(coverage, 0.65))
    ay, ax = np.gradient(ndimage.gaussian_filter(alpha, 0.65))
    strength = np.hypot(sy, sx)
    alignment = (sy * ay + sx * ax) / np.maximum(0.0001, strength * np.hypot(ay, ax))
    trace = band & (strength > 0.12) & (alignment > 0.55)
    if not trace.any():
        return None

    weight = np.clip((distance - INSET_PX) / BLEND_PX, 0, 1)[:, :, None]
    pixels = np.array(layer)
    rgb = pixels[:, :, :3]
    rgb[:] = np.rint(rgb + weight * (source_rgb - rgb))
    return Image.fromarray(pixels)
