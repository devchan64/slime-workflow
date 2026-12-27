"""에이전트의 Git 조회와 사용자 원문으로 승인된 Git 작업을 중계한다."""
import json
import re
from workflow.common.generation_records import write_record_atomically
from workflow.domains.hermes_agent.git_workspace import inspect, commit_and_push, snapshot_status
from .context_runtime import USER_MESSAGE_ROLE
from .git_workspace_client import EXECUTE_COMMAND, STATUS_COMMAND
from workflow.common.gpu_job_contract import WORKER_COMPLETED_STATE, WORKER_STATUS_FILENAME

STATUS_REQUEST = STATUS_COMMAND.encode()
EXECUTE_PREFIX = EXECUTE_COMMAND.encode() + b' '
GIT_REQUEST_HEADER = '헤르메스 Git 작업:'
GIT_STATUS_FILENAME = 'git-status-snapshot.json'
GIT_RECEIPT_FILENAME = 'git-workspace-receipt.json'


def authorize_question_selection(root, multi, prompt, context, job, record):
    """같은 세션의 질문에 대한 전체 선택을 당시 고정된 파일 내용에 결합한다."""
    match = re.fullmatch(r'질문 작업 (\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8})에 대한 답변:\n([1-3])\. ([^\n]+)\n답변: ([^\n]+)', prompt.strip())
    if not match:
        return False
    job_id, index_text, title, answer = match.groups()
    selection = re.fullmatch(r'([A-Za-z0-9_-]+)의 수정 파일 ([1-9][0-9]{0,2})개 전부', answer)
    if not selection:
        return False
    if not isinstance(context, dict) or not isinstance(context.get('session_id'), str):
        raise ValueError('질문의 저장소와 전체 파일 선택을 확인할 수 없습니다.')
    previous_job = job.parent / job_id
    if previous_job.is_symlink() or not previous_job.is_dir() or previous_job.resolve().parent != job.parent.resolve():
        raise ValueError('질문 작업을 확인할 수 없습니다.')
    from workflow.common.gpu_job_queue import read_bounded_gpu_observation_bytes
    def read_record(name):
        return json.loads(read_bounded_gpu_observation_bytes(previous_job / name, 1048576)[0])
    prior = read_record('request.json')
    status = read_record(WORKER_STATUS_FILENAME)
    if (status.get('status') != WORKER_COMPLETED_STATE or not isinstance(prior.get('context'), dict)
            or prior['context'].get('session_id') != context['session_id']):
        raise ValueError('같은 세션의 완료된 질문 작업이 아닙니다.')
    prior_prompt = prior.get('prompt', '')
    if (
        not isinstance(prior_prompt, str)
        or not re.search('커밋|\\bcommit\\b', prior_prompt, re.I)
        or (record.get('push') and (not re.search('푸시|\\bpush\\b', prior_prompt, re.I)))
    ):
        raise ValueError('질문을 만든 작업에서 커밋·푸시 지시를 확인할 수 없습니다.')
    from workflow.domains.hermes_agent.service import read_hermes_context_response
    text = read_hermes_context_response(previous_job)
    blocks = re.findall(r'(?m)^HERMES_QUESTION_FORM\s*\n([^\n]+)\nEND_HERMES_QUESTION_FORM\s*$', text)
    if len(blocks) != 1:
        raise ValueError('원래 질문 폼을 확인할 수 없습니다.')
    from generators.writer_agent.documents import parse_unique_json
    form = parse_unique_json(blocks[0])
    questions = form.get('questions') if isinstance(form, dict) else None
    index = int(index_text) - 1
    if (not isinstance(questions, list) or index >= len(questions) or not isinstance(questions[index], dict)
            or questions[index].get('title') != title or not isinstance(questions[index].get('options'), list)
            or answer not in questions[index]['options']):
        raise ValueError('사용자 답변이 원래 질문의 선택지와 일치하지 않습니다.')
    name, count = selection.group(1), int(selection.group(2))
    try:
        snapshots = read_record(GIT_STATUS_FILENAME)
    except FileNotFoundError:
        raise ValueError('질문 당시 고정된 파일 목록이 없습니다. 현재 상태를 다시 확인하세요.') from None
    frozen = snapshots.get(name) if isinstance(snapshots, dict) else None
    if not isinstance(frozen, dict) or not isinstance(frozen.get('files'), dict) or len(frozen['files']) != count:
        raise ValueError('질문 당시 고정된 파일 목록이 없습니다. 현재 상태를 다시 확인하세요.')
    if (record.get('repository') != name or record.get('head') != frozen.get('head')
            or record.get('branch') != frozen.get('branch') or not isinstance(record.get('paths'), list)
            or len(record['paths']) != count or set(record['paths']) != set(frozen['files'])):
        raise ValueError('선택한 파일 범위나 기준 커밋이 질문 당시와 다릅니다.')
    current = snapshot_status(root, multi, inspect(root, multi)).get(name)
    if current != frozen:
        raise ValueError('질문 이후 파일이나 Git 상태가 바뀌었습니다. 현재 상태를 다시 확인하세요.')
    return frozen


