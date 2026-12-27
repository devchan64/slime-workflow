"""SLIME에서 공식 default 프로필의 ws_slime 프로젝트만 조회·이어쓴다."""
from pathlib import Path
import os
import re

from workflow.common.management_environment import GATEWAY_SERVER_HOST
from workflow.common.management_transport import LOCAL_PEER_HEADER
from .session_contract import (
    ASSISTANT_MESSAGE_ROLE, USER_MESSAGE_ROLE, OFFICIAL_LOCAL_MODEL, OFFICIAL_LOCAL_PROVIDER, QWEN_LOCAL_MODEL_ALIAS,
)
from .runtime_integrity import SANDBOX_ENVIRONMENT_PATH
from .openai_bridge import MODEL as OPENAI_MODEL

PROJECT = Path(__file__).resolve().parents[4]
MODELS = (QWEN_LOCAL_MODEL_ALIAS, OFFICIAL_LOCAL_MODEL)
SLIME_PROJECT_NAME = 'ws_slime'
DEFAULT_PROJECT_PROFILE = 'default'
PROJECT_SEND_ACTION = 'send'
PROJECT_LIST_ACTION = 'list'
PROJECT_VIEW_ACTION = 'view'
PROJECT_OPENAI_PROVIDER = 'openai'
RESET_MODEL_SELECTION = 'reset'
MODEL_CONFIRMATION_REQUIRED = 'confirmation_required'
PROJECT_FOR_DIRECTORY = 'projects.for_cwd'
CREATE_PROJECT_SESSION = 'session.create'
RESUME_PROJECT_SESSION = 'session.resume'
LIST_PROJECT_SESSIONS = 'projects.project_sessions'
MUTATE_PROJECT_SESSION = 'session.mutate'
SUBMIT_PROJECT_PROMPT = 'prompt.submit'
LOCAL_TCP_TABLE = '/proc/net/tcp'
TCP_ESTABLISHED_STATE = '01'
GATEWAY_PACKAGES_DIRECTORY = 'lib/python3.14/site-packages'
PROJECT_GUI_SOURCE = 'gui'
PROJECT_MODEL_ACTION = 'model'
MODEL_MUTATION_OPERATION = 'model'
PROJECT_CHAT_ACTIONS = (PROJECT_LIST_ACTION, PROJECT_VIEW_ACTION, PROJECT_SEND_ACTION, PROJECT_MODEL_ACTION)
PROJECT_WRITE_ACTIONS = (PROJECT_SEND_ACTION, PROJECT_MODEL_ACTION)
PROJECT_SESSION_SOURCES = ('local', PROJECT_GUI_SOURCE, 'desktop', 'tui', 'cli')


def require_owner(handler):
    """Linux 루프백에서 워크플로 게이트웨이와 8770 프록시 양쪽의 접속자를 확인한다."""
    if handler.client_address[0] != GATEWAY_SERVER_HOST:
        raise ValueError('로컬 사용자 연결이 필요합니다.')
    peers = [(handler.client_address[1], handler.server.server_port)]
    forwarded = handler.headers.get_all(LOCAL_PEER_HEADER, [])
    if forwarded:
        if len(forwarded) != 1 or not re.fullmatch(r'[0-9]{1,5}:[0-9]{1,5}', forwarded[0]):
            raise ValueError('웹 GUI 연결을 확인할 수 없습니다.')
        peers.append(tuple(map(int, forwarded[0].split(':'))))
    require_local_peers(peers)


def require_local_peers(peers):
    import socket
    import sys

    def endpoint(host, port):
        return f"{int.from_bytes(socket.inet_aton(host), sys.byteorder):08X}:{port:04X}"

    wanted = {(endpoint(GATEWAY_SERVER_HOST, a), endpoint(GATEWAY_SERVER_HOST, b)) for a, b in peers}
    with open(LOCAL_TCP_TABLE, encoding='ascii') as stream:
        for line in stream:
            row = line.split()
            if len(row) >= 10 and row[3] == TCP_ESTABLISHED_STATE and row[7] == str(os.getuid()) and row[9] != '0':
                wanted.discard((row[1], row[2]))
    if wanted:
        raise ValueError('Hermes 소유자의 로컬 연결만 사용할 수 있습니다.')


def _visible_project_sessions(project: dict) -> dict:
    """보관되지 않은 로컬 세션만 목록과 재개 대상에 포함한다."""
    return {
        session['id']: session
        for repository in project['repos']
        for group in repository['groups']
        for session in group['sessions']
        if not session.get('archived') and session.get('source') in PROJECT_SESSION_SOURCES
    }


