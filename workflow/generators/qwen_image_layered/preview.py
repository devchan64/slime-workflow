"""완료 시도의 전경 레이어로 이력 카드용 PNG를 구성한다."""
import io
import json

from PIL import Image


def history_preview(directory):
    reference = directory.parents[1] / 'reference-1.png'
    if reference.is_file():
        from .quality import layer_quality
        index = layer_quality(directory)['index']
        path = reference if index is None else directory / f'output-{index:03d}.png'
        with Image.open(path, formats=['PNG']) as image:
            return thumbnail_png(image)
    metadata = directory / 'result.json'
    if metadata.is_symlink():
        raise ValueError('잘못된 결과 기록')
    record = json.loads(metadata.read_bytes())
    count = record['layers']
    if record['attempt'] != directory.name or type(count) is not int or not 1 <= count <= 16:
        raise ValueError('레이어 기록 오류')
    merged = record.get('merged_indices', [])
    if not isinstance(merged, list) or any(type(i) is not int or not 0 <= i < count for i in merged):
        raise ValueError('병합 레이어 기록 오류')
    for index in reversed(range(count)):
        original = directory / f'output-{index:03d}.png'
        if original.is_symlink() or not original.is_file():
            raise ValueError('원본 레이어 경로 오류')
        candidates = [original]
        if index in merged:
            candidates.insert(0, directory / f'output-{count + index:03d}.png')
        for path in candidates:
            if path.is_symlink():
                raise ValueError('잘못된 레이어 경로')
            if not path.is_file():
                continue
            with Image.open(path, formats=['PNG']) as layer:
                if layer.mode != 'RGBA':
                    raise ValueError('RGBA 레이어 필요')
                if layer.getchannel('A').getextrema()[1] > 0:
                    return thumbnail_png(layer)
    raise ValueError('표시할 레이어가 없습니다.')


def thumbnail_png(image):
    image.thumbnail((192, 192), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format='PNG')
    return buffer.getvalue()
