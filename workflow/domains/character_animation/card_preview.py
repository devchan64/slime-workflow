"""검색에서 검증한 시트의 카드 미리보기. 원장과 분리된 재생성 가능 캐시."""
import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from threading import Lock
from uuid import uuid4

from PIL import Image

CACHE = Path(__file__).resolve().parents[3] / '.tmp/sprite-card-v1'
_worker = ThreadPoolExecutor(max_workers=1)
_locks = [Lock() for _ in range(16)]


def _write(path, data):
    temp = path.with_suffix('.' + uuid4().hex)
    try:
        temp.write_bytes(data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def describe(root, path, digest, animation, *, warm=False):
    try:
        image = (root / path).resolve()
        if not image.is_relative_to(root.resolve()):
            return None
        animation = animation or {}
        frames = [f for f in animation.get('frames', []) if f.get('texture', image.name) == image.name]
        by_id = {f.get('frameId'): f for f in frames}
        delay = 1000 / (animation.get('fps') or 6)
        sequence = [(f, delay) for f in frames]
        for clip in animation.get('clips', []):
            steps = [s if isinstance(s, dict) else {'frameId': s} for s in clip.get('frames', [])]
            if steps and all(s['frameId'] in by_id for s in steps):
                sequence = [(by_id[s['frameId']], s.get('durationMs', delay)) for s in steps]
                break
        data = json.dumps([str(root.resolve()), path, digest, sequence[:128]], sort_keys=True).encode()
        key = sha256(data).hexdigest()
        CACHE.mkdir(parents=True, exist_ok=True)
        spec = CACHE / (key + '.json')
        if not spec.exists():
            _write(spec, data)
        if warm:
            _worker.submit(_warm, key)
        return key
    except Exception:
        logging.exception('카드 미리보기 준비 실패 %s', path)
        return None


def _warm(key):
    try:
        read(key)
    except Exception:
        logging.exception('카드 미리보기 사전 생성 실패 %s', key)


def read(key):
    if not re.fullmatch('[0-9a-f]{64}', key):
        raise ValueError('잘못된 카드 식별자')
    target = CACHE / (key + '.img')
    with _locks[int(key[0], 16)]:
        if target.exists():
            return target.read_bytes()
        data = target.with_suffix('.json').read_bytes()
        if sha256(data).hexdigest() != key:
            raise ValueError('카드 정보 불일치')
        root, path, digest, steps = json.loads(data)
        source = (Path(root) / path).resolve()
        if not source.is_relative_to(root) or source.stat().st_size > 64_000_000:
            raise ValueError('카드 원본 오류')
        raw = source.read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise ValueError('시트가 변경되었습니다. 다시 검색하세요.')
        with Image.open(BytesIO(raw)) as sheet:
            if sheet.width * sheet.height > 50_331_648:
                raise ValueError('시트 픽셀 한도 초과')
            output = BytesIO()
            try:
                _animate(sheet, steps, output)
            except (KeyError, TypeError, ValueError, OverflowError):
                output = BytesIO()
                sheet.thumbnail((160, 160))
                sheet.save(output, 'PNG')
            result = output.getvalue()
        _write(target, result)
        return result


def _animate(sheet, steps, output):
    cells = []
    area = 0
    for frame, duration in steps:
        r = frame['rect']
        x, y, w, h = (r[k] for k in ('x', 'y', 'width', 'height'))
        area += w * h
        if not (0 <= x < x+w <= sheet.width and 0 <= y < y+h <= sheet.height and area <= 64_000_000):
            raise ValueError()
        anchor = frame.get('anchor') or {'x': w/2, 'y': h}
        cells.append(((x,y,x+w,y+h), anchor['x'], anchor['y'], duration))
    left = max(a for _,a,_,_ in cells)
    top = max(b for _,_,b,_ in cells)
    width = left + max(r-x-a for (x,y,r,d),a,b,_ in cells)
    height = top + max(d-y-b for (x,y,r,d),a,b,_ in cells)
    scale = min(1, 112/max(width, height))
    images, delays = [], []
    elapsed = 0
    for box, a, b, duration in cells:
        tile = sheet.crop(box).convert('RGBA')
        tile = tile.resize(tuple(max(1, round(n*scale)) for n in tile.size), Image.Resampling.LANCZOS)
        canvas = Image.new('RGBA', (max(1,round(width*scale)), max(1,round(height*scale))))
        canvas.paste(tile, (round((left-a)*scale), round((top-b)*scale)))
        palette = canvas.convert('RGB').quantize(255, method=Image.Quantize.FASTOCTREE)
        palette.paste(255, mask=canvas.getchannel('A').point(lambda v: 255 if v < 128 else 0))
        images.append(palette)
        elapsed += duration
        delays.append(max(20, min(60000, round(elapsed/10)*10-sum(delays))))
    images[0].save(output, 'GIF', save_all=True, append_images=images[1:], duration=delays,
                   loop=0, disposal=2, transparency=255, optimize=False)
