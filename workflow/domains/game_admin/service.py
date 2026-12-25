"""Local review commands. Only fixed loopback services receive credentials."""
import base64
import hashlib
import http.client
import json
import re
import secrets
import threading
import time
from pathlib import Path
from urllib.parse import urlencode, urlsplit, parse_qs
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[3]
FIELDS = {
    'review-status': (), 'review-heal': (), 'review-health': ('hp',),
    'review-map': ('mapId',), 'review-story': ('sceneId', 'step'),
    'review-restore': (), 'review-flee': ('battleId',), 'review-preset': ('preset',),
    'review-ready': (), 'review-restart': ('confirm',),
}
PRESETS = {'guard': ('CS-GARAM-SC0009', 9), 'pursuit': ('CS-GARAM-SC0011', 3)}
LOCK = threading.Lock()


def validate(command, args):
    if command not in FIELDS or not isinstance(args, dict):
        raise ValueError('검수 명령 형식 오류')
    fields = set(FIELDS[command])
    if command not in ('review-ready', 'review-restart'):
        fields.add('account')
    if fields != set(args):
        raise ValueError('필수 입력만 지정하세요: ' + ', '.join(sorted(fields)))
    for key, pattern in {'account':r'test0[0-9]', 'mapId':r'[a-z0-9][a-z0-9_-]{0,119}',
                         'sceneId':r'CS-GARAM-SC[0-9]{4}', 'battleId':r'[A-Za-z0-9:_-]{1,80}'}.items():
        if key in args and (not isinstance(args[key], str) or not re.fullmatch(pattern, args[key])):
            raise ValueError('검수 입력 오류: ' + key)
    for key, minimum in (('step', 1), ('hp', 0)):
        if key in args and (type(args[key]) is not int or not minimum <= args[key] <= 1000000):
            raise ValueError('검수 정수 범위 오류: ' + key)
    if 'preset' in args and args['preset'] not in tuple(PRESETS):
        raise ValueError('guard 또는 pursuit를 지정하세요.')
    if 'confirm' in args and args['confirm'] != 'restart-local-game':
        raise ValueError('로컬 게임 재기동 확인이 필요합니다.')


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


def player_command(command, args, audit):
    account = args['account']
    ticket = login(account)
    token = ticket
    def api(path, body=None):
        return request_local(18080, '/v1/' + path, body, token=token)

    before = api('developer/review-state')
    if before['account'] != account:
        raise ValueError('검수 계정 불일치')
    audit['before'] = before
    if command == 'review-status':
        return before
    if before['active']:
        raise ValueError('이미 접속 중입니다. 기존 플레이를 종료한 뒤 설정하세요.')
    if before['party'] or before['reserved']:
        raise ValueError('파티 또는 조우 준비 중에는 설정할 수 없습니다.')
    if command == 'review-flee':
        if (before['battle'] or {}).get('id') != args['battleId']:
            raise ValueError('도주 대상 전투가 다릅니다.')
    elif before['battle']:
        raise ValueError('진행 중인 전투를 먼저 확인하세요.')
    if command == 'review-restore' and not before['replayActive']:
        raise ValueError('복구할 검수 기록이 없습니다.')
    session = api('developer/review-session', {})
    token = session.get('access_token', ticket)
    try:
        if session['user_id'] != account:
            raise ValueError('검수 세션 불일치')
        current = api('game/state')
        def post(path, **payload):
            nonlocal current
            target = current['battle'] if path == 'game/battle/commands' else current['me']
            request_id = str(uuid4())
            entry = dict(path=path, requestId=request_id, version=target['version'])
            audit.setdefault('requests', []).append(entry)
            current = api(path, dict(payload, requestId=request_id, expectedVersion=target['version']))['state']
            entry['completed'] = True

        def seek(scene, step):
            post('developer/story-replay', action='SEEK', sceneId=scene, beatIndex=step-1)

        if command == 'review-flee':
            battle = current.get('battle')
            if not battle or battle['id'] != args['battleId'] or battle['status'] not in ('PREPARING', 'ACTIVE'):
                raise ValueError('도주할 수 있는 전투가 아닙니다.')
            post('game/battle/commands', action=dict(type='SURRENDER', battleId=battle['id'], turnId=battle['turnId']))
        else:
            if current['me']['mode'] == 'LOBBY':
                post('world/enter')
            if command == 'review-preset':
                if current['me']['hp'] != current['me']['maxHp']:
                    post('developer/restore-health')
                if current['map']['id'] != 'meadow':
                    post('developer/map-move', mapId='meadow')
                seek(*PRESETS[args['preset']])
            elif command == 'review-story':
                seek(args['sceneId'], args['step'])
            elif command == 'review-restore':
                post('developer/story-replay', action='RESTORE')
            elif command == 'review-map':
                post('developer/map-move', mapId=args['mapId'])
            elif command == 'review-heal':
                post('developer/restore-health')
            elif command == 'review-health':
                post('developer/health', hp=args['hp'])
    finally:
        api('auth/logout', {})
    token = ticket
    return api('developer/review-state')


def execute(command, args):
    validate(command, args)
    from .restart import ready, restart
    if command == 'review-ready':
        return ready()
    if not LOCK.acquire(blocking=False):
        raise ValueError('다른 게임 검수 명령 처리 중입니다.')
    try:
        directory = ROOT / '.local' / 'game-admin'
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        audit = dict(id=str(uuid4()), started=time.time(), command=command, payload=args)
        with (directory / 'history.jsonl').open('a', encoding='utf8') as log:
            def record():
                log.write(json.dumps(audit, ensure_ascii=False) + '\n')
                log.flush()
            record()
            try:
                result = restart(audit['id']) if command == 'review-restart' else player_command(command, args, audit)
                audit['after'] = result
                return audit
            except (OSError, ValueError, KeyError, TypeError) as error:
                audit['error'] = str(error)
                raise ValueError(f"{audit['id']} · {error}") from None
            finally:
                audit['finished'] = time.time()
                record()
    finally:
        LOCK.release()


def handle_request(handler):
    from workflow.common.management_transport import send_management_json_response
    result = execute(handler.path.rsplit('/', 1)[-1], handler.management_command_payload)
    return send_management_json_response(handler, 200, result)
