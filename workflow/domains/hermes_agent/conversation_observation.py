"""대화 작업과 상주 모델의 관측 신호를 구분해 읽는다."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from .gpu_handoff_contract import RESIDENT_MODEL_READY, RESIDENT_MODEL_UNKNOWN, WORKER_REQUEST_FILENAME
from .worker_event_contract import (
    MODEL_OBSERVATION_FILENAME, TOOL_RESULT_EVENT_TYPE, TOOL_USE_EVENT_TYPE, WORKER_EVENTS_FILENAME,
    WORKER_RESULT_EVENT, WORKER_SERVER_LOG,
)

INACTIVE_CHAT_EXECUTOR = 'not_running'
OPENAI_PROVIDER_NAME = 'openai'
REMOTE_MODEL_STATE = 'api'
OBSERVABLE_EVENT_TYPES = (TOOL_USE_EVENT_TYPE, TOOL_RESULT_EVENT_TYPE, WORKER_RESULT_EVENT)
REQUEST_OBSERVATION_FIELDS = ('active', 'last_request_at', 'last_response_at', 'last_end_at')


_PROMPT_PROGRESS = re.compile(r'task\s+(\d+)\s+\| prompt processing, n_tokens\s*=\s*(\d+), progress\s*=\s*([0-9.]+),.*?/\s*([0-9.]+) tokens per second')
_GENERATION = re.compile(r'\bn_gen\s*=\s*(\d+),\s*tg\s*=\s*[\d.]+ t/s,\s*tg_3s\s*=\s*(\d+(?:\.\d+)?) t/s')
_FINAL_SPEED = re.compile(r'task\s+(\d+)\s+\|\s+eval time\s*=.*?\s+(\d+) tokens.*?([0-9.]+) tokens per second')
_TASK = re.compile(r'task\s+(\d+)\s+\|')

def model_token_signal(log):
    """상주 모델 전체 로그의 최신 작업만 해석한다. 대화 작업별 신호가 아니다."""
    try:
        with log.open('rb') as f:
            f.seek(max(0,log.stat().st_size-131072)); lines=f.read().decode('utf-8',errors='replace').splitlines()
        task=None;progress=None;speed=None;generation=None
        for line in lines:
            match=_TASK.search(line)
            if not match: continue
            if match.group(1)!=task: task=match.group(1);progress=None;speed=None;generation=None
            match=_PROMPT_PROGRESS.search(line)
            if match: progress={'tokens':int(match.group(2)),'fraction':float(match.group(3)),'tokens_per_second':float(match.group(4))}
            sample=_GENERATION.search(line)
            if sample: generation={'tokens':int(sample[1]), 'tokens_per_second':float(sample[2])}
            match=_FINAL_SPEED.search(line)
            if match: speed={'tokens':int(match.group(2)),'tokens_per_second':float(match.group(3))}
        result={}
        if progress: result['input']=progress
        if speed: result['output_completed']=speed
        elif generation: result['output_sample']=generation
        return result
    except (OSError,ValueError,OverflowError): return {}

def _read_request_activity(job_path: Path) -> dict | None:
    """현재 작업의 연결 수와 시각만 돌려준다. 관측 기록 오류로 실행 상태를 바꾸지 않는다."""
    from .delegation_store import read_bounded_delegation_record

    try:
        observation = read_bounded_delegation_record(job_path / MODEL_OBSERVATION_FILENAME)
        if not isinstance(observation, dict):
            return None
        active_count = observation.get('active')
        if type(active_count) is not int or not 0 <= active_count <= 100:
            return None
        return {key: observation.get(key) for key in REQUEST_OBSERVATION_FIELDS}
    except (OSError, ValueError, TypeError):
        return None


def _last_event_timestamp(job_path: Path) -> str | None:
    """로그의 끝부분에서 시각이 있는 마지막 도구 호출·결과·최종 답변을 찾는다."""
    event_path = job_path / WORKER_EVENTS_FILENAME
    try:
        if not event_path.is_file() or event_path.is_symlink():
            return None
        with event_path.open('rb') as stream:
            stream.seek(max(0, event_path.stat().st_size - 128000))
            lines = stream.read().decode('utf-8', errors='replace').splitlines()
        for line in reversed(lines):
            try:
                event = json.loads(line)
            except (ValueError, TypeError):
                continue
            if not isinstance(event, dict) or event.get('type') not in OBSERVABLE_EVENT_TYPES:
                continue
            stamp = event.get('timestamp')
            if isinstance(stamp, (int, float)) and not isinstance(stamp, bool):
                return datetime.fromtimestamp(stamp / 1000, timezone.utc).isoformat()
    except (OSError, ValueError, OverflowError, TypeError):
        return None
    return None


def conversation_observation(job_path, status, session_id):
    """작업 실행기와 공유 모델의 상태를 구분한다. 모델 로그는 요청의 세션을 확인한 뒤에만 읽는다."""
    from .resident_chat_executor import (
        CHAT_ACTIVE_WORKER_STATES, CHAT_EXECUTOR_UNKNOWN_STATE, CHAT_EXECUTOR_VERIFIED_IDENTITY,
        OPENAI_CHAT_RESIDENT_ID, observe_resident_chat_status,
    )

    result = {'executor': INACTIVE_CHAT_EXECUTOR, 'last_event_at': None, 'model': {'state': RESIDENT_MODEL_UNKNOWN}}
    if status.get('status') not in (*CHAT_ACTIVE_WORKER_STATES, CHAT_EXECUTOR_UNKNOWN_STATE):
        return result
    path = Path(job_path)
    try:
        from .delegation_store import read_bounded_delegation_record

        request = read_bounded_delegation_record(path / WORKER_REQUEST_FILENAME)
        if isinstance(request, dict) and request.get('resident_id'):
            observed = observe_resident_chat_status(path, status)
            verified = observed.get('status') in CHAT_ACTIVE_WORKER_STATES
            result['executor'] = CHAT_EXECUTOR_VERIFIED_IDENTITY if verified else CHAT_EXECUTOR_UNKNOWN_STATE
            from .resident_queue import RESIDENT_ROOT, inspect_resident

            resident_id = request['resident_id']
            if not isinstance(request.get('context'), dict) or request['context'].get('session_id') != session_id:
                raise ValueError('session mismatch')
            if resident_id == OPENAI_CHAT_RESIDENT_ID:
                model = {'state': REMOTE_MODEL_STATE}
                result['provider'] = OPENAI_PROVIDER_NAME
            else:
                model = inspect_resident(resident_id, session_id)
            result['model'] = {'state': model.get('state', RESIDENT_MODEL_UNKNOWN)}
            if verified:
                activity = _read_request_activity(path)
                if activity is not None:
                    result['request'] = activity
            if model.get('state') == RESIDENT_MODEL_READY and re.fullmatch(r'[A-Za-z0-9_-]{8,80}', resident_id):
                log = RESIDENT_ROOT / resident_id / WORKER_SERVER_LOG
                if log.is_file() and not log.is_symlink():
                    result['model']['last_log_at'] = datetime.fromtimestamp(log.stat().st_mtime, timezone.utc).isoformat()
                    result['model']['tokens'] = model_token_signal(log)
    except (OSError, ValueError, TypeError, KeyError):
        result['executor'] = CHAT_EXECUTOR_UNKNOWN_STATE
    result['last_event_at'] = _last_event_timestamp(path)
    return result
