"""스프라이트 팔레트 작업의 원본, 축소 직전 투명 시트와 최종 결과를 함께 보관한다."""
from .sheet_format import SHEET_PNG_FORMAT
from .palette_commands import (
    PALETTE_DELETE_COMMAND,
    PALETTE_HISTORY_COMMAND,
    PALETTE_LOAD_COMMAND,
    PALETTE_MARKER_COMMAND,
    PALETTE_RESET_ACTION,
    PALETTE_RESET_COMMAND,
    PALETTE_RESET_PREVIEW_COMMAND,
    PALETTE_RESIZE_COMMAND,
    PALETTE_SAVE_COMMAND,
)
import base64
from datetime import datetime
from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from uuid import uuid4
from zoneinfo import ZoneInfo

from PIL import Image

from workflow.common.generation_records import write_record_atomically

PALETTE_RESULT_FILENAME = 'result.json'
PALETTE_IMAGE_SUFFIX = '.png'
PALETTE_CLEARED_STATUS = 'cleared'
PALETTE_HISTORY_ROOT = Path(__file__).resolve().parents[3] / '.local/generation-history/sprite-palette-tool'
PALETTE_IMAGE_NAMES = ('source', 'before', 'result')
PALETTE_RECORD_PATTERN = re.compile(r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}')


def decode_palette_image(encoded_image_data):
    if not isinstance(encoded_image_data, str) or len(encoded_image_data) > 90_000_000:
        raise ValueError('PNG 데이터 크기 오류')
    image_file_bytes = base64.b64decode(encoded_image_data, validate=True)
    try:
        with Image.open(BytesIO(image_file_bytes), formats=[SHEET_PNG_FORMAT]) as source_image_file:
            if (max(source_image_file.size) > 8192 or source_image_file.width * source_image_file.height > 16777216
                    or source_image_file.is_animated):
                raise ValueError('단일 PNG 시트의 크기를 확인하세요.')
            image_pixel_size = source_image_file.size
            source_image_file.verify()
        with Image.open(BytesIO(image_file_bytes), formats=[SHEET_PNG_FORMAT]) as verified_image_file:
            verified_image_file.load()
    except (OSError, SyntaxError, Image.DecompressionBombError) as image_read_error:
        raise ValueError('PNG 파일 오류') from image_read_error
    return image_file_bytes, image_pixel_size


def save_palette_record(command_payload_value):
    if set(command_payload_value) != {*PALETTE_IMAGE_NAMES, 'settings'}:
        raise ValueError('원본, 축소 전후 시트와 설정이 모두 필요합니다.')
    sheet_output_settings = command_payload_value['settings']
    if not isinstance(sheet_output_settings, dict) or set(sheet_output_settings) != {
        'name', 'columns', 'rows', 'width', 'height', 'optimize', 'cleanup', 'sourcePalette', 'palette', 'processing'
    }:
        raise ValueError('시트 설정 오류')
    if (not isinstance(sheet_output_settings['name'], str) or not 1 <= len(sheet_output_settings['name']) <= 255
            or not isinstance(sheet_output_settings['processing'], dict)
            or len(json.dumps(sheet_output_settings)) > 100000
            or any(type(sheet_output_settings[field]) is not bool for field in ('optimize', 'cleanup'))
            or any(type(sheet_output_settings[field]) is not int or not 1 <= sheet_output_settings[field] <= 8192
                   for field in ('width', 'height', 'columns', 'rows'))):
        raise ValueError('시트 설정값 오류')
    for palette_field_name in ('palette', 'sourcePalette'):
        palette_color_values = sheet_output_settings[palette_field_name]
        if (not isinstance(palette_color_values, list) or not 1 <= len(palette_color_values) <= 255
                or not all(isinstance(value, str) and re.fullmatch('[0-9a-fA-F]{6}', value)
                           for value in palette_color_values)):
            raise ValueError('팔레트 색상 오류')
    column_count_value, row_count_value = sheet_output_settings['columns'], sheet_output_settings['rows']
    target_pixel_size = (sheet_output_settings['width'] * column_count_value,
                         sheet_output_settings['height'] * row_count_value)
    history_record_id = datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y-%m-%d_%H-%M-%S-') + uuid4().hex[:8]
    PALETTE_HISTORY_ROOT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=PALETTE_HISTORY_ROOT) as temporary_directory_name:
        staging_record_path = Path(temporary_directory_name)
        image_size_values = {}
        for image_field_name in PALETTE_IMAGE_NAMES:
            image_file_bytes, image_size_values[image_field_name] = decode_palette_image(command_payload_value[image_field_name])
            (staging_record_path / (image_field_name + PALETTE_IMAGE_SUFFIX)).write_bytes(image_file_bytes)
        original_sheet_size = image_size_values['source']
        if (column_count_value * row_count_value > 256 or original_sheet_size[0] % column_count_value
                or original_sheet_size[1] % row_count_value or image_size_values['before'] != original_sheet_size
                or image_size_values['result'] != target_pixel_size
                or all(target > original for target, original in zip(target_pixel_size, original_sheet_size))):
            raise ValueError('원본과 축소 전후 시트 크기 또는 프레임 배치 오류')
        history_record_data = dict(id=history_record_id, original=original_sheet_size, settings=sheet_output_settings)
        write_record_atomically(staging_record_path / PALETTE_RESULT_FILENAME, history_record_data)
        staging_record_path.rename(PALETTE_HISTORY_ROOT / history_record_id)
    return history_record_data


