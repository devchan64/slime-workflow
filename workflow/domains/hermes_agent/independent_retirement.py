"""고정 Hermes의 서버 측 종료 준비와 소유 프로세스 종료 요청을 관리한다."""
import hashlib
import os
import select
import http.client
import json
import signal
import socket

from workflow.domains.hermes_agent.independent_process import open_owned_hermes_process
from workflow.domains.hermes_agent.independent_admission import AdmissionConflict


def _identity_digest(record):
    keys = ('worker_pgid', 'worker_start_token', 'worker_process_token', 'boot_id', 'pid_namespace')
    if not isinstance(record, dict) or any(key not in record for key in keys):
        raise ValueError('Hermes 프로세스 식별 정보 오류')
    return hashlib.sha256(json.dumps({key: record[key] for key in keys}, sort_keys=True,
                                     separators=(',', ':'), allow_nan=False).encode()).hexdigest()


class LocalRetirementHTTP:
    """인증 토큰을 헤더에 담아 고정 루프백의 제한된 경로만 호출한다."""
    def __init__(self, port, token, timeout=10):
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError('Hermes 포트 형식 오류')
        if (not isinstance(token, str) or not token or len(token) > 4096
                or not token.isascii() or any(ord(c) < 33 or ord(c) > 126 for c in token)):
            raise ValueError('Hermes 인증 토큰 형식 오류')
        if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or not 0 < timeout <= 60:
            raise ValueError('Hermes HTTP 시간 제한 오류')
        self._port, self._token, self._timeout = port, token, timeout

    def __call__(self, method, path, body):
        valid_identity = method == 'GET' and path in ('/api/host/identity', '/api/slime/readonly-ready') and body is None
        valid_retirement = (method == 'POST' and path == '/api/health/retirement' and isinstance(body, dict)
                            and ((body == {'action': 'prepare'}) or
                                 (set(body) == {'action', 'token'} and body.get('action') == 'commit'
                                  and isinstance(body.get('token'), str) and 1 <= len(body['token']) <= 256)))
        if not (valid_identity or valid_retirement):
            raise ValueError('허용되지 않은 Hermes HTTP 요청')
        connection = self._connect()
        try:
            data = None if body is None else json.dumps(body, separators=(',', ':')).encode()
            headers = {'X-Hermes-Session-Token': self._token, 'Accept': 'application/json'}
            if data is not None:
                headers['Content-Type'] = 'application/json'
            connection.request(method, path, body=data, headers=headers)
            response = connection.getresponse()
            raw = response.read(65537)
            if response.status != 200 or len(raw) > 65536:
                raise ValueError('Hermes HTTP 응답 오류')
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise ValueError('Hermes HTTP 응답 형식 오류')
            return result
        except Exception:
            # 토큰이나 서버 응답이 예외·로그로 유출되지 않도록 원문을 전파하지 않는다.
            raise RuntimeError('Hermes 서버 응답을 확인할 수 없습니다.') from None
        finally:
            connection.close()

    def _connect(self):
        return http.client.HTTPConnection('127.0.0.1', self._port, timeout=self._timeout)


class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, path, timeout):
        super().__init__('127.0.0.1', timeout=timeout)
        self._path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            self.sock.settimeout(self.timeout)
            self.sock.connect(str(self._path))
        except BaseException:
            self.sock.close()
            self.sock = None
            raise


class UnixRetirementHTTP(LocalRetirementHTTP):
    """제한된 종료 API를 소유자 전용 Unix 소켓으로 전달한다.

    상위 조상 경로와 서버 프로세스 신원은 호출자가 보장해야 한다.
    소켓 경로 검사는 교체 경합이나 중계 대상의 신원을 보증하지 않는다.
    """
    def __init__(self, path, token, timeout=10):
        from workflow.domains.hermes_agent.independent_rpc import validate_private_unix_socket
        self._path = validate_private_unix_socket(path)
        super().__init__(1, token, timeout)

    def _connect(self):
        from workflow.domains.hermes_agent.independent_rpc import validate_private_unix_socket
        validate_private_unix_socket(self._path)
        return _UnixHTTPConnection(self._path, self._timeout)


