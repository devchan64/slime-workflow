"""Local review commands. Only fixed loopback services receive credentials."""
import base64
import hashlib
import http.client
import json
import secrets
import threading
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit, parse_qs
from uuid import uuid4

from . import contracts as review_command_contracts
from .contracts import REVIEW_COMMAND_FIELDS as FIELDS, REVIEW_BATTLE_PRESETS as PRESETS, validate

ROOT = Path(__file__).resolve().parents[3]
LOCK = threading.Lock()
REVIEW_HISTORY_PATH = Path('.local/game-admin/history.jsonl')

GAME_API_PREFIX = '/v1/'
REVIEW_STATE_PATH = 'developer/review-state'
REVIEW_SESSION_PATH = 'developer/review-session'
CURRENT_GAME_STATE_PATH = 'game/state'
BATTLE_COMMAND_PATH = 'game/battle/commands'
STORY_REPLAY_PATH = 'developer/story-replay'
ENTER_WORLD_PATH = 'world/enter'
RESTORE_HEALTH_PATH = 'developer/restore-health'
MOVE_MAP_PATH = 'developer/map-move'
RESTORE_MAP_PATH = 'developer/map-restore'
RETURN_MAP = 'returnMap'
SET_HEALTH_PATH = 'developer/health'
SESSION_LOGOUT_PATH = 'auth/logout'
STORY_SEEK_ACTION = 'SEEK'
STORY_RESTORE_ACTION = 'RESTORE'
BATTLE_SURRENDER_ACTION = 'SURRENDER'
PLAYER_LOBBY_MODE = 'LOBBY'
REVIEW_PRESET_MAP = 'meadow'
SURRENDER_ALLOWED_STATES = ('PREPARING', 'ACTIVE')


def request_local(port, path, body=None, *, token=None, form=False, timeout=12):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=timeout)
    headers = {'X-Slime-Protocol':'2'}
    if form:
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
        body = urlencode(body)
        if path.startswith('/login?'):
            headers['Origin'] = 'http://127.0.0.1:18765'
    elif body is not None:
        headers['Content-Type'] = 'application/json'
        body = json.dumps(body).encode()
    if token:
        headers['Authorization'] = 'Bearer ' + token
    try:
        conn.request('GET' if body is None else 'POST', path, body, headers)
        response = conn.getresponse()
        if form and path.startswith('/login?'):
            if response.status != 302:
                raise ValueError('검수 로그인 거절')
            return response.getheader('Location', '')
        if response.status == 204 and path == '/v1/auth/logout':
            response.read()
            return {}
        raw = response.read()
        try:
            data = json.loads(raw)
        except (ValueError, UnicodeError):
            raise ValueError(f'개발 서비스 응답 오류 HTTP {response.status}') from None
        if not isinstance(data, dict) or response.status != 200:
            code = data.get('code', '') if isinstance(data, dict) else ''
            raise ValueError(f'개발 서비스 HTTP {response.status} {code}')
        return data
    except http.client.HTTPException:
        raise ValueError('개발 서비스 연결 중단') from None
    finally:
        conn.close()


def login(account):
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
    state = secrets.token_urlsafe(24)
    client = dict(client_id='slime-local-game', redirect_uri='http://127.0.0.1:8765/auth/callback')
    query = urlencode(dict(client, state=state, response_type='code', code_challenge_method='S256',
                           code_challenge=challenge))
    target = request_local(18765, '/login?' + query, {'username':account}, form=True)
    params = parse_qs(urlsplit(target).query)
    if target.partition('?')[0] != client['redirect_uri'] or params.get('state') != [state] or len(params.get('code', [])) != 1:
        raise ValueError('검수 인증 응답 불일치')
    return request_local(18765, '/oauth2/token', dict(client, grant_type='authorization_code',
                code=params['code'][0], code_verifier=verifier), form=True)['access_token']


def _validate_player_change(review_command_name: str, review_command_payload: dict, current_review_state: dict) -> None:
    """접속 중인 플레이어를 보호하기 위해 변경 세션을 열기 전에 검사한다."""
    if current_review_state['active']:
        raise ValueError('이미 접속 중입니다. 기존 플레이를 종료한 뒤 설정하세요.')
    if current_review_state['party'] or current_review_state['reserved']:
        raise ValueError('파티 또는 조우 준비 중에는 설정할 수 없습니다.')
    if review_command_name == review_command_contracts.REVIEW_FLEE_COMMAND:
        if (current_review_state['battle'] or {}).get('id') != review_command_payload['battleId']:
            raise ValueError('도주 대상 전투가 다릅니다.')
    elif current_review_state['battle']:
        raise ValueError('진행 중인 전투를 먼저 확인하세요.')
    if review_command_name == review_command_contracts.REVIEW_RESTORE_COMMAND and not current_review_state['replayActive']:
        raise ValueError('복구할 검수 기록이 없습니다.')
    if current_review_state.get(RETURN_MAP):
        if review_command_name in (review_command_contracts.REVIEW_PRESET_COMMAND,
                                   review_command_contracts.REVIEW_STORY_COMMAND,
                                   review_command_contracts.REVIEW_RESTORE_COMMAND):
            raise ValueError('지역 검수를 종료한 뒤 장면을 변경하세요.')
    elif review_command_name == review_command_contracts.REVIEW_MAP_RESTORE_COMMAND:
        raise ValueError('복귀할 지역 검수가 없습니다.')


