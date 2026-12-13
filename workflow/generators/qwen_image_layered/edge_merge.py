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


def clean_merged_edges(merged_layer_image):
    """최종 출력 픽셀 기준으로 실루엣 바깥 잔상과 밝은 경계색을 보정한다."""
    merged_pixel_values = np.array(merged_layer_image)
    layer_alpha_values = merged_pixel_values[:, :, 3]
    silhouette_pixel_mask = layer_alpha_values >= 128
    if not silhouette_pixel_mask.any() or silhouette_pixel_mask.all():
        return merged_layer_image

    exterior_pixel_distance = ndimage.distance_transform_edt(~silhouette_pixel_mask)
    faint_background_mask = (exterior_pixel_distance > 8) & (layer_alpha_values > 0) & (layer_alpha_values <= 8)
    layer_alpha_values[faint_background_mask] = 0

    interior_pixel_depth = ndimage.distance_transform_edt(silhouette_pixel_mask)
    reliable_color_mask = (interior_pixel_depth >= 3) & (layer_alpha_values >= 240)
    if not reliable_color_mask.any():
        return Image.fromarray(merged_pixel_values)

    nearest_color_distance, nearest_color_indices = ndimage.distance_transform_edt(
        ~reliable_color_mask, return_indices=True
    )
    source_color_values = merged_pixel_values[:, :, :3].astype(float)
    interior_color_values = ndimage.median_filter(source_color_values, size=(3, 3, 1))[tuple(nearest_color_indices)]
    edge_color_difference = source_color_values - interior_color_values
    edge_brightness_difference = edge_color_difference @ np.array([0.2126, 0.7152, 0.0722])
    # 밝기 차이와 세 채널의 차이를 함께 사용해 경계 전체가 어두워지는 것을 줄인다.
    edge_blend_weight = (
        np.clip((edge_brightness_difference - 10) / 28, 0, 1)
        * np.clip((3 - interior_pixel_depth) / 2, 0, 1)
        * (nearest_color_distance <= 8)
        * (layer_alpha_values > 0)
        * np.clip((edge_color_difference.min(axis=2) + 5) / 18, 0, 1)
    )
    merged_pixel_values[:, :, :3] = np.rint(source_color_values - edge_blend_weight[:, :, None] * edge_color_difference)
    return Image.fromarray(merged_pixel_values)
