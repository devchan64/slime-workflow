"""입력 색과 분리 알파를 결합하고 두 윤곽이 일치하는 좁은 경계만 보정한다."""
import numpy as np
from PIL import Image
from scipy import ndimage


def merge_source_edges(source, layer):
    source_rgb = np.asarray(source.convert('RGB'), dtype=float)
    alpha = np.asarray(layer.getchannel('A'), dtype=float) / 255
    inside = alpha >= 0.5
    distance = ndimage.distance_transform_edt(inside) - ndimage.distance_transform_edt(~inside)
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

    weight = np.exp(-ndimage.distance_transform_edt(~trace) ** 2 / 2) * band
    weight[weight < 0.1] = 0
    merged_alpha = alpha + weight * (coverage - alpha)
    coverage = coverage[:, :, None]
    foreground = np.clip((source_rgb - (1 - coverage) * background) / np.maximum(0.08, coverage), 0, 255)
    merged_rgb = source_rgb + (foreground - source_rgb) * weight[:, :, None]
    return Image.fromarray(np.dstack((merged_rgb, merged_alpha * 255)).round().astype('uint8'))
