"""분리 레이어의 윤곽을 유지하고 내부에 입력 색을 복원한다."""
import numpy as np
from PIL import Image
from scipy import ndimage


INSET_PX = 2
BLEND_PX = 2


def clean_sprite_alpha(layer, metrics=None):
    """최종 해상도에서 외부 배경만 감쇠하고 RGB와 내부의 반투명 표현을 유지한다."""
    pixels = np.array(layer)
    alpha = pixels[:, :, 3]
    labels, count = ndimage.label(alpha >= 128, structure=np.ones((3, 3)))
    if not count:
        return layer.copy()
    sizes = np.bincount(labels.ravel())
    # 떨어진 소품은 보존하고 주 윤곽에서 멀리 떨어진 작은 점만 제거한다.
    sizes[0] = 0
    core = sizes[labels] >= min(9, sizes.max())
    distance = ndimage.distance_transform_edt(~core)
    background = distance >= 8
    # 팔·몸 사이에 갇힌 저알파 배경도 처리하되 부츠 등의 내부 반투명 픽셀은 보존한다.
    enclosed = ndimage.binary_fill_holes(core) & ~core
    exterior = ~enclosed | (alpha <= 24)
    outside = background & exterior
    before = alpha[outside]
    fade = exterior & (distance > 2)
    alpha[fade] = np.rint(alpha[fade] * np.clip((8 - distance[fade]) / 6, 0, 1))
    alpha[fade & (alpha == 1)] = 0
    if metrics is not None:
        holes = background & enclosed & (alpha < 128)
        metrics.update(removed=int(np.count_nonzero(before)) - int(np.count_nonzero(alpha[outside])),
                       remaining=int(np.count_nonzero(alpha[outside])),
                       max_alpha=int(alpha[outside].max(initial=0)),
                       interior_candidates=int(holes.sum()))
    return Image.fromarray(pixels)


def merge_source_edges(source, layer, metrics=None):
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
    return clean_sprite_alpha(Image.fromarray(pixels), metrics)
