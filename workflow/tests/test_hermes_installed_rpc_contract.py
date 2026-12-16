"""설치된 고정 Hermes의 ASGI·RPC 계약 검사. 네트워크 포트와 모델은 사용하지 않는다."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


WORKSPACE = Path(__file__).resolve().parents[2]
RUNTIME = WORKSPACE / '.local/hermes-agent-runtime'


class InstalledHermesRPCContractTests(unittest.TestCase):
    def test_managed_overlay_can_override_disabled_auto_continue(self):
        python = RUNTIME / '.venv/bin/python'
        if not python.is_file():
            self.skipTest('고정 Hermes 실행 환경이 없습니다.')
        program = r'''
import hermes_yaml
from hermes_cli.config_effective import _effective
from unittest.mock import patch
import tui_gateway.server as gateway
config = _effective(hermes_yaml.safe_load('desktop: {auto_continue: {enabled: false}}'))
with patch.object(gateway, '_load_cfg', return_value=config):
    assert gateway._auto_continue_config()[0] is True
'''
        with tempfile.TemporaryDirectory(prefix='hermes-managed-contract-') as directory:
            managed = Path(directory) / 'managed'
            managed.mkdir()
            (managed / 'config.yaml').write_text('desktop: {auto_continue: {enabled: true}}\n')
            env = dict(os.environ, HOME=directory, HERMES_HOME=str(Path(directory) / 'hermes'),
                       HERMES_MANAGED_DIR=str(managed), PYTHONDONTWRITEBYTECODE='1')
            result = subprocess.run([str(python), '-c', program], cwd=RUNTIME, env=env,
                                    capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr[-2000:])

    def test_loopback_auth_ready_and_ping(self):
        python = RUNTIME / '.venv/bin/python'
        if not python.is_file():
            self.skipTest('고정 Hermes 실행 환경이 없습니다.')
        program = r'''
from unittest.mock import patch
from pathlib import Path
import os
import sqlite3
import sys
import threading
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
import hermes_cli.web_server as server
import tui_gateway.server as gateway
from hermes_cli.backend_retirement import RetirementFence
from hermes_cli.web_server_idle_exit import _session_work_in_flight
sys.path.insert(0, str(Path.cwd().parents[1]))
from workflow.domains.hermes_agent.independent_rpc import IndependentRPC
from workflow.domains.hermes_agent.independent_session import create_independent_session, submit_independent_prompt, interrupt_independent_prompt, reconnect_live_independent_session
from workflow.domains.hermes_agent.independent_events import IndependentEventReceiver, IndependentEventJournal, replay_owned_session
from workflow.domains.hermes_agent.session_store import HermesSessionStore
from workflow.domains.hermes_agent.independent_admission import IndependentAdmission
from workflow.domains.hermes_agent.independent_retirement import LocalRetirementHTTP, prepare_and_commit_retirement
from workflow.domains.hermes_agent.independent_history import record_verified_answer
from workflow.domains.hermes_agent.independent_session_attach import install_live_session_attach
from tui_gateway.event_replay import replay_epoch
install_live_session_attach(gateway, replay_epoch)

class AliveThread:
    def is_alive(self):
        return True

# 서버가 표시하는 idle은 실행 스레드가 끝났다는 증거가 아니다.
with patch.object(gateway, '_session_pending_kind', return_value=None):
    assert gateway._session_live_status('12345678', {'running': False, '_run_thread': AliveThread()}) == 'idle'
assert _session_work_in_flight({'running': False, '_run_thread': AliveThread()}) is True

class SocketBridge:
    def __init__(self, socket):
        self.socket = socket
    def recv(self):
        return self.socket.receive_text()
    def send(self, value):
        self.socket.send_text(value)
    def close(self):
        self.socket.close()

with patch.object(gateway, '_schedule_agent_build'), patch.object(gateway, '_schedule_session_cap_enforcement'):
    with TestClient(server.app, base_url='http://127.0.0.1:9119') as client:
        assert client.get('/api/host/identity').status_code == 401
        assert client.get('/api/host/identity', headers={'X-Hermes-Session-Token': 'wrong-token'}).status_code == 401
        for path in ('/api/ws', '/api/ws?token=wrong-token'):
            try:
                with client.websocket_connect(path) as denied:
                    denied.receive_json()
            except WebSocketDisconnect as exc:
                assert exc.code == 4401, exc.code
            else:
                raise AssertionError('unauthenticated websocket accepted')
        with client.websocket_connect('/api/ws?token=contract-token-only') as ws:
            ready = ws.receive_json()
            assert ready['params']['type'] == 'gateway.ready', ready
            epoch = ready['params']['payload']['replay_epoch']
            assert len(epoch) == 32
            ws.send_json({'jsonrpc': '2.0', 'id': 'ping-contract', 'method': 'gateway.ping', 'params': {}})
            for _ in range(50):
                frame = ws.receive_json()
                if frame.get('id') == 'ping-contract':
                    assert frame.get('result') == {'ok': True}, frame
                    break
            else:
                raise AssertionError('ping response not received')
            ws.send_json({'jsonrpc': '2.0', 'id': 'create-contract', 'method': 'session.create',
                          'params': {'idempotency_key': 'slime-contract', 'source': 'tool'}})
            for _ in range(50):
                frame = ws.receive_json()
                if frame.get('id') == 'create-contract':
                    import re
                    result = frame.get('result', {})
                    assert re.fullmatch(r'[a-f0-9]{8}', result.get('session_id', '')), frame
                    assert re.fullmatch(r'\d{8}_\d{6}_[a-f0-9]{6}', result.get('stored_session_id', '')), frame
                    break
            else:
                raise AssertionError('create response not received')
        with client.websocket_connect('/api/ws?token=contract-token-only') as ws:
            ready = ws.receive_json()
            assert ready['params']['payload']['replay_epoch'] == epoch
            params = {'session_id': result['session_id'], 'stored_session_id': result['stored_session_id'], 'epoch': epoch}
            for request_id, candidate, should_work in (
                    ('wrong-key', {**params, 'stored_session_id': '20000101_000000_000000'}, False),
                    ('wrong-epoch', {**params, 'epoch': '0' * 32}, False),
                    ('valid', params, True)):
                ws.send_json({'jsonrpc': '2.0', 'id': request_id, 'method': 'slime.session.attach', 'params': candidate})
                for _ in range(50):
                    response = ws.receive_json()
                    if response.get('id') == request_id:
                        assert ('result' in response) == should_work, response
                        if should_work:
                            assert response['result'] == params, response
                        break
                else:
                    raise AssertionError('attach response not received')
        with client.websocket_connect('/api/ws?token=contract-token-only') as ws:
            events = []
            finished = threading.Event()
            db_path = Path(os.environ['HOME']) / 'slime-events.sqlite3'
            db = sqlite3.connect(db_path)
            admission = IndependentAdmission(db)
            store = HermesSessionStore(Path(os.environ['HOME']) / 'slime-sessions')
            def on_event(event):
                events.append(event)
                if event.get('params', {}).get('type') == 'message.complete':
                    finished.set()
            receiver = IndependentEventReceiver(lambda: sqlite3.connect(db_path), on_event, history_store=store)
            rpc = IndependentRPC(SocketBridge(ws), receiver, timeout=10)
            try:
                assert rpc.call('gateway.ping', {}) == {'ok': True}
                session = 'a' * 32
                store.create_session_record(session)
                binding = create_independent_session(store, session, 'request-123', rpc.call)
                assert binding['state'] == 'attached', binding
                assert store.read_session_record(session)['independent_hermes_binding']['stored_session_id'] == binding['stored_session_id']
                assert any(event.get('params', {}).get('type') == 'gateway.ready' for event in events)
                assert create_independent_session(store, session, 'request-123', rpc.call)['duplicate']
                def finish_turn(rid, sid, record, *args):
                    user_row_id = record['_submit_user_row']['_row_id']
                    gateway._emit('message.complete', sid, {'text': 'ok', 'status': 'complete',
                        'persisted_turn': {'complete': True, 'user_row_id': user_row_id,
                                           'final_assistant_row_id': user_row_id + 1,
                                           'row_ids': [user_row_id, user_row_id + 1]}})
                    record['running'] = False
                with patch.object(gateway, '_ensure_active_session_slot', return_value=None), \
                     patch.object(gateway, '_session_uses_compute_host', return_value=False), \
                     patch.object(gateway, '_restart_completed_failed_agent_build', return_value=True), \
                     patch.object(gateway, '_run_after_agent_ready', side_effect=finish_turn):
                    prompt = submit_independent_prompt(store, admission, session, 'prompt-123',
                                                       binding['runtime_session_id'], 'hello', rpc.call)
                    assert prompt['state'] == 'accepted', prompt
                    assert finished.wait(5), 'completion event missing'
                assert [item['text'] for item in store.read_session_record(session)['messages']] == ['hello', 'ok']
                with sqlite3.connect(Path(os.environ['HERMES_HOME']) / 'state.db') as state:
                    row = state.execute('SELECT id, session_id, role, content FROM messages WHERE role = ?', ('user',)).fetchone()
                    assert row and row[1:] == (binding['stored_session_id'], 'user', 'hello'), row
                replay = replay_owned_session(IndependentEventJournal(db), rpc, session,
                                              binding['stored_session_id'], binding['runtime_session_id'])
                assert replay['last_seq'] >= 1, replay
                interrupted = interrupt_independent_prompt(store, admission, session, 'prompt-123',
                                                           binding['runtime_session_id'], rpc.call)
                assert interrupted['state'] == 'requested', interrupted
                admission.begin_drain('c' * 32)
                pending = admission.list_unresolved('c' * 32)
                assert pending['items'][0]['result_verified'] is True, pending
                assert pending['total'] == 1
            finally:
                rpc.close()
                db.close()
        with client.websocket_connect('/api/ws?token=contract-token-only') as ws:
            db = sqlite3.connect(db_path)
            admission = IndependentAdmission(db)
            receiver = IndependentEventReceiver(lambda: sqlite3.connect(db_path), lambda _event: None)
            rpc = IndependentRPC(SocketBridge(ws), receiver, timeout=10)
            try:
                assert rpc.call('gateway.ping', {}) == {'ok': True}
                db.execute("UPDATE independent_admission SET server_epoch=? WHERE session_id=?", ('0' * 32, session))
                db.commit()
                try:
                    reconnect_live_independent_session(store, admission, IndependentEventJournal(db),
                                                       receiver, rpc, session, 'prompt-123')
                    raise AssertionError('different epoch accepted')
                except ValueError:
                    pass
                db.execute('UPDATE independent_admission SET server_epoch=? WHERE session_id=?', (epoch, session))
                db.commit()
                original_call = rpc.call
                def checked_call(method, params):
                    if method == 'session.events.since':
                        assert not rpc.owns_runtime_session(session, binding['stored_session_id'], binding['runtime_session_id'])
                    return original_call(method, params)
                with patch.object(rpc, 'call', side_effect=checked_call):
                    resumed = reconnect_live_independent_session(store, admission, IndependentEventJournal(db),
                                                                receiver, rpc, session, 'prompt-123')
                assert resumed['state'] == 'reconnected', resumed
                assert resumed['runtime_session_id'] == binding['runtime_session_id'], resumed
                assert rpc.owns_runtime_session(session, binding['stored_session_id'], binding['runtime_session_id'])
                assert resumed['answer_recorded'] and not resumed['history_delivered'] and not resumed['restart_safe']
                recorded = record_verified_answer(store, admission, IndependentEventJournal(db), session, 'prompt-123')
                assert recorded['state'] == 'recorded' and recorded['duplicate'] and not recorded['execution_finished'], recorded
                assert [item['text'] for item in store.read_session_record(session)['messages']] == ['hello', 'ok']
            finally:
                rpc.close()
                db.close()
        # 실제 경로와 펜스를 사용하되 유휴 원장만 명시적으로 대체한다.
        fence = RetirementFence()
        with patch('hermes_cli.backend_retirement.retirement', fence), \
             patch('hermes_cli.web_server_idle_proof.idle_proof', return_value={'idle': True}):
            headers = {'X-Hermes-Session-Token': 'contract-token-only'}
            assert fence.acquire()
            busy = client.post('/api/health/retirement', headers=headers, json={'action': 'prepare'}).json()
            assert busy == {'ok': False, 'idle': False}, busy
            fence.release()
            with sqlite3.connect(':memory:') as db:
                admission = IndependentAdmission(db)
                read_fd, write_fd = os.pipe()
                try:
                    class ResponseBridge:
                        def __init__(self, response):
                            self.status = response.status_code
                            self.content = response.content
                        def read(self, limit):
                            return self.content[:limit]
                    class ConnectionBridge:
                        def __init__(self, host, port, timeout):
                            assert host == '127.0.0.1' and port == 9119
                        def request(self, method, path, body, headers):
                            self.response = client.request(method, path, headers=headers, content=body)
                        def getresponse(self):
                            return ResponseBridge(self.response)
                        def close(self):
                            pass
                    http = LocalRetirementHTTP(9119, 'contract-token-only')
                    with patch('workflow.domains.hermes_agent.independent_retirement.open_owned_hermes_process', return_value=read_fd), \
                         patch('workflow.domains.hermes_agent.independent_retirement.http.client.HTTPConnection', ConnectionBridge):
                        identity = {'worker_pgid': os.getpid(), 'worker_start_token': '123',
                                    'worker_process_token': 'a' * 32, 'boot_id': 'test-boot',
                                    'pid_namespace': 'test-namespace'}
                        result = prepare_and_commit_retirement(admission, 'b' * 32, identity, http)
                    assert result['state'] == 'committed', result
                    assert not fence.acquire()
                finally:
                    os.close(write_fd)
            Path(os.environ['SLIME_CONTRACT_RESULT']).write_text('ready-ping-create-adapter-ok')
'''
        with tempfile.TemporaryDirectory(prefix='hermes-contract-') as directory:
            token_file = Path(directory) / 'token'
            token_file.write_text('contract-token-only\n')
            token_file.chmod(0o600)
            env = dict(os.environ, HOME=directory, HERMES_HOME=str(Path(directory) / 'hermes'),
                       HERMES_DASHBOARD_SESSION_TOKEN='file:' + str(token_file), PYTHONDONTWRITEBYTECODE='1',
                       SLIME_CONTRACT_RESULT=str(Path(directory) / 'result'))
            result = subprocess.run([str(python), '-c', program], cwd=RUNTIME, env=env,
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr[-4000:])
            self.assertEqual((Path(directory) / 'result').read_text(), 'ready-ping-create-adapter-ok')