def prepare_and_commit_retirement(admission, drain_id, process_record, http_call, *, sandbox_identity=None):
    """SLIME 접수 차단과 서버의 prepare·commit을 결합한다.

    http_call은 인증된 지정 로컬 서버에만 연결하는 (method, path, body) 호출이다.
    호출 결과가 유실되면 자동 재시도하지 않는다. 반환값은 프로세스 종료 허가가
    아니며 프로세스 신원 재검증 및 하위 프로세스 정리는 별도로 필요하다.
    """
    if not callable(http_call):
        raise ValueError('Hermes 서버 전송이 필요합니다.')
    if sandbox_identity is not None:
        from workflow.domains.hermes_agent.independent_handoff_verify import SandboxServerIdentity
        if not isinstance(sandbox_identity, SandboxServerIdentity):
            raise ValueError('격리 서버 신원 증거가 필요합니다.')
    sandbox_binding = sandbox_identity.binding() if sandbox_identity is not None else None
    state = admission.begin_drain(drain_id)
    if not state['idle']:
        return {'state': 'waiting', 'unresolved': state['unresolved']}
    db = admission.db
    with db:
        db.execute('BEGIN IMMEDIATE')
        # begin_drain의 스냅샷을 반환받은 뒤 다른 호출자가 접수를 다시
        # 열었을 수 있다. 종료 기록 생성과 같은 잠금에서 다시 확인한다.
        gate = db.execute('SELECT mode, drain_id FROM independent_gate WHERE singleton=1').fetchone()
        unresolved = db.execute("SELECT count(*) FROM independent_admission WHERE state != 'terminal'").fetchone()[0]
        if gate != ('draining', drain_id) or unresolved:
            raise AdmissionConflict('종료 준비 전에 접수 대기 상태가 변경되었습니다.')
        db.execute('CREATE TABLE IF NOT EXISTS independent_retirement (drain_id TEXT PRIMARY KEY, pid INTEGER NOT NULL, state TEXT NOT NULL, token TEXT, identity_sha256 TEXT)')
        columns = {row[1] for row in db.execute('PRAGMA table_info(independent_retirement)')}
        if 'identity_sha256' not in columns:
            db.execute('ALTER TABLE independent_retirement ADD COLUMN identity_sha256 TEXT')
        if 'server_identity_sha256' not in columns:
            db.execute('ALTER TABLE independent_retirement ADD COLUMN server_identity_sha256 TEXT')
        digest = _identity_digest(process_record)
        previous = db.execute('SELECT state, identity_sha256, server_identity_sha256 FROM independent_retirement WHERE drain_id=?', (drain_id,)).fetchone()
        if previous:
            if previous[1] != digest or previous[2] != sandbox_binding:
                raise ValueError('종료 준비에 기록된 프로세스 신원이 다르거나 확인되지 않습니다.')
            return {'state': previous[0], 'duplicate': True}
        pid = process_record.get('worker_pgid') if isinstance(process_record, dict) else None
        if type(pid) is not int or pid <= 1:
            raise ValueError('Hermes 프로세스 식별 정보 오류')
        db.execute('INSERT INTO independent_retirement (drain_id, pid, state, token, identity_sha256, server_identity_sha256) VALUES (?, ?, ?, NULL, ?, ?)', (drain_id, pid, 'started', digest, sandbox_binding))
    descriptor = open_owned_hermes_process(process_record)
    if descriptor is None:
        _set_state(db, drain_id, 'unconfirmed')
        return {'state': 'unconfirmed', 'reason': 'process_identity'}
    try:
        identity = http_call('GET', '/api/host/identity', None)
        matches_identity = (sandbox_identity.matches(identity, pid) if sandbox_identity is not None else
                            isinstance(identity, dict) and identity.get('ok') is True
                            and type(identity.get('pid')) is int and identity.get('pid') == pid
                            and identity.get('role') == 'serve' and identity.get('servesSpa') is False)
        if not matches_identity or select.select([descriptor], [], [], 0)[0]:
            _set_state(db, drain_id, 'unconfirmed')
            return {'state': 'unconfirmed', 'reason': 'server_identity'}
        prepared = http_call('POST', '/api/health/retirement', {'action': 'prepare'})
        if isinstance(prepared, dict) and prepared.get('ok') is False and prepared.get('idle') is False:
            _set_state(db, drain_id, 'refused')
            return {'state': 'refused', 'reason': 'server_busy'}
        token = prepared.get('token') if isinstance(prepared, dict) else None
        if (not isinstance(prepared, dict) or prepared.get('ok') is not True
                or prepared.get('idle') is not True or not isinstance(token, str) or not 1 <= len(token) <= 256):
            _set_state(db, drain_id, 'unconfirmed')
            return {'state': 'unconfirmed', 'reason': 'prepare_response'}
        with db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("UPDATE independent_retirement SET state='committing', token=? WHERE drain_id=? AND state='started'", (token, drain_id))
        if select.select([descriptor], [], [], 0)[0] or (sandbox_identity is not None and not sandbox_identity.alive()):
            _set_state(db, drain_id, 'unconfirmed')
            return {'state': 'unconfirmed', 'reason': 'process_exited'}
        committed = http_call('POST', '/api/health/retirement', {'action': 'commit', 'token': token})
        if not isinstance(committed, dict) or committed.get('ok') is not True:
            _set_state(db, drain_id, 'unconfirmed')
            return {'state': 'unconfirmed', 'reason': 'commit_response'}
        if select.select([descriptor], [], [], 0)[0] or (sandbox_identity is not None and not sandbox_identity.alive()):
            _set_state(db, drain_id, 'unconfirmed')
            return {'state': 'unconfirmed', 'reason': 'process_exited'}
        _set_state(db, drain_id, 'committed')
        return {'state': 'committed', 'duplicate': False}
    except Exception:
        _set_state(db, drain_id, 'unconfirmed')
        return {'state': 'unconfirmed', 'reason': 'transport_or_probe'}
    finally:
        os.close(descriptor)