def player_command(command: str, args: dict, audit: dict) -> dict:
    """조회는 검수 티켓만 사용한다. 변경은 임시 게임 세션에서 수행하고 종료 후 티켓으로 다시 조회한다."""
    account = args['account']
    ticket = login(account)
    token = ticket
    def api(path, body=None):
        return request_local(18080, GAME_API_PREFIX + path, body, token=token)

    before = api(REVIEW_STATE_PATH)
    if before['account'] != account:
        raise ValueError('검수 계정 불일치')
    audit['before'] = before
    if command == review_command_contracts.REVIEW_STATUS_COMMAND:
        return before
    _validate_player_change(command, args, before)
    session = api(REVIEW_SESSION_PATH, {})
    token = session.get('access_token', ticket)
    try:
        if session['user_id'] != account:
            raise ValueError('검수 세션 불일치')
        current = api(CURRENT_GAME_STATE_PATH)

        def post(path, **payload):
            """각 단계가 돌려준 버전을 다음 요청에 사용한다. 실패 시 감사 기록에 미완료 단계가 남는다."""
            nonlocal current
            target = current['battle'] if path == BATTLE_COMMAND_PATH else current['me']
            request_id = str(uuid4())
            entry = dict(path=path, requestId=request_id, version=target['version'])
            audit.setdefault('requests', []).append(entry)
            current = api(path, dict(payload, requestId=request_id, expectedVersion=target['version']))['state']
            entry['completed'] = True

        def seek(scene, step):
            post(STORY_REPLAY_PATH, action=STORY_SEEK_ACTION, sceneId=scene, beatIndex=step-1)

        if command == review_command_contracts.REVIEW_FLEE_COMMAND:
            battle = current.get('battle')
            if not battle or battle['id'] != args['battleId'] or battle['status'] not in SURRENDER_ALLOWED_STATES:
                raise ValueError('도주할 수 있는 전투가 아닙니다.')
            post(BATTLE_COMMAND_PATH, action=dict(type=BATTLE_SURRENDER_ACTION, battleId=battle['id'], turnId=battle['turnId']))
        else:
            if current['me']['mode'] == PLAYER_LOBBY_MODE:
                post(ENTER_WORLD_PATH)
            if command == review_command_contracts.REVIEW_PRESET_COMMAND:
                if current['me']['hp'] != current['me']['maxHp']:
                    post(RESTORE_HEALTH_PATH)
                if current['map']['id'] != REVIEW_PRESET_MAP:
                    post(MOVE_MAP_PATH, mapId=REVIEW_PRESET_MAP)
                seek(*PRESETS[args['preset']])
            elif command == review_command_contracts.REVIEW_STORY_COMMAND:
                seek(args['sceneId'], args['step'])
            elif command == review_command_contracts.REVIEW_RESTORE_COMMAND:
                post(STORY_REPLAY_PATH, action=STORY_RESTORE_ACTION)
            elif command == review_command_contracts.REVIEW_MAP_COMMAND:
                post(MOVE_MAP_PATH, mapId=args['mapId'])
            elif command == review_command_contracts.REVIEW_MAP_RESTORE_COMMAND:
                post(RESTORE_MAP_PATH)
            elif command == review_command_contracts.REVIEW_HEAL_COMMAND:
                post(RESTORE_HEALTH_PATH)
            elif command == review_command_contracts.REVIEW_HEALTH_COMMAND:
                post(SET_HEALTH_PATH, hp=args['hp'])
    finally:
        api(SESSION_LOGOUT_PATH, {})
    token = ticket
    return api(REVIEW_STATE_PATH)


def _record_review_execution(command: str, args: dict) -> dict:
    """실행 전에 접수를 남기고, 성공과 실패 모두 같은 ID로 종료 기록을 추가한다."""
    from .restart import restart

    review_history_file = ROOT / REVIEW_HISTORY_PATH
    review_history_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    review_audit_record = dict(id=str(uuid4()), started=time.time(), command=command, payload=args)
    with review_history_file.open('a', encoding='utf8') as review_history_stream:
        def append_review_record():
            review_history_stream.write(json.dumps(review_audit_record, ensure_ascii=False) + '\n')
            review_history_stream.flush()

        append_review_record()
        try:
            if command == review_command_contracts.REVIEW_RESTART_COMMAND:
                review_audit_record['after'] = restart(review_audit_record['id'])
            else:
                review_audit_record['after'] = player_command(command, args, review_audit_record)
            return review_audit_record
        except (OSError, ValueError, KeyError, TypeError) as review_execution_error:
            review_audit_record['error'] = str(review_execution_error)
            raise ValueError(f"{review_audit_record['id']} · {review_execution_error}") from None
        finally:
            review_audit_record['finished'] = time.time()
            append_review_record()


def execute(command: str, args: dict) -> dict:
    """서비스 준비 상태만 잠금 없이 조회한다. 계정 조회도 다른 검수 명령과 동시에 실행하지 않는다."""
    validate(command, args)
    if command == review_command_contracts.REVIEW_READY_COMMAND:
        from .restart import ready
        return ready()

    if not LOCK.acquire(blocking=False):
        raise ValueError('다른 게임 검수 명령 처리 중입니다.')
    try:
        return _record_review_execution(command, args)
    finally:
        LOCK.release()


def handle_request(handler):
    from workflow.common.management_transport import send_management_json_response
    result = execute(handler.path.rsplit('/', 1)[-1], handler.management_command_payload)
    return send_management_json_response(handler, 200, result)
