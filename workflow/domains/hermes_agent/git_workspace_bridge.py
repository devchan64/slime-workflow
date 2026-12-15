"""에이전트의 Git 조회와 사용자 원문으로 승인된 Git 작업을 중계한다."""
import json
import re
from workflow.common.generation_records import write_record_atomically
from workflow.domains.hermes_agent.git_workspace import inspect, commit_and_push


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
                if request == b'status':
                    result = {'repositories': inspect(root, multi)}
                elif request.startswith(b'execute '):
                    header, sep, payload = prompt.partition('\n')
                    from generators.writer_agent.documents import parse_unique_json
                    if header.strip() == '헤르메스 Git 작업:' and sep:
                        record = parse_unique_json(payload)
                    else:
                        record = parse_unique_json(request[len(b'execute '):].decode('utf-8'))
                        if not isinstance(record, dict) or not re.search(r'커밋|\bcommit\b', prompt, re.I) or re.search(r'하지\s*(?:마|말|않)|금지|취소|보류|\b(?:do not|never|don.t)\b', prompt, re.I):
                            raise ValueError('사용자의 명시적인 커밋 지시가 필요합니다.')
                        repo = record.get('repository')
                        paths = record.get('paths')
                        scope = prompt
                        messages = context.get('messages', []) if isinstance(context, dict) else []
                        previous = [item.get('content', '') for item in messages if isinstance(item, dict) and item.get('role') == 'user' and isinstance(item.get('content'), str)] if isinstance(messages, list) else []
                        if previous and re.search(r'수정|변경|이전|방금|그것|그거|\b(?:changes|previous)\b', prompt, re.I):
                            prior = previous[-1]
                            if not re.search(r'하지\s*(?:마|말|않)|건드리지|제외|금지|취소|보류|\b(?:do not|never|don.t|exclude)\b', prior, re.I):
                                scope += '\n' + prior
                        def named(value):
                            return re.search(r'(?<![A-Za-z0-9_./-])' + re.escape(value) + r'(?![A-Za-z0-9_./-])', scope) is not None
                        if not isinstance(repo, str) or re.search(r'(?<![A-Za-z0-9_.-])' + re.escape(repo) + r'(?![A-Za-z0-9_.-])', scope) is None or not isinstance(paths, list) or any(not isinstance(path, str) or not (named(path) or named(repo + '/' + path)) for path in paths):
                            raise ValueError('저장소와 파일 경로를 사용자 지시에서 확인할 수 없습니다.')
                        if record.get('push') and not re.search(r'푸시|\bpush\b', prompt, re.I):
                            raise ValueError('푸시 지시를 확인할 수 없습니다.')
                    if not isinstance(record, dict):
                        raise ValueError('Git 작업 JSON 객체가 필요합니다.')
                    receipt = job / 'git-workspace-receipt.json'
                    if receipt.exists():
                        result = json.loads(receipt.read_text())
                    else:
                        result = commit_and_push(root, multi, record)
                        write_record_atomically(receipt, result)
                else:
                    raise ValueError('지원하지 않는 Git 요청입니다.')
            except (OSError, ValueError, TypeError, KeyError, RuntimeError) as error:
                result = {'error': str(error) if isinstance(error, ValueError) else 'Git 작업 상태를 확인할 수 없습니다.'}
            try:
                client.sendall(json.dumps(result, ensure_ascii=False).encode() + b'\n')
            except OSError:
                pass
