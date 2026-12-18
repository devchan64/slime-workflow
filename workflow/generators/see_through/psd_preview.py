"""완료된 See-through PSD의 픽셀 레이어를 읽기 전용 PNG로 변환한다."""
import base64
from io import BytesIO
import json
from pathlib import Path
import sys


def extract(path, *, raw=False):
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
        rgba = image.convert('RGBA')
        if raw:
            content = rgba.tobytes()
        else:
            buffer = BytesIO()
            rgba.save(buffer, format='PNG')
            content = buffer.getvalue()
        layers.append(dict(name=layer.name, x=layer.left, y=layer.top, width=layer.width,
                           height=layer.height, visible=layer.visible, opacity=layer.opacity/255,
                           png=base64.b64encode(content).decode('ascii')))
    return dict(width=document.width, height=document.height, layers=layers)


def read_preview(path):
    import subprocess
    from .assets import ROOT
    result = subprocess.run([str(ROOT/'.venv/bin/python'), '-I', __file__, str(path)],
                            capture_output=True, check=True, timeout=20)
    return json.loads(result.stdout)


def aligned_input(job):
    from PIL import Image
    from workflow.domains.image.three_reference_generation import verify_reference_snapshots
    request = job/'request.json'
    if request.is_symlink() or job.resolve() != job:
        raise ValueError('입력 경로 오류')
    record = json.loads(request.read_bytes())
    if record['references'] != ['reference-1.png']:
        raise ValueError('입력 파일 오류')
    verify_reference_snapshots(job, record)
    with Image.open(job/'reference-1.png') as image:
        side = max(image.size)
        square = Image.new('RGBA', (side, side))
        square.paste(image.convert('RGBA'), ((side-image.width)//2, (side-image.height)//2))
        return square.resize((1024, 1024), Image.Resampling.BILINEAR if side <= 1024 else Image.Resampling.BOX).tobytes()


def compose(folder, edit=None):
    import subprocess
    from PIL import Image
    from workflow.generators.see_through.layer_order import order_record
    color = extract(folder/'reference-1.psd', raw=True)
    depth = extract(folder/'reference-1_depth.psd', raw=True)
    payload = dict(color=color, depth=depth)
    if edit is not None:
        payload['visible'] = edit['visible']
        stack = edit['stack']
    else:
        stack = order_record(folder, len(color['layers']))
    if stack is not None:
        payload['stack'] = stack
        if stack.get('restores'):
            payload['source'] = base64.b64encode(aligned_input(folder.parents[1])).decode('ascii')
    pixels = subprocess.run(['node', str(Path(__file__).with_name('compose.mjs'))],
                            input=json.dumps(payload).encode(), capture_output=True,
                            check=True, timeout=30).stdout
    image = Image.frombytes('RGBA', (color['width'], color['height']), pixels)
    if not image.getchannel('A').getbbox():
        raise ValueError('빈 PSD 합성 결과')
    buffer = BytesIO()
    image.save(buffer, format='PNG')
    return buffer.getvalue(), len(color['layers'])


def _render_frame(folder):
    """저장본을 우선 사용하고 구버전 출력도 원본 PSD에서 복원한다."""
    import subprocess
    from .assets import ROOT
    from .layer_order import read_merge
    merge = read_merge(folder)
    if merge:
        return base64.b64decode(merge['png'], validate=True)
    sources = [folder/'reference-1.psd', folder/'reference-1_depth.psd',
               Path(__file__), Path(__file__).with_name('compose.mjs'), ROOT/'gui/seeThroughMerge.mjs']
    order = folder/'layer-order.json'
    use_cache = not order.exists() and not order.is_symlink()
    if any(path.is_symlink() or not path.is_file() for path in sources):
        raise ValueError('PSD 합성 원본 경로 오류')
    cache = folder/'preview-composite.png'
    if cache.is_symlink():
        raise ValueError('미리보기 경로 오류')
    if use_cache and cache.exists() and cache.stat().st_mtime_ns >= max(path.stat().st_mtime_ns for path in sources):
        return cache.read_bytes()
    data = subprocess.run([str(ROOT/'.venv/bin/python'), '-I', __file__, str(folder), '--compose'],
                          capture_output=True, check=True, timeout=60).stdout
    if use_cache:
        _replace_bytes(cache, data)
    return data


def _replace_bytes(path, data):
    from uuid import uuid4
    temporary = path.with_name(f'.{path.name}.{uuid4().hex}.tmp')
    try:
        temporary.write_bytes(data)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def frame_png(folder, *, edit=None, count=None, payload=None, before_edit=None):
    """같은 시도의 저장·제거·조회가 서로의 출력 파일을 덮지 않게 직렬화한다."""
    import os
    import fcntl
    from .layer_order import save_merge, order_record
    output = folder/'output-000.png'
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        if output.is_symlink():
            raise ValueError('출력 경로 오류')
        if edit is not None:
            if before_edit is not None:
                before_edit()
            name, apply = {'merge': ('layer-merge.json', save_merge),
                           'order': ('layer-order.json', order_record)}[edit]
            record = folder/name
            if record.is_symlink():
                raise ValueError('편집 기록 경로 오류')
            previous = record.read_bytes() if record.exists() else None
            apply(folder, count, payload)
        try:
            data = _render_frame(folder)
            if not output.exists() or output.read_bytes() != data:
                _replace_bytes(output, data)
            return data
        except Exception:
            if edit is not None:
                if previous is None:
                    record.unlink(missing_ok=True)
                else:
                    _replace_bytes(record, previous)
            raise
    finally:
        os.close(fd)


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[3]
    sys.path[:0] = [str(root), str(root/'.local/see-through-deps')]
    if sys.argv[2:] == ['--edit-preview']:
        sys.stdout.buffer.write(compose(Path(sys.argv[1]), json.load(sys.stdin))[0])
    elif sys.argv[2:] == ['--compose']:
        sys.stdout.buffer.write(compose(Path(sys.argv[1]))[0])
    else:
        json.dump(extract(sys.argv[1]), sys.stdout)
