"""완료 시도의 원본 레이어로 이력 카드용 PNG를 구성한다."""
import io
import json

from PIL import Image


def history_preview(directory):
    metadata = directory / 'result.json'
    if metadata.is_symlink():
        raise ValueError('잘못된 결과 기록')
    record = json.loads(metadata.read_bytes())
    count = record['layers']
    if record['attempt'] != directory.name or type(count) is not int or not 1 <= count <= 16:
        raise ValueError('레이어 기록 오류')
    composite = None
    for index in range(count):
        path = directory / f'output-{index:03d}.png'
        if path.is_symlink():
            raise ValueError('잘못된 레이어 경로')
        with Image.open(path, formats=['PNG']) as layer:
            if layer.mode != 'RGBA':
                raise ValueError('RGBA 레이어 필요')
            if composite is None:
                composite = layer.copy()
            elif layer.size == composite.size:
                composite.alpha_composite(layer)
            else:
                raise ValueError('레이어 크기 불일치')
    composite.thumbnail((192, 192), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    composite.save(buffer, format='PNG')
    return buffer.getvalue()
