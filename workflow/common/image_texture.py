"""원본 픽셀의 가로·세로 이웃 밝기 차이로 미세 명암을 비교한다."""
from enum import Enum

import numpy as np
from PIL import Image

FULL_AREA = (0., 0., 1., 1.)
ACTION_AREA = (0.20, 0.61, 0.80, 0.84)
ZONE_COUNT = 3
PERCENTILE = 95
OPAQUE = 255


class Direction(str, Enum):
    BOTH = 'both'
    VERTICAL = 'vertical'
    HORIZONTAL = 'horizontal'


def sample_box(size: tuple[int, int], area: tuple[float, ...]) -> tuple[int, ...]:
    """좌상단 포함, 우하단 제외. 좌표를 내림해 기존 액션 카드 측정과 맞춘다."""
    left, top, right, bottom = area
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        raise ValueError(f'잘못된 측정 영역 {area}')
    return tuple(int(value * side) for value, side in zip(area, size * 2))


def measure_texture(image: Image.Image, area=FULL_AREA, direction=Direction.BOTH,
                    min_alpha: int = OPAQUE) -> dict:
    """두 픽셀 모두 불투명도 조건을 만족하는 쌍만 센다. 빈 구간은 0과 구분한다."""
    direction = Direction(direction)
    if not 1 <= min_alpha <= OPAQUE:
        raise ValueError('최소 알파는 1~255 사이여야 합니다.')
    box = sample_box(image.size, area)
    region = image.crop(box).convert('RGBA')
    if region.width < ZONE_COUNT or region.height < 2:
        raise ValueError(f'측정 영역 부족 {box} (최소 3×2)')
    values = np.asarray(region.convert('L'), dtype=np.int16)
    visible = np.asarray(region.getchannel('A')) >= min_alpha
    # 가로 경계를 걸치는 쌍은 왼쪽 픽셀의 구간에 한 번만 포함한다.
    edges = []
    if direction != Direction.HORIZONTAL:
        edges.append((np.abs(np.diff(values, axis=0)), visible[1:] & visible[:-1]))
    if direction != Direction.VERTICAL:
        edges.append((np.abs(np.diff(values, axis=1)), visible[:, 1:] & visible[:, :-1]))
    zones = []
    samples = []
    for columns in np.array_split(np.arange(region.width), ZONE_COUNT):
        span = slice(columns[0], columns[-1] + 1)
        group = np.concatenate([diff[:, span][mask[:, span]] for diff, mask in edges])
        samples.append(group)
        zones.append(round(float(group.mean()), 2) if group.size else None)
    pairs = np.concatenate(samples)
    if not pairs.size:
        raise ValueError('측정 영역에 알파 조건을 만족하는 이웃 픽셀 쌍이 없습니다.')
    return dict(box=box, pairs=int(pairs.size), mean=round(float(pairs.mean()), 2),
                p95=round(float(np.percentile(pairs, PERCENTILE)), 1), zones=zones)