def _project_session_busy(snapshot: dict) -> bool:
    return bool(snapshot.get('running') or snapshot.get('pending') or snapshot.get('queue_held'))


def _validated_model_request(action: str, payload: dict) -> tuple[str, str, bool, str]:
    """모델 변경과 발신 모두 외부 모델을 선택할 때마다 명시적인 동의를 확인한다."""
    request_id = payload.get('request_id')
    if not isinstance(request_id, str) or not re.fullmatch('[a-f0-9]{32}', request_id):
        raise ValueError('요청 ID를 확인하세요.')
    selected_model = payload.get('model', MODELS[0] if action == PROJECT_SEND_ACTION else None)
    if selected_model not in (MODELS[0], OPENAI_MODEL):
        raise ValueError('지원하는 대화 모델을 선택하세요.')
    uses_external_model = selected_model == OPENAI_MODEL
    if uses_external_model and payload.get('allow_openai') is not True:
        raise ValueError('OpenAI 외부 전송 확인이 필요합니다.')
    provider = PROJECT_OPENAI_PROVIDER if uses_external_model else OFFICIAL_LOCAL_PROVIDER
    return request_id, selected_model, uses_external_model, provider


async def project_chat(client, payload, root):
    """목록에 있는 대화만 재개하고 실제 연결 모델이 요청과 일치할 때만 발신한다."""
    project = (await client.rpc(PROJECT_FOR_DIRECTORY, profile=DEFAULT_PROJECT_PROFILE, cwd=root))['project']
    if not project or project['primary_path'] != root or project['name'] != SLIME_PROJECT_NAME or project['archived']:
        raise ValueError('공식 Hermes의 ws_slime 프로젝트 등록을 확인하세요.')
    action = payload.get('action')
    session_identifier = payload.get('session_id', '')
    if action in PROJECT_WRITE_ACTIONS:
        request_id, selected_model, uses_external_model, provider = _validated_model_request(action, payload)
    if action == PROJECT_SEND_ACTION:
        text = payload.get('text')
        if not isinstance(text, str) or not text.strip() or len(text) > 8000:
            raise ValueError('메시지를 1~8000자로 입력하세요.')
    elif action not in PROJECT_CHAT_ACTIONS:
        raise ValueError('지원하지 않는 프로젝트 대화 요청입니다.')

    if action == PROJECT_SEND_ACTION and session_identifier == '':
        session_snapshot = await client.rpc(CREATE_PROJECT_SESSION, source=PROJECT_GUI_SOURCE, profile=DEFAULT_PROJECT_PROFILE, cwd=root,
                                project_id=project['id'], request_id=request_id,
                                model=selected_model, provider=provider)
        session_identifier = session_snapshot['stored_session_id']
    else:
        tree = await client.rpc(LIST_PROJECT_SESSIONS, profile=DEFAULT_PROJECT_PROFILE, project_id=project['id'])
        rows = _visible_project_sessions(tree['project'])
        if action == PROJECT_LIST_ACTION:
            return {'sessions': [{'id': session['id'], 'title': session.get('title') or (session.get('preview') or '')[:64] or '새 대화',
                                  'model': session.get('model')} for session in
                                 sorted(rows.values(), key=lambda session: session.get('last_active') or 0, reverse=True)]}
        if not isinstance(session_identifier, str) or session_identifier not in rows:
            raise ValueError('ws_slime 목록에서 대화를 다시 선택하세요.')
        session_snapshot = await client.rpc(RESUME_PROJECT_SESSION, profile=DEFAULT_PROJECT_PROFILE, session_id=session_identifier)

    if action in PROJECT_WRITE_ACTIONS and _project_session_busy(session_snapshot):
        raise ValueError('진행 중인 응답이 끝난 후 다시 시도하세요.')
    if action == PROJECT_MODEL_ACTION:
        revision, generation = session_snapshot.get('revision'), session_snapshot.get('execution_generation')
        if (type(revision) is not int or type(generation) is not int
                or payload.get('revision') != revision or payload.get('generation') != generation):
            raise ValueError('대화가 변경되었습니다. 새로고침 후 모델을 다시 선택하세요.')
        # 로컬 복귀 시 공식 기본 프로필의 주소와 인증 설정까지 함께 복구한다.
        model_change_payload = {'model': selected_model, 'provider': provider} if uses_external_model else {'model': RESET_MODEL_SELECTION}
        if 'confirm' in payload:
            if not isinstance(payload['confirm'], str) or not re.fullmatch('[a-f0-9]{64}', payload['confirm']):
                raise ValueError('모델 변경 확인 정보가 올바르지 않습니다.')
            model_change_payload['confirm'] = payload['confirm']
        try:
            result = await client.rpc(MUTATE_PROJECT_SESSION, session_id=session_identifier, operation=MODEL_MUTATION_OPERATION,
                                      request_id=request_id, expected_revision=revision,
                                      expected_generation=generation, payload=model_change_payload)
        except ValueError as exc:
            raise ValueError('모델 변경에 실패했습니다. 공식 프로필 설정과 대화 상태를 확인하세요.') from exc
        if result.get('status') == MODEL_CONFIRMATION_REQUIRED:
            return {'confirm': result['confirm'], 'message': result['confirm_message']}
        session_snapshot = await client.rpc(RESUME_PROJECT_SESSION, profile=DEFAULT_PROJECT_PROFILE, session_id=session_identifier)

    session_info = session_snapshot['info']
    local = session_info.get('model') in MODELS and session_info.get('provider') == OFFICIAL_LOCAL_PROVIDER
    openai = session_info.get('model') == OPENAI_MODEL and session_info.get('provider') == PROJECT_OPENAI_PROVIDER
    if action in PROJECT_WRITE_ACTIONS and not (openai if uses_external_model else local):
        raise ValueError('선택한 모델과 공식 대화의 모델이 다릅니다. 새로고침 후 설정을 확인하세요.')
    if action == PROJECT_SEND_ACTION:
        await client.rpc(SUBMIT_PROJECT_PROMPT, session_id=session_identifier, text=text, submission_id=request_id)
        return {'id': session_identifier}
    messages = [{'role': message['role'], 'text': message['content']} for message in session_snapshot['messages']
                if message.get('role') in (USER_MESSAGE_ROLE, ASSISTANT_MESSAGE_ROLE) and isinstance(message.get('content'), str) and message['content']]
    return {'id': session_identifier, 'model': session_info.get('model'), 'local': local, 'openai': openai,
            'revision': session_snapshot.get('revision'), 'generation': session_snapshot.get('execution_generation'),
            'busy': _project_session_busy(session_snapshot), 'messages': messages}


