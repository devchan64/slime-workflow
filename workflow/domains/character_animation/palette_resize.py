"""편집기와 동일한 축소 코드를 사용해 축소 전 시트에서 새 결과를 생성한다."""
import base64
import hashlib
from io import BytesIO
import json
from pathlib import Path
import subprocess
import re
from threading import BoundedSemaphore

from PIL import Image

from .palette_commands import PALETTE_FRINGE, PALETTE_LOAD_COMMAND, PALETTE_RESULT_IMAGE
from .palette_history import decode_palette_image, execute_palette_command, save_palette_record

PALETTE_WORKER_PATH = Path(__file__).with_name('palette_worker.mjs')
PALETTE_WORKER_SLOT = BoundedSemaphore(1)


def run_palette_worker(before_image_bytes, sheet_output_settings):
    with Image.open(BytesIO(before_image_bytes)) as source_image_file:
        source_width_pixels, source_height_pixels = source_image_file.size
        original_pixel_bytes = source_image_file.convert('RGBA').tobytes()
    worker_input_header = json.dumps(dict(width=source_width_pixels, height=source_height_pixels,
                                          settings=sheet_output_settings)).encode() + b'\n'
    try:
        worker_process_result = subprocess.run(
            ['node', str(PALETTE_WORKER_PATH)], input=worker_input_header + original_pixel_bytes,
            capture_output=True, timeout=60, cwd=PALETTE_WORKER_PATH.parent)
    except subprocess.TimeoutExpired as timeout_error_value:
        raise ValueError('시트 축소 시간 초과') from timeout_error_value
    if worker_process_result.returncode:
        raise ValueError('시트 축소 실패: ' + worker_process_result.stderr.decode(errors='replace')[:300])
    output_palette_header, _, output_pixel_bytes = worker_process_result.stdout.partition(b'\n')
    sheet_output_settings.update(json.loads(output_palette_header))
    output_image_size = (sheet_output_settings['width'] * sheet_output_settings['columns'],
                         sheet_output_settings['height'] * sheet_output_settings['rows'])
    output_image_buffer = BytesIO()
    Image.frombytes('RGBA', output_image_size, output_pixel_bytes).save(output_image_buffer, 'PNG')
    return output_image_buffer.getvalue()


def resize_palette_history(command_payload_value):
    input_from_history = 'id' in command_payload_value
    allowed_input_fields = {'id'} if input_from_history else {'png', 'name', 'columns', 'rows', 'sourcePalette'}
    if PALETTE_FRINGE not in command_payload_value and set(command_payload_value) - allowed_input_fields - {'width', 'height', 'optimize', 'cleanup', 'dryRun', 'margin'}:
        raise ValueError('이력 ID와 새 PNG 입력을 섞을 수 없습니다. 요청 항목을 확인하세요.')
    if not PALETTE_WORKER_SLOT.acquire(blocking=False):
        raise ValueError('다른 시트를 축소 중입니다. 완료 후 다시 시도하세요.')
    try:
        if PALETTE_FRINGE in command_payload_value:
            return clean_history_fringe(command_payload_value)
        return process_palette_resize(command_payload_value, input_from_history)
    finally:
        PALETTE_WORKER_SLOT.release()


