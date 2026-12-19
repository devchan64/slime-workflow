"""저장 응답 유실 시 같은 요청의 완료 이력만 조회한다."""
from contextlib import contextmanager
from contextvars import ContextVar
import json
import re
import sys
from time import monotonic

from workflow.common.generation_records import write_record_atomically

_request = ContextVar('sheet_update', default=None)


@contextmanager
def timed_lock(name, lock):
    started = monotonic()
    with lock as value:
        if _request.get():
            print(f'sheet-update request={_request.get()} lock={name} wait_ms={(monotonic()-started)*1000:.1f}',
                  file=sys.stderr, flush=True)
        yield value


def execute_update(payload):
    from .sprite_sheet_editor import SPRITE_SHEET_JOB_ROOT, update_registered_sprite_sheet
    if not isinstance(payload, dict) or 'requestId' not in payload:
        return update_registered_sprite_sheet(payload)
    request = dict(payload)
    key = request.pop('requestId')
    if not isinstance(key, str) or not re.fullmatch('[0-9a-f]{32}', key):
        raise ValueError('잘못된 갱신 요청 ID입니다.')
    folder = SPRITE_SHEET_JOB_ROOT / '.receipts' / key
    receipt = folder / 'result.json'
    if request.get('statusOnly') is True:
        if set(request) != {'path', 'statusOnly'}:
            raise ValueError('갱신 조회에는 경로와 요청 ID만 필요합니다.')
        if not receipt.is_file():
            return {'status': 'pending' if folder.exists() else 'unknown'}
        result = json.loads(receipt.read_text())
        if result.get('path') != request['path']:
            raise ValueError('갱신 요청의 경로가 다릅니다.')
        return result

    started = monotonic()
    token = _request.set(key)
    outcome = 'unconfirmed'
    try:
        try:
            folder.mkdir(parents=True, exist_ok=False)
        except FileExistsError:
            raise ValueError('이미 접수한 갱신 요청입니다. 갱신 이력을 확인하세요.') from None
        try:
            result = update_registered_sprite_sheet(request)
        except Exception:
            write_record_atomically(receipt, {'status': 'unconfirmed', 'path': request.get('path')})
            raise
        write_record_atomically(receipt, result)
        outcome = result['id']
        return result
    finally:
        _request.reset(token)
        print(f'sheet-update request={key} result={outcome} elapsed_ms={(monotonic()-started)*1000:.1f}',
              file=sys.stderr, flush=True)
