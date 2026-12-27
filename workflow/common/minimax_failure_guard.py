"""Pause waiting MiniMax I2V jobs after two consecutive identical worker failures."""
from workflow.common.gpu_job_contract import (
    WORKER_COMPLETED_STATE,
    WORKER_FAILED_STATE,
    WORKER_PAUSED_STATE,
    WORKER_QUEUED_STATE,
    WORKER_RUNNING_STATE,
    WORKER_STATUS_FILENAME,
)
from workflow.common.minimax_recovery_contract import (
    BF16_PRECISION,
    ATTEMPT_LOG_BOUNDARY, LEGACY_PAUSE_TEXT, REPEATED_FAILURE_EVENT,
    FP32_PRECISION,
    LAYER_REPORT,
    NUMERIC_DIAGNOSTICS,
    NUMERIC_MODE,
    REPEATED_FAILURE_RECORD,
    REPEATED_FAILURE_SIGNAL,
)
import hashlib
import json
from pathlib import Path
import re
import time

from workflow.common.generation_records import write_record_atomically
from workflow.common.gpu_chat_admission import hold_gpu_queue_lock


def record_outcome(queue, jobs, job, status):
    if job.parent != jobs or job.is_symlink():
        return
    marker = queue / '.minimax-i2v-failure'
    with hold_gpu_queue_lock(queue):
        attempt = status.get('attempt', '')
        if status.get('status') != WORKER_FAILED_STATE or not re.fullmatch('[0-9a-f]{32}', attempt):
            marker.unlink(missing_ok=True)
            return
        error = json.loads((job / 'attempts' / attempt / 'error.json').read_text())['error']
        if not error:
            marker.unlink(missing_ok=True)
            return
        signature = hashlib.sha256(error.encode()).hexdigest()
        now = time.time()
        previous = json.loads(marker.read_text()) if marker.is_file() else {}
        if previous.get('attempt') == attempt:
            return
        write_record_atomically(marker, dict(signature=signature, attempt=attempt, time=now))
        if previous.get('signature') != signature or not 0 <= now - previous['time'] <= 3600:
            return
        print(REPEATED_FAILURE_EVENT + ', 대기 작업 일시정지 요청', flush=True)
        for ticket in queue.glob('*.json'):
            try:
                if ticket.is_symlink():
                    continue
                target = Path(json.loads(ticket.read_text())['path'])
                if (target.parent != jobs or target == job or target.is_symlink()
                        or not re.fullmatch('[a-zA-Z0-9_-]{1,128}', target.name)
                        or (target / 'cancel.request').exists()):
                    continue
                if json.loads((target / WORKER_STATUS_FILENAME).read_text()).get('status') == WORKER_QUEUED_STATE:
                    with (target / 'pause.request').open('x') as signal:
                        signal.write(REPEATED_FAILURE_SIGNAL)
            except FileExistsError:
                continue
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                print('MiniMax 대기 작업 확인 실패', ticket.name, exc, flush=True)

        write_record_atomically(job/'attempts'/attempt/REPEATED_FAILURE_RECORD, {'time':now})


def _record(path):
    try:
        if path.is_symlink() or path.stat().st_size > 128 * 1024:
            return {}
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def repeated_failure_recorded(root, status):
    '''표시 파일이 없는 과거 기록은 마지막 실행 구간의 로그만 확인한다.'''
    if (root / REPEATED_FAILURE_RECORD).is_file():
        return True
    last_attempt = str(status.get('log', '')).rsplit(ATTEMPT_LOG_BOUNDARY, 1)[-1]
    return REPEATED_FAILURE_EVENT in last_attempt


def recovery_summary(job, status):
    """Return only display fields, never tensor contents, traceback or input text."""
    state = status.get('status')
    if state == WORKER_PAUSED_STATE and LEGACY_PAUSE_TEXT in str(status.get('message')):
        return '같은 오류가 2회 연속 발생해 대기열이 일시정지됐습니다. 최근 실패 작업의 진단을 확인하고 한 건만 먼저 재개하세요.'
    if state not in (WORKER_FAILED_STATE, WORKER_RUNNING_STATE, WORKER_COMPLETED_STATE):
        return ''
    attempt = status.get('attempt') or _record(job/'current-attempt.json').get('id')
    if not isinstance(attempt, str) or not re.fullmatch('[a-f0-9]{32}', attempt):
        return ''
    root = job/'attempts'/attempt
    if root.is_symlink():
        return ''
    retry = _record(root/NUMERIC_MODE).get('retry')
    messages = []
    if status.get('retry_pending'):
        messages.append('수치 오류로 독립 프로세스 재시도를 준비 중입니다.')
    if isinstance(retry, dict) and re.fullmatch('[a-f0-9]{32}', str(retry.get('previous', ''))):
        mode = {BF16_PRECISION:'수학 SDPA BF16', FP32_PRECISION:'수학 SDPA FP32'}.get(retry.get('precision'), '상세 계층 검사')
        messages.append(f'독립 프로세스 재시도 1/1 · {mode}')
        first = job/'attempts'/retry['previous']
    else:
        first = root
    if state == WORKER_FAILED_STATE and repeated_failure_recorded(root, status):
        messages.append('동일 오류 2회 연속 발생 · 대기 작업 일시정지 요청')
    evidence = _record(root/LAYER_REPORT) or _record(root/NUMERIC_DIAGNOSTICS)
    if not evidence and first != root:
        evidence = _record(first/LAYER_REPORT) or _record(first/NUMERIC_DIAGNOSTICS)
        if evidence:
            messages.append('최초 시도 진단')
    if evidence:
        layer = evidence.get('layer', 'transformer')
        boundary = evidence.get('boundary', '')
        step = evidence.get('model_evaluation')
        if type(step) is int and re.fullmatch(r'[\w.\[\]-]{1,180}', f'{layer}.{boundary}'):
            location = boundary if boundary.startswith(layer + '.') else f'{layer} · {boundary}'
            messages.append(f'평가 {step} · {location}')
        comparison = evidence.get('math')
        if isinstance(comparison, dict):
            for name in (BF16_PRECISION, FP32_PRECISION):
                values = comparison.get(name)
                if isinstance(values, dict) and 'nan' in values and 'inf' in values:
                    result = '비유한 값' if values['nan'] or values['inf'] else '유한'
                    messages.append(f'수학 SDPA {name.upper()} · {result}')
        tensors = evidence.get('tensors')
        if isinstance(tensors, dict):
            tensors = list(tensors.values())
        if isinstance(tensors, list):
            for item in tensors[:32]:
                if not isinstance(item, dict):
                    continue
                nan, inf = item.get('nan_count', item.get('nan')), item.get('inf_count', item.get('inf'))
                if type(nan) is int and type(inf) is int and (nan or inf):
                    label = {'output[0]':'영상', 'output[1]':'오디오'}.get(str(item.get('path')), '텐서')
                    messages.append(f'{label} NaN {nan:,}개 · Inf {inf:,}개')
    if state == WORKER_FAILED_STATE and messages:
        messages.append('작업 로그와 GPU 상태를 확인한 뒤 생성 재개 검토에서 한 건을 재개하세요. 반복되면 추가 재개를 중지하세요.')
    return ' / '.join(messages)
