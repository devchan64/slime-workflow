"""SLIME에서 공식 default 프로필의 ws_slime 프로젝트만 조회·이어쓴다."""
from pathlib import Path
import os
import re

PROJECT = Path(__file__).resolve().parents[4]
MODELS = ('qwen3.8-27b-local', 'hermes-local')


def require_owner(handler):
    """Linux 루프백에서 관리 게이트웨이와 8770 프록시 양쪽의 접속자를 확인한다."""
    import socket
    import sys

    def endpoint(host, port):
        return f"{int.from_bytes(socket.inet_aton(host), sys.byteorder):08X}:{port:04X}"

    if handler.client_address[0] != '127.0.0.1':
        raise ValueError('로컬 사용자 연결이 필요합니다.')
    peers = [(handler.client_address[1], handler.server.server_port)]
    forwarded = handler.headers.get_all('X-Slime-Local-Peer', [])
    if forwarded:
        if len(forwarded) != 1 or not re.fullmatch(r'[0-9]{1,5}:[0-9]{1,5}', forwarded[0]):
            raise ValueError('웹 GUI 연결을 확인할 수 없습니다.')
        peers.append(tuple(map(int, forwarded[0].split(':'))))
    wanted = {(endpoint('127.0.0.1', a), endpoint('127.0.0.1', b)) for a, b in peers}
    with open('/proc/net/tcp', encoding='ascii') as stream:
        for line in stream:
            row = line.split()
            if len(row) >= 10 and row[3] == '01' and row[7] == str(os.getuid()) and row[9] != '0':
                wanted.discard((row[1], row[2]))
    if wanted:
        raise ValueError('Hermes 소유자의 로컬 연결만 사용할 수 있습니다.')


def _rows(project):
    return {s['id']: s for repo in project['repos'] for group in repo['groups']
            for s in group['sessions'] if not s.get('archived') and s.get('source') in
            ('local', 'gui', 'desktop', 'tui', 'cli')}


async def project_chat(client, payload, root):
    project = (await client.rpc('projects.for_cwd', profile='default', cwd=root))['project']
    if not project or project['primary_path'] != root or project['name'] != 'ws_slime' or project['archived']:
        raise ValueError('공식 Hermes의 ws_slime 프로젝트 등록을 확인하세요.')
    action = payload.get('action')
    sid = payload.get('session_id', '')
    if action == 'send':
        text, request_id = payload.get('text'), payload.get('request_id')
        if not isinstance(text, str) or not text.strip() or len(text) > 8000:
            raise ValueError('메시지를 1~8000자로 입력하세요.')
        if not isinstance(request_id, str) or not re.fullmatch('[a-f0-9]{32}', request_id):
            raise ValueError('전송 ID를 확인하세요.')
    elif action not in ('list', 'view'):
        raise ValueError('지원하지 않는 프로젝트 대화 요청입니다.')

    if action == 'send' and sid == '':
        snap = await client.rpc('session.create', source='gui', profile='default', cwd=root,
                                project_id=project['id'], request_id=request_id,
                                model=MODELS[0], provider='custom')
        sid = snap['stored_session_id']
    else:
        tree = await client.rpc('projects.project_sessions', profile='default', project_id=project['id'])
        rows = _rows(tree['project'])
        if action == 'list':
            return {'sessions': [{'id': s['id'], 'title': s.get('title') or (s.get('preview') or '')[:64] or '새 대화',
                                  'model': s.get('model')} for s in
                                 sorted(rows.values(), key=lambda s: s.get('last_active') or 0, reverse=True)]}
        if not isinstance(sid, str) or sid not in rows:
            raise ValueError('ws_slime 목록에서 대화를 다시 선택하세요.')
        snap = await client.rpc('session.resume', profile='default', session_id=sid)
    info = snap['info']
    local = info.get('model') in MODELS and info.get('provider') == 'custom'
    busy = bool(snap.get('running') or snap.get('pending') or snap.get('queue_held'))
    if action == 'send':
        if not local:
            raise ValueError('Desktop에서 로컬 Qwen 대화를 선택하세요.')
        if busy:
            raise ValueError('진행 중인 응답이 끝난 후 다시 보내세요.')
        await client.rpc('prompt.submit', session_id=sid, text=text, submission_id=request_id)
        return {'id': sid}
    messages = [{'role': m['role'], 'text': m['content']} for m in snap['messages']
                if m.get('role') in ('user', 'assistant') and isinstance(m.get('content'), str) and m['content']]
    return {'id': sid, 'model': info.get('model'), 'local': local, 'busy': busy, 'messages': messages}


def _run(source, packages, root, payload):
    # SLIME과 Hermes가 모두 gateway 패키지를 사용하므로 import 경로를 분리한다.
    import sys
    import asyncio
    from pathlib import Path
    sys.path.extend([packages])
    sys.path.insert(0, source)
    sys.path.append(str(Path(root) / 'slime-workflow'))
    from hermes_cli.gateway_runtime import discover_gateway_endpoint
    from hermes_cli.gateway_client import connect_gateway
    from workflow.domains.hermes_agent.project_chat import project_chat

    async def run():
        d = discover_gateway_endpoint(Path.home() / '.hermes')
        if d.state != 'ready':
            return {'error': '공식 Hermes 게이트웨이를 시작하세요.'}
        async with connect_gateway(endpoint=d.endpoint) as client:
            try:
                return await project_chat(client, payload, root)
            except ValueError as exc:
                return {'error': str(exc)}
    return asyncio.run(run())


def execute_project_chat(payload):
    from concurrent import interpreters
    from workflow.domains.hermes_agent.runtime_integrity import chat_runtime_mounts
    if not isinstance(payload, dict) or set(payload) - {'action', 'session_id', 'text', 'request_id'}:
        raise ValueError('프로젝트 대화 입력을 확인하세요.')
    mounts = chat_runtime_mounts()
    if len(mounts) < 6 or mounts[5] != '/runtime/.venv':
        raise ValueError('공식 Hermes 실행 환경이 필요합니다.')
    packages = Path(mounts[4]) / 'lib/python3.14/site-packages'
    ctx = interpreters.create()
    try:
        result = ctx.call(_run, mounts[1], str(packages), str(PROJECT), payload)
    except interpreters.ExecutionFailed as exc:
        raise ValueError('공식 Hermes 연결을 확인하세요. 전송 결과는 대화 목록에서 확인하세요.') from exc
    finally:
        ctx.close()
    if 'error' in result:
        raise ValueError(result['error'])
    return result