def read_palette_record(history_record_id):
    if not isinstance(history_record_id, str) or not PALETTE_RECORD_PATTERN.fullmatch(history_record_id):
        raise ValueError('이력 ID 오류')
    history_record_path = PALETTE_HISTORY_ROOT / history_record_id
    record_metadata_file = history_record_path / PALETTE_RESULT_FILENAME
    if history_record_path.is_symlink() or record_metadata_file.is_symlink() or not record_metadata_file.is_file():
        raise ValueError('이력을 찾을 수 없습니다.')
    return json.loads(record_metadata_file.read_text(encoding='utf-8'))


def inspect_palette_deletion(record_id):
    record = read_palette_record(record_id)
    if not isinstance(record, dict) or record.get('id') != record_id or not isinstance(record.get('settings'), dict):
        raise ValueError('이력 ID 또는 설정 오류')
    expected = {PALETTE_RESULT_FILENAME, *(name + PALETTE_IMAGE_SUFFIX for name in PALETTE_IMAGE_NAMES)}
    files = {}
    for path in sorted((PALETTE_HISTORY_ROOT / record_id).iterdir()):
        if path.name not in expected or path.is_symlink() or not path.is_file():
            raise ValueError('예상하지 못한 파일이 있어 이력을 삭제할 수 없습니다.')
        stat = path.stat()
        files[path.name] = [stat.st_size, str(stat.st_mtime_ns)]
    return dict(id=record_id, marked=bool(record.get('marked')), files=files)


def delete_palette_files(job):
    directory = PALETTE_HISTORY_ROOT / job['id']
    for name in PALETTE_IMAGE_NAMES:
        (directory / (name + PALETTE_IMAGE_SUFFIX)).unlink(missing_ok=True)
    (directory / PALETTE_RESULT_FILENAME).unlink()
    directory.rmdir()


def palette_reset_preview():
    jobs, blocked = [], []
    for path in sorted(PALETTE_HISTORY_ROOT.glob('*')):
        if not PALETTE_RECORD_PATTERN.fullmatch(path.name):
            continue
        try:
            job = inspect_palette_deletion(path.name)
            if len(job['files']) != len(PALETTE_IMAGE_NAMES) + 1:
                raise ValueError('미완성 이력')
            jobs.append(job)
        except (ValueError, OSError):
            blocked.append(dict(id=path.name, reason='파일 구성 또는 기록 확인 불가'))
    marked = sum(job['marked'] for job in jobs)
    notice = f'마커 이력 {marked}건 포함. 입력 파일, 다운로드한 파일과 등록 에셋은 유지됩니다.'
    if blocked:
        notice += ' 파일 구성이나 기록을 확인할 수 없는 이력은 보존합니다.'
    return dict(jobs=jobs, blocked_jobs=blocked, job_count=len(jobs), can_reset=bool(jobs),
                scope='검색·마커 필터와 페이지에 관계없이 팔레트 이력의 원본 사본, 축소 전후 PNG, 팔레트와 설정을 영구 삭제합니다.',
                notice=notice)


