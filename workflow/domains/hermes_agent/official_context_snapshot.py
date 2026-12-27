"""공식 Hermes 전환 후보의 텍스트 대화 문맥을 구성한다.

조회 전용이다. 반환값은 접수 차단·서버 인증·이관 실행의 증거가 아니다.
"""
from workflow.common.gpu_job_contract import (
    WORKER_COMPLETED_STATE,
    TERMINAL_WORKER_STATES,
)
from workflow.domains.hermes_agent.session_contract import (
    ASSISTANT_MESSAGE_ROLE,
    CHAT_REQUEST_CANCELLED,
    CHAT_REQUEST_DISPATCHED,
    USER_MESSAGE_ROLE,
)
import hashlib
import json
from pathlib import Path

CONTEXT_IMPORT_OPERATION = 'import'


def _digest(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def context_snapshot_digest(snapshot):
    """문맥 내용과 각 작업의 관측 결과를 함께 고정한다."""
    return _digest(snapshot)


def build_official_import_params(session_id, request_id, snapshot, *, expected_snapshot_sha256, workspace):
    """고정된 후보를 공식 이력 가져오기 요청으로 변환한다. 전송은 수행하지 않는다.

    작업 디렉터리 지정은 격리가 아니다. 호출자는 파일 접근 경계와 저장된 연결
    의도 및 작업 종료를 다시 검증해야 한다. 공식 응답에서
    skipped가 나오면 기존 이력이 일치한다고 추정해서는 안 된다.
    """
    from workflow.domains.hermes_agent.official_session_protocol import create_params
    import_id = create_params(session_id, request_id)['request_id']
    if not isinstance(workspace, (str, Path)) or not Path(workspace).is_absolute():
        raise ValueError('공식 대화 이관 작업 공간의 절대 경로가 필요합니다.')
    try:
        directory = Path(workspace).resolve(strict=True)
        if not directory.is_dir():
            raise ValueError('공식 대화 이관 작업 공간이 디렉터리가 아닙니다.')
    except OSError as error:
        raise ValueError('공식 대화 이관 작업 공간을 확인할 수 없습니다.') from error
    if (not isinstance(expected_snapshot_sha256, str)
            or not isinstance(snapshot, dict) or set(snapshot) != {'messages', 'session_sha256', 'jobs', 'context_sha256'}
            or context_snapshot_digest(snapshot) != expected_snapshot_sha256):
        raise ValueError('공식 대화 이관 문맥 지문이 다릅니다.')
    messages = snapshot['messages']
    if (not isinstance(messages, list) or len(messages) > 10000
            or any(not isinstance(row, dict) or set(row) != {'role', 'content'}
                   or row['role'] not in (USER_MESSAGE_ROLE, ASSISTANT_MESSAGE_ROLE) or not isinstance(row['content'], str)
                   for row in messages)
            or snapshot['context_sha256'] != _digest(messages)):
        raise ValueError('공식 대화 이관 메시지 형식이 다릅니다.')
    imported_session_id = 'slime-history-' + import_id.removeprefix('slime-')
    entry = {'id': imported_session_id, 'source': 'cli', 'cwd': str(directory),
             'messages': [dict(row) for row in messages]}
    if len(json.dumps(entry, ensure_ascii=False, separators=(',', ':')).encode('utf-8')) > 5 * 1024 * 1024:
        raise ValueError('공식 Hermes 세션 이관 크기 한도를 초과했습니다.')
    return {'session_id': imported_session_id, 'request_id': import_id, 'expected_revision': 0,
            'operation': CONTEXT_IMPORT_OPERATION, 'payload': {'sessions': [entry]}}


def verify_official_import_result(result, *, expected_session_id):
    """해당 요청이 새 이력 하나를 저장했다는 공식 응답만 수락한다.

    이 응답은 이후 이력 변경이나 재개·모델 실행의 증거가 아니다.
    """
    if (not isinstance(expected_session_id, str) or not expected_session_id.startswith('slime-history-')
            or len(expected_session_id) != len('slime-history-') + 64
            or any(c not in '0123456789abcdef' for c in expected_session_id[len('slime-history-'):])
            or not isinstance(result, dict) or result.get('session_id') != expected_session_id
            or result.get('operation') != CONTEXT_IMPORT_OPERATION or result.get('ok') is not True
            or type(result.get('revision')) is not int or result['revision'] < 1
            or type(result.get('execution_generation')) is not int or result['execution_generation'] < 0
            or type(result.get('imported')) is not int or result['imported'] != 1
            or type(result.get('skipped')) is not int or result['skipped'] != 0
            or type(result.get('detached')) is not int or result['detached'] != 0
            or result.get('imported_ids') != [expected_session_id]
            or result.get('skipped_ids') != [] or result.get('errors') != []):
        raise ValueError('공식 Hermes 이력 가져오기 결과를 확인할 수 없습니다.')
    return {'session_id': expected_session_id, 'revision': result['revision'],
            'execution_generation': result['execution_generation']}


def prepare_context_snapshot(session, read_job):
    if not isinstance(session, dict) or not isinstance(session.get('messages'), list):
        raise ValueError('기존 대화 기록을 확인할 수 없습니다.')
    queue = session.get('chat_queue', [])
    if not isinstance(queue, list) or any(not isinstance(row, dict) for row in queue):
        raise ValueError('대화 대기열을 확인할 수 없습니다.')
    if any(row.get('state') not in (CHAT_REQUEST_CANCELLED, CHAT_REQUEST_DISPATCHED) for row in queue):
        raise ValueError('대기 중이거나 상태를 확인할 수 없는 대화 요청이 있습니다.')
    records = session['messages']
    if any(not isinstance(row, dict) for row in records):
        raise ValueError('기존 대화 메시지를 확인할 수 없습니다.')
    known_jobs = {(row.get('request_id'), row.get('job_id')) for row in records if row.get('request_id') and row.get('job_id')}
    if any(not row.get('request_id') or not row.get('job_id') or (row['request_id'], row['job_id']) not in known_jobs
           for row in queue if row.get('state') == CHAT_REQUEST_DISPATCHED):
        raise ValueError('접수된 대기 요청과 대화 작업의 연결을 확인할 수 없습니다.')
    operation = session.get('context_operation')
    if operation is not None:
        if not isinstance(operation, dict) or not isinstance(operation.get('job_id'), str):
            raise ValueError('대화 정리 작업의 접수 상태를 확인할 수 없습니다.')
        context_job = read_job(operation['job_id'])
        if (not isinstance(context_job, dict) or not isinstance(context_job.get('status'), dict)
                or context_job['status'].get('status') not in TERMINAL_WORKER_STATES):
            raise ValueError('대화 정리 작업의 종료를 확인할 수 없습니다.')
    if any(row.get('form_id') for row in records):
        raise ValueError('생성 폼과 첨부의 공식 대화 이관을 지원하지 않습니다.')
    context, jobs = [], []
    for row in records:
        text = row.get('text')
        if not isinstance(text, str):
            raise ValueError('기존 메시지 본문을 확인할 수 없습니다.')
        if row.get('result_notice'):
            if row.get('role') != ASSISTANT_MESSAGE_ROLE:
                raise ValueError('기존 결과 알림의 역할이 올바르지 않습니다.')
            context.append({'role': ASSISTANT_MESSAGE_ROLE, 'content': text})
            continue
        if row.get('role') != USER_MESSAGE_ROLE or not isinstance(row.get('job_id'), str):
            raise ValueError('기존 메시지의 작업 연결을 확인할 수 없습니다.')
        job = read_job(row['job_id'])
        if not isinstance(job, dict) or not isinstance(job.get('status'), dict):
            raise ValueError('이전 작업의 상태를 확인할 수 없습니다.')
        state = job['status'].get('status')
        if state not in TERMINAL_WORKER_STATES:
            raise ValueError('이전 작업의 종료가 확인되지 않았습니다.')
        if job.get('final_response_truncated'):
            raise ValueError('이전 응답이 잘렸습니다.')
        answer = job.get('final_response')
        if answer is not None and not isinstance(answer, str):
            raise ValueError('이전 응답 본문을 확인할 수 없습니다.')
        if state == WORKER_COMPLETED_STATE and not answer:
            raise ValueError('완료된 이전 작업의 응답을 확인할 수 없습니다.')
        context.extend(({'role': USER_MESSAGE_ROLE, 'content': text},
                        {'role': ASSISTANT_MESSAGE_ROLE, 'content': answer or '[최종 응답 없음: ' + state + ']'}))
        jobs.append({'job_id': row['job_id'], 'status': state, 'response_sha256': _digest(answer)})
    return {'messages': context, 'session_sha256': _digest({'messages': records, 'chat_queue': queue,
                                                             'context_operation': operation}),
            'jobs': jobs, 'context_sha256': _digest(context)}