def _set_state(db, drain_id, state):
    with db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('UPDATE independent_retirement SET state=? WHERE drain_id=?', (state, drain_id))


def request_owned_stop(admission, drain_id, process_record, *, timeout=5, sandbox_identity=None):
    """commit된 동일 대상에 한 번 SIGTERM을 보낸다. 하위 작업 종료는 별도 확인한다."""
    admission._drain_id(drain_id)
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or not 0 < timeout <= 30:
        raise ValueError('Hermes 종료 대기 시간 오류')
    digest = _identity_digest(process_record)
    db = admission.db
    descriptor = open_owned_hermes_process(process_record)
    if descriptor is None:
        return {'state': 'unconfirmed', 'reason': 'process_identity'}
    server_descriptor = None
    try:
        if sandbox_identity is not None:
            from workflow.domains.hermes_agent.independent_handoff_verify import SandboxServerIdentity
            if not isinstance(sandbox_identity, SandboxServerIdentity):
                raise ValueError('격리 서버 신원 증거가 필요합니다.')
            try:
                server_descriptor = sandbox_identity.open_server_pidfd(process_record['worker_pgid'])
            except (OSError, ValueError):
                return {'state': 'unconfirmed', 'reason': 'server_identity'}
        with db:
            db.execute('BEGIN IMMEDIATE')
            gate = db.execute('SELECT mode, drain_id FROM independent_gate WHERE singleton=1').fetchone()
            unresolved = db.execute("SELECT count(*) FROM independent_admission WHERE state != 'terminal'").fetchone()[0]
            row = db.execute('SELECT pid, state, identity_sha256, server_identity_sha256 FROM independent_retirement WHERE drain_id=?', (drain_id,)).fetchone()
            sandbox_binding = sandbox_identity.binding() if sandbox_identity is not None else None
            if (gate != ('draining', drain_id) or unresolved or row is None or row[1] != 'committed'
                    or row[0] != process_record.get('worker_pgid') or row[2] != digest or row[3] != sandbox_binding):
                raise ValueError('확인된 종료 준비 또는 대기 상태가 없습니다.')
            db.execute("UPDATE independent_retirement SET state='stop_requested' WHERE drain_id=?", (drain_id,))
        try:
            target = server_descriptor if server_descriptor is not None else descriptor
            signal.pidfd_send_signal(target, signal.SIGTERM)
            if not select.select([target], [], [], timeout)[0]:
                return {'state': 'stop_requested', 'reason': 'server_still_running' if server_descriptor is not None else 'leader_still_running'}
            _set_state(db, drain_id, 'cleanup_unverified')
            return {'state': 'cleanup_unverified', 'reason': 'server_exited' if server_descriptor is not None else 'leader_exited'}
        except (OSError, AttributeError):
            _set_state(db, drain_id, 'unconfirmed')
            return {'state': 'unconfirmed', 'reason': 'stop_or_wait'}
    finally:
        if server_descriptor is not None:
            os.close(server_descriptor)
        os.close(descriptor)