def serve_git_connections(listener, root, multi, prompt, job, context=None):
    while True:
        try:
            client, _ = listener.accept()
        except OSError:
            return
        with client:
            try:
                with client.makefile('rb') as stream:
                    request = stream.readline(65537).strip()
                if len(request) > 65536:
                    raise ValueError('Git 요청 크기 오류')
                if request == STATUS_REQUEST:
                    rows = inspect(root, multi)
                    snapshots = snapshot_status(root, multi, rows)
                    write_record_atomically(job / GIT_STATUS_FILENAME, snapshots)
                    result = {'repositories': [{**row, 'selection_snapshot': row['repository'] in snapshots} for row in rows]}
                elif request.startswith(EXECUTE_PREFIX):
                    header, sep, payload = prompt.partition('\n')
                    from generators.writer_agent.documents import parse_unique_json
                    if header.strip() == GIT_REQUEST_HEADER and sep:
                        record = parse_unique_json(payload)
                    else:
                        record = parse_unique_json(request[len(EXECUTE_PREFIX):].decode('utf-8'))
                        if (
                            not isinstance(record, dict)
                            or not re.search('커밋|\\bcommit\\b', prompt, re.I)
                            or re.search('하지\\s*(?:마|말|않)|금지|취소|보류|\\b(?:do not|never|don.t)\\b', prompt, re.I)
                        ):
                            raise ValueError('사용자의 명시적인 커밋 지시가 필요합니다.')
                        approved_selection = authorize_question_selection(root, multi, prompt, context, job, record)
                        repo = record.get('repository')
                        paths = record.get('paths')
                        scope = prompt
                        messages = context.get('messages', []) if isinstance(context, dict) else []
                        previous = [item.get('content', '') for item in messages if isinstance(item, dict) and item.get('role') == USER_MESSAGE_ROLE and isinstance(item.get('content'), str)] if isinstance(messages, list) else []
                        if previous and re.search(r'수정|변경|이전|방금|그것|그거|\b(?:changes|previous)\b', prompt, re.I):
                            prior = previous[-1]
                            if not re.search(r'하지\s*(?:마|말|않)|건드리지|제외|금지|취소|보류|\b(?:do not|never|don.t|exclude)\b', prior, re.I):
                                scope += '\n' + prior
                        def named(value):
                            return re.search(r'(?<![A-Za-z0-9_./-])' + re.escape(value) + r'(?![A-Za-z0-9_./-])', scope) is not None
                        if (
                            not approved_selection
                            and (not isinstance(repo, str) or re.search('(?<![A-Za-z0-9_.-])' + re.escape(repo) + '(?![A-Za-z0-9_.-])', scope) is None or (not isinstance(paths, list)) or any((not isinstance(path, str) or not (named(path) or named(repo + '/' + path)) for path in paths)))
                        ):
                            raise ValueError('저장소와 파일 경로를 사용자 지시에서 확인할 수 없습니다.')
                        if record.get('push') and not re.search(r'푸시|\bpush\b', prompt, re.I):
                            raise ValueError('푸시 지시를 확인할 수 없습니다.')
                    if not isinstance(record, dict):
                        raise ValueError('Git 작업 JSON 객체가 필요합니다.')
                    receipt = job / GIT_RECEIPT_FILENAME
                    if receipt.exists():
                        result = json.loads(receipt.read_text())
                    else:
                        result = commit_and_push(root, multi, record, expected_snapshot=(approved_selection or None) if header.strip() != GIT_REQUEST_HEADER else None)
                        write_record_atomically(receipt, result)
                else:
                    raise ValueError('지원하지 않는 Git 요청입니다.')
            except (OSError, ValueError, TypeError, KeyError, RuntimeError) as error:
                result = {'error': str(error) if isinstance(error, ValueError) else 'Git 작업 상태를 확인할 수 없습니다.'}
            try:
                client.sendall(json.dumps(result, ensure_ascii=False).encode() + b'\n')
            except OSError:
                pass