def process_palette_resize(payload, input_from_history):
    if input_from_history:
        previous_record_id = payload['id']
        previous_image_record = execute_palette_command('palette-load', {'id': previous_record_id, 'image': 'before'})
        previous_sheet_settings = previous_image_record['record']['settings']
        settings = {key: previous_sheet_settings[key] for key in ('name', 'columns', 'rows', 'sourcePalette', 'processing')}
        settings['processing'] = dict(settings['processing'], parentId=previous_record_id)
        before = previous_image_record['png']
    else:
        before = payload.get('png')
        settings = dict(name=payload.get('name', 'sprite.png'), columns=payload.get('columns', 1),
                        rows=payload.get('rows', 1), processing={'input': 'transparent'})
        if 'sourcePalette' in payload:
            palette_color_values = payload['sourcePalette']
            if not isinstance(palette_color_values, list) or not 1 <= len(palette_color_values) <= 255 or not all(
                    isinstance(value, str) and len(value) == 6 for value in palette_color_values):
                raise ValueError('입력 팔레트는 6자리 HEX 색상 배열이어야 합니다.')
            settings['sourcePalette'] = palette_color_values
    margin = payload.get('margin', 2)
    if type(margin) is not int or not 0 <= margin <= 8192:
        raise ValueError('축소 전 여백은 0~8192px 정수로 입력하세요.')
    settings['processing']['margin'] = margin
    settings.update(width=payload.get('width', 256), height=payload.get('height', 256),
                    optimize=payload.get('optimize', True), cleanup=payload.get('cleanup', True))
    if (not isinstance(settings['name'], str) or not 1 <= len(settings['name']) <= 255
            or any(type(settings[key]) is not int or not 1 <= settings[key] <= 8192
                   for key in ('columns', 'rows', 'width', 'height'))
            or any(type(value) is not bool for value in (settings['optimize'], settings['cleanup'], payload.get('dryRun', False)))):
        raise ValueError('크기, 열·행, 파일명 또는 축소 옵션 오류')
    before_image_bytes, original_image_size = decode_palette_image(before)
    result_image_bytes = run_palette_worker(before_image_bytes, settings)
    if payload.get('dryRun'):
        result = dict(original=original_image_size, settings=settings, dryRun=True)
    else:
        source = execute_palette_command('palette-load', {'id':payload['id'], 'image':'source'})['png'] if input_from_history else before
        result = save_palette_record(dict(settings=settings, source=source, before=before,
                                          result=base64.b64encode(result_image_bytes).decode('ascii')))
    return dict(result, sha256=hashlib.sha256(result_image_bytes).hexdigest(), bytes=len(result_image_bytes))


def clean_history_fringe(payload):
    """최종 시트만 한 번 보정한다. 미리보기와 무변경 요청은 이력을 만들지 않는다."""
    if set(payload) != {'id', PALETTE_FRINGE, 'dryRun'} or type(payload['dryRun']) is not bool:
        raise ValueError('잔색 보정은 이력 ID, fringe, dryRun만 지정하세요.')
    options = payload[PALETTE_FRINGE]
    if not isinstance(options, dict) or set(options) - {'brightness', 'maxChroma', 'keepColors'}:
        raise ValueError('잔색 선택 설정 오류')
    rules = dict({'brightness': 190, 'maxChroma': 32, 'keepColors': []}, **options)
    for key in ('brightness', 'maxChroma'):
        if type(rules[key]) is not int or not 0 <= rules[key] <= 255:
            raise ValueError('밝기와 채널 차이는 0~255 정수여야 합니다.')
    colors = rules['keepColors']
    if not isinstance(colors, list) or len(colors) > 255 or not all(
            isinstance(color, str) and re.fullmatch(r'[0-9a-fA-F]{6}', color) for color in colors):
        raise ValueError('유지 색상은 6자리 HEX 배열이어야 합니다.')

    def load_image(kind):
        return execute_palette_command(PALETTE_LOAD_COMMAND, dict(id=payload['id'], image=kind))

    current = load_image(PALETTE_RESULT_IMAGE)
    original, _ = decode_palette_image(current['png'])
    settings = current['record']['settings']
    worker = dict(settings, fringe=rules)
    result = run_palette_worker(original, worker)
    # PNG 직렬화 이후에도 워커가 검증한 RGBA와 일치해야 발행한다.
    with Image.open(BytesIO(result)) as decoded:
        if hashlib.sha256(decoded.tobytes()).hexdigest() != worker['pixelDigest']:
            raise ValueError('잔색 보정 PNG 픽셀 검증 실패')
    verification = worker['verification']
    report = dict(parentId=payload['id'], sourceSha256=hashlib.sha256(original).hexdigest(),
                  sha256=hashlib.sha256(result).hexdigest(), dryRun=payload['dryRun'],
                  saved=False, verification=verification)
    if payload['dryRun'] or not verification['removed']:
        return report
    settings['processing'] = dict(settings['processing'], parentId=payload['id'],
                                  fringe=rules, verification=verification)
    record = save_palette_record(dict(settings=settings, source=load_image('source')['png'],
                                      before=load_image('before')['png'], result=base64.b64encode(result).decode()))
    return {**record, **report, 'saved': True}
