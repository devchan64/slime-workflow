"""전투 액션 배경의 발밑 질감 비교표를 생성한다. 원본과 검수 상태는 읽기 전용이다."""
import argparse
import hashlib
import io
import json
import logging
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from PIL import Image

from gui.ui_assets import read_review_shared_styles
from workflow.common.image_texture import ACTION_AREA, Direction, measure_texture

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT.parent / 'slime-assets'
BATTLE = Path('assets/backgrounds/battle')
CATALOG = Path('ledger/catalog/backgrounds.yaml')
MAP_NAMES = Path('assets/maps/map_names')
BASELINE = ROOT / 'baseline/field'
DEFAULT_REFERENCES = ('moonstone-flat', 'rope-bank')
MAP_ALIASES = {'forest-clearing': 'grove'}
OUTPUT = ROOT.parent / '.qa/action-texture'
TEMPLATE = ROOT / 'gui/ui/asset_review/action-texture.html'
REPORT = 'index.html'
MANIFEST = 'texture.json'
LOG = 'audit.log'
PNG = '.png'
FIELD_SUFFIX = '-v1.png'
MAIN_SUFFIX = '-main.png'
ACTION_SUFFIX = '-battleaction-main.png'
README = 'README.md'
MAP_ID = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
STYLE_SLOT = '<!-- shared-styles -->'
DATA_SLOT = '<!-- measurements -->'


def measure(image: Image.Image) -> dict:
    """기존 검수표의 발밑 영역과 세로 방향을 유지한다."""
    return measure_texture(image, ACTION_AREA, Direction.VERTICAL)


def snapshot(path: Path, name: str, out: Path, expected: str, size: tuple | None = None) -> dict:
    """검사한 바이트를 그대로 보관해 이후 원본 교체로 과거 비교표가 변하지 않게 한다."""
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != expected:
        raise ValueError(f'SHA-256 불일치 {path}')
    with Image.open(io.BytesIO(data)) as image:
        if size is not None and image.size != size:
            raise ValueError(f'등록 크기 불일치 {path} {image.size} != {size}')
        metrics = measure(image)
        width, height = image.size
    filename = digest + PNG
    (out / filename).write_bytes(data)
    return dict(name=name, file=path.name, src=filename, sha256=digest,
                width=width, height=height, **metrics)


def reference(key: str, out: Path) -> dict:
    if not MAP_ID.fullmatch(key):
        raise ValueError(f'기준 필드 ID 오류 {key}')
    path = BASELINE / key / (key + ACTION_SUFFIX)
    lines = (path.parent / README).read_text().splitlines()
    hashes = [h for line in lines if f'({path.name})' in line
              for h in re.findall(r'\b[0-9a-f]{64}\b', line)]
    if len(hashes) != 1:
        raise ValueError(f'채택 원화 해시를 특정할 수 없음 {path}')
    return snapshot(path, map_name(key), out, hashes[0])


def map_name(key: str) -> str:
    path = ASSETS / MAP_NAMES / f'{key}.yaml'
    return yaml.safe_load(path.read_text())['data']['ko']


def registered_images(assets: Path) -> dict:
    rows = yaml.safe_load((assets / CATALOG).read_text())['registrations']
    images = {}
    for row in rows:
        path = Path(row['path'])
        if path.parent != BATTLE or path.suffix != PNG:
            continue
        if path in images:
            raise ValueError(f'중복 등록 {path}')
        images[path] = row
    disk = {path.relative_to(assets) for path in (assets / BATTLE).glob('*' + PNG)}
    if not images or disk != images.keys():
        raise ValueError(f'액션 배경 목록 확인 필요 · 파일 누락 {sorted(images.keys()-disk)} · 미등록 {sorted(disk-images.keys())}')
    return images


def current_images(images: dict):
    """기존 야외 배경과 같은 이름의 채택본을 우선하고 장면 전용 배경은 따로 둔다."""
    fields = {path.name.removesuffix(FIELD_SUFFIX) for path in images if path.name.endswith(FIELD_SUFFIX)}
    for path, row in sorted(images.items()):
        key = path.name.removesuffix(FIELD_SUFFIX).removesuffix(MAIN_SUFFIX)
        if path.name.endswith(FIELD_SUFFIX) and path.with_name(key + MAIN_SUFFIX) in images:
            continue
        yield path, row, key if key in fields else None


def collect(out: Path, keys: list[str]) -> dict:
    refs = [reference(key, out) for key in keys]
    fields, scenes = [], []
    for path, row, key in current_images(registered_images(ASSETS)):
        logging.info('측정 %s', path.name)
        field = key is not None
        name = map_name(MAP_ALIASES.get(key, key)) if field else row['name']
        target = fields if field else scenes
        target.append(snapshot(ASSETS / path, name, out, row['sha256'], (row['width'], row['height'])))
    fields.sort(key=lambda item: -item['mean'])
    return dict(area=ACTION_AREA, references=refs, fields=fields, scenes=scenes)


def render(report: dict) -> str:
    payload = json.dumps(report, ensure_ascii=False).replace('<', r'\u003c')
    return TEMPLATE.read_text().replace(STYLE_SLOT, read_review_shared_styles()).replace(DATA_SLOT, payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', action='append', help='채택한 필드 ID, 반복 지정 가능')
    parser.add_argument('--out', type=Path, help='새 결과 디렉터리')
    args = parser.parse_args()
    out = args.out or OUTPUT / datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y-%m-%d_%H-%M-%S')
    out.mkdir(parents=True, exist_ok=False)
    logging.basicConfig(format='%(asctime)s/action-texture/%(message)s', level=logging.INFO,
                        handlers=[logging.StreamHandler(), logging.FileHandler(out / LOG)])
    try:
        logging.info('시작 %s', out)
        report = collect(out, args.reference or DEFAULT_REFERENCES)
        (out / MANIFEST).write_text(json.dumps(report, ensure_ascii=False, indent=2))
        (out / REPORT).write_text(render(report))
        logging.info('완료 %s', out / REPORT)
    except Exception:
        logging.exception('실패 · 새 출력 경로에서 다시 실행하세요')
        raise


if __name__ == '__main__':
    main()
