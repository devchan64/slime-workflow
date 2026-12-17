"""완료된 See-through PSD의 픽셀 레이어를 읽기 전용 PNG로 변환한다."""
import base64
from io import BytesIO
import json
from pathlib import Path
import sys


def extract(path):
    from psd_tools import PSDImage
    document = PSDImage.open(path)
    if document.size != (1024, 1024) or not 1 <= len(document) <= 64:
        raise ValueError('지원하지 않는 See-through PSD 크기 또는 레이어 수')
    layers = []
    for layer in document:
        if (layer.kind != 'pixel' or layer.left < 0 or layer.top < 0
                or layer.right > document.width or layer.bottom > document.height):
            raise ValueError('PSD 픽셀 레이어 범위 오류')
        image = layer.topil()
        if image is None:
            raise ValueError('PSD 픽셀 정보 누락')
        buffer = BytesIO()
        image.convert('RGBA').save(buffer, format='PNG')
        layers.append(dict(name=layer.name, x=layer.left, y=layer.top, width=layer.width,
                           height=layer.height, visible=layer.visible, opacity=layer.opacity/255,
                           png=base64.b64encode(buffer.getvalue()).decode('ascii')))
    return dict(width=document.width, height=document.height, layers=layers)


def read_preview(path):
    import subprocess
    from .assets import ROOT
    result = subprocess.run([str(ROOT/'.venv/bin/python'), '-I', __file__, str(path)],
                            capture_output=True, check=True, timeout=20)
    return json.loads(result.stdout)


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'.local/see-through-deps'))
    json.dump(extract(sys.argv[1]), sys.stdout)