def reset_confirmed_palette_history(command_payload_value):
    """목록 전체를 먼저 대조하고 각 삭제 직전에 다시 검증한다. 중간 실패 시 이미 삭제한 파일은 복원되지 않는다."""
    if set(command_payload_value) != {'action', 'expected_jobs'} or command_payload_value['action'] != PALETTE_RESET_ACTION:
        raise ValueError('전체 삭제 대상과 확인이 필요합니다.')
    preview = palette_reset_preview()
    jobs = preview['jobs']
    if not jobs or jobs != command_payload_value['expected_jobs']:
        raise ValueError('삭제 대상이 변경되었거나 없습니다. 다시 조회하세요.')
    for job in jobs:
        if inspect_palette_deletion(job['id']) != job:
            raise ValueError('이력이 변경되었습니다. 삭제 결과를 다시 확인하세요.')
        delete_palette_files(job)
    return dict(status=PALETTE_CLEARED_STATUS, deleted_jobs=len(jobs), skipped_jobs=preview['blocked_jobs'],
                deleted_bytes=sum(size for job in jobs for size, _ in job['files'].values()))


def execute_palette_command(operation_command_name, command_payload_value):
    if not isinstance(command_payload_value, dict) or PALETTE_HISTORY_ROOT.is_symlink():
        raise ValueError('팔레트 이력 요청 오류')
    if operation_command_name == PALETTE_MARKER_COMMAND:
        if set(command_payload_value) != {'id', 'marked'} or type(command_payload_value['marked']) is not bool:
            raise ValueError('생성 이력 ID와 마커 상태가 필요합니다.')
        history_record_id = command_payload_value['id']
        history_record_data = read_palette_record(history_record_id)
        if history_record_data.get('id') != history_record_id:
            raise ValueError('이력 ID 불일치')
        history_record_data['marked'] = command_payload_value['marked']
        write_record_atomically(PALETTE_HISTORY_ROOT / history_record_id / PALETTE_RESULT_FILENAME, history_record_data)
        return {'id': history_record_id, 'marked': history_record_data['marked']}
    if operation_command_name == PALETTE_DELETE_COMMAND:
        if set(command_payload_value) != {'id', 'confirm'} or command_payload_value['confirm'] is not True:
            raise ValueError('삭제할 이력 ID와 확인이 필요합니다.')
        history_record_id = command_payload_value['id']
        delete_palette_files(inspect_palette_deletion(history_record_id))
        return {'deleted': history_record_id}
    if operation_command_name == PALETTE_RESET_PREVIEW_COMMAND and not command_payload_value:
        return palette_reset_preview()
    if operation_command_name == PALETTE_RESET_COMMAND:
        return reset_confirmed_palette_history(command_payload_value)
    if operation_command_name == PALETTE_RESIZE_COMMAND:
        from .palette_resize import resize_palette_history
        return resize_palette_history(command_payload_value)
    if operation_command_name == PALETTE_SAVE_COMMAND:
        return save_palette_record(command_payload_value)
    if operation_command_name == PALETTE_HISTORY_COMMAND and set(command_payload_value) <= {'offset', 'limit'}:
        offset = command_payload_value.get('offset', 0)
        limit = command_payload_value.get('limit', 20)
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError('이력 조회 범위 오류')
        history_record_list = []
        for history_record_path in sorted(PALETTE_HISTORY_ROOT.glob('*'), reverse=True):
            if not PALETTE_RECORD_PATTERN.fullmatch(history_record_path.name):
                continue
            try:
                history_record_list.append(read_palette_record(history_record_path.name))
            except (OSError, ValueError):
                continue
        if command_payload_value:
            return {'items': history_record_list[offset:offset+limit], 'total': len(history_record_list)}
        return {'items': history_record_list}
    if operation_command_name == PALETTE_LOAD_COMMAND and set(command_payload_value) == {'id', 'image'}:
        history_record_id = command_payload_value['id']
        image_field_name = command_payload_value['image']
        if image_field_name not in PALETTE_IMAGE_NAMES:
            raise ValueError('이미지 종류 오류')
        history_record_data = read_palette_record(history_record_id)
        history_image_path = PALETTE_HISTORY_ROOT / history_record_id / (image_field_name + PALETTE_IMAGE_SUFFIX)
        if history_image_path.is_symlink() or not history_image_path.is_file():
            raise ValueError('시트 파일을 찾을 수 없습니다.')
        return dict(record=history_record_data, png=base64.b64encode(history_image_path.read_bytes()).decode('ascii'))
    raise ValueError('팔레트 이력 명령 오류')