def _run(source, packages, root, payload):
    # SLIME과 Hermes가 모두 gateway 패키지를 사용하므로 import 경로를 분리한다.
    import sys
    import asyncio
    from pathlib import Path
    sys.path.extend([packages])
    sys.path.insert(0, source)
    # 별도 인터프리터가 프로젝트 모듈을 가져오기 전에 검색 경로부터 구성한다.
    workflow_repository_name = 'slime-workflow'
    sys.path.append(str(Path(root) / workflow_repository_name))
    from hermes_cli.gateway_runtime import discover_gateway_endpoint
    from hermes_cli.gateway_client import connect_gateway
    from workflow.domains.hermes_agent.project_chat import project_chat
    from workflow.domains.hermes_agent.official_gateway_connection import GATEWAY_DISCOVERY_READY
    from workflow.domains.hermes_agent.runtime_integrity import OFFICIAL_RUNTIME_HOME

    async def run():
        gateway_discovery_result = discover_gateway_endpoint(Path.home() / OFFICIAL_RUNTIME_HOME)
        if gateway_discovery_result.state != GATEWAY_DISCOVERY_READY:
            return {'error': '공식 Hermes 게이트웨이를 시작하세요.'}
        async with connect_gateway(endpoint=gateway_discovery_result.endpoint) as client:
            try:
                return await project_chat(client, payload, root)
            except ValueError as exc:
                return {'error': str(exc)}
    return asyncio.run(run())


def execute_project_chat(payload):
    from concurrent import interpreters
    from workflow.domains.hermes_agent.runtime_integrity import chat_runtime_mounts
    if not isinstance(payload, dict) or set(payload) - {
            'action', 'session_id', 'text', 'request_id', 'model', 'allow_openai',
            'revision', 'generation', 'confirm'}:
        raise ValueError('프로젝트 대화 입력을 확인하세요.')
    mounts = chat_runtime_mounts()
    if len(mounts) < 6 or mounts[5] != SANDBOX_ENVIRONMENT_PATH:
        raise ValueError('공식 Hermes 실행 환경이 필요합니다.')
    packages = Path(mounts[4]) / GATEWAY_PACKAGES_DIRECTORY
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
