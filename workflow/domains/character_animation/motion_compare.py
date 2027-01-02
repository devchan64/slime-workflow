"""등록 시트 두 셀의 전환을 페이지와 같은 렌더러로 읽기 전용 검증한다."""
import json
import subprocess
from pathlib import Path

from .sheet_commands import ASSETS_SOURCE, SHEET_IMAGE_COMMAND

WORKER = Path(__file__).with_name('motion_compare.mjs')
SIDES = ('previous', 'following')
REQUIRED = {'path', 'clipId', 'cell'}
OFFSET_RANGE = (-512, 512)
RANGES = dict(x=OFFSET_RANGE, y=OFFSET_RANGE, cellX=OFFSET_RANGE, cellY=OFFSET_RANGE, height=(1, 8192))
ALLOWED = REQUIRED | RANGES.keys() | {'metadataSha256', 'imageSha256'}
MAX_IMAGE_CHARS = 24 * 1024 * 1024


def validate_side(side):
    from workflow.domains.hermes_agent.sprite_observer import validate_hermes_sprite_path

    if not isinstance(side, dict) or not REQUIRED <= side.keys() <= ALLOWED:
        raise ValueError('각 전환에 path, clipId, cell이 필요합니다.')
    validate_hermes_sprite_path(side['path'])
    if not isinstance(side['clipId'], str) or not 1 <= len(side['clipId']) <= 200:
        raise ValueError('클립 ID 오류')
    if type(side['cell']) is not int or side['cell'] < 1:
        raise ValueError('셀 번호는 1부터 시작합니다.')
    for key, (low, high) in RANGES.items():
        value = side.get(key, low)
        if type(value) not in (int, float) or not low <= value <= high:
            raise ValueError('앵커 또는 신체 높이 범위 오류')


def compare_motion(payload):
    from .sprite_sheet_editor import execute_sprite_asset_command

    if not isinstance(payload, dict) or set(payload) != set(SIDES):
        raise ValueError('전환 전후 두 구간을 지정하세요.')
    sides = [payload[key] for key in SIDES]
    for side in sides:
        validate_side(side)
    sheets = {}
    for side in sides:
        path = side['path']
        if path not in sheets:
            sheets[path] = execute_sprite_asset_command(SHEET_IMAGE_COMMAND, dict(path=path, source=ASSETS_SOURCE))
        sheet = sheets[path]
        if len(sheet['image']) > MAX_IMAGE_CHARS or not sheet.get('animation'):
            raise ValueError('등록 애니메이션 또는 이미지 크기를 확인하세요.')
        for key in ('imageSha256', 'metadataSha256'):
            if key in side and side[key] != sheet.get(key):
                raise ValueError('시트가 변경됐습니다. 다시 조회하세요.')
    try:
        result = subprocess.run(['node', str(WORKER)], input=json.dumps(dict(sides=sides, sheets=sheets)),
                                capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired as error:
        raise ValueError('모션 비교 시간 초과') from error
    if result.returncode:
        raise ValueError('모션 비교 실행 실패')
    report = json.loads(result.stdout)
    if 'error' in report:
        raise ValueError(report['error'])
    return report
