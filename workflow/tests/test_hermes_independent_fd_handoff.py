import array
from contextlib import ExitStack, closing, nullcontext
import json
import os
from pathlib import Path
import shutil
import select
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import uuid

from workflow.domains.hermes_agent.independent_fd_handoff import receive_listener, receive_listener_and_secret, send_listener, send_listener_and_secret


class IndependentFDHandoffTests(unittest.TestCase):
    def test_started_handoff_rejects_bad_info_and_leaves_process_running(self):
        from workflow.domains.hermes_agent.independent_sandbox_handoff import handoff_started_sandbox
        with tempfile.TemporaryDirectory(prefix='hermes-handoff-reject-') as directory:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as provision, \
                 socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
                provision.bind(str(Path(directory) / 'provision.sock'))
                provision.listen(1)
                listener.bind(str(Path(directory) / 'rpc.sock'))
                listener.listen(1)
                read_fd, write_fd = os.pipe()
                child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])
                try:
                    os.write(write_fd, b'{"child-pid":1}\n')
                    with self.assertRaises(ValueError):
                        handoff_started_sandbox(child, read_fd, provision, listener, -1, 'a' * 32, timeout=1)
                    self.assertEqual(provision.fileno(), -1)
                    self.assertIsNone(child.poll())
                finally:
                    os.close(read_fd)
                    os.close(write_fd)
                    child.terminate()
                    child.wait(timeout=5)

    def test_started_handoff_timeout_does_not_stop_process(self):
        from workflow.domains.hermes_agent.independent_sandbox_handoff import handoff_started_sandbox
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as provision, \
             socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            read_fd, write_fd = os.pipe()
            child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])
            try:
                with self.assertRaises(TimeoutError):
                    handoff_started_sandbox(child, read_fd, provision, listener, -1, 'a' * 32, timeout=0.05)
                self.assertEqual(provision.fileno(), -1)
                self.assertIsNone(child.poll())
            finally:
                os.close(read_fd)
                os.close(write_fd)
                child.terminate()
                child.wait(timeout=5)

    def test_bundle_rejects_unsealed_secret_before_sending(self):
        with tempfile.TemporaryDirectory(prefix='hermes-bundle-') as directory:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
                listener.bind(str(Path(directory) / 'listener.sock'))
                listener.listen(1)
                secret_fd = os.memfd_create('fixture-token', os.MFD_ALLOW_SEALING)
                left, right = socket.socketpair()
                try:
                    os.write(secret_fd, b'a' * 64 + b'\n')
                    with left, right:
                        with self.assertRaises(ValueError):
                            send_listener_and_secret(left, listener, secret_fd)
                        right.settimeout(0.05)
                        with self.assertRaises(TimeoutError):
                            right.recv(1)
                finally:
                    os.close(secret_fd)

    def test_bundle_passes_only_sealed_secret_and_unix_listener(self):
        from workflow.domains.hermes_agent.independent_config_snapshot import _open_sealed_bytes
        with tempfile.TemporaryDirectory(prefix='hermes-bundle-') as directory:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
                listener.bind(str(Path(directory) / 'listener.sock'))
                listener.listen(1)
                secret_fd = _open_sealed_bytes('fixture-token', b'a' * 64 + b'\n')
                left, right = socket.socketpair()
                try:
                    with left, right:
                        send_listener_and_secret(left, listener, secret_fd)
                        received_listener, received_secret = receive_listener_and_secret(right)
                        try:
                            self.assertFalse(os.get_inheritable(received_secret))
                            self.assertEqual(os.read(received_secret, 66), b'a' * 64 + b'\n')
                            with self.assertRaises(OSError):
                                os.write(received_secret, b'x')
                        finally:
                            received_listener.close()
                            os.close(received_secret)
                finally:
                    os.close(secret_fd)

    def test_websocket_rpc_through_verified_sandbox_relay(self):
        self._check_sandbox_rpc(actual_hermes=False)

    def test_installed_hermes_through_verified_sandbox_relay(self):
        self._check_sandbox_rpc(actual_hermes=True)

    def test_installed_hermes_survives_control_pipe_eof(self):
        self._check_sandbox_rpc(actual_hermes=True, lose_control=True)

    def test_installed_hermes_discovers_mcp_through_server_rpc(self):
        self._check_sandbox_rpc(actual_hermes=True, with_mcp=True)

    def test_installed_hermes_mcp_bridge_failure_blocks_ready(self):
        self._check_sandbox_rpc(actual_hermes=True, with_mcp=True, fail_bridge=True)

    def _check_sandbox_rpc(self, *, actual_hermes, lose_control=False, with_mcp=False, fail_bridge=False):
        from workflow.domains.hermes_agent.independent_sandbox_launch import launch_reserved_sandbox
        from workflow.domains.hermes_agent.independent_sandbox_command import build_sandbox_command
        from workflow.domains.hermes_agent.independent_config_snapshot import open_sealed_config
        from workflow.domains.hermes_agent.independent_config_snapshot import _open_sealed_bytes
        from workflow.domains.hermes_agent.independent_prepare import inspect_bubblewrap
        from workflow.domains.hermes_agent.independent_handoff_verify import send_listener_to_verified_sandbox, recover_sandbox_identity
        from workflow.domains.hermes_agent.independent_sandbox_handoff import handoff_started_sandbox
        from workflow.domains.hermes_agent.independent_rpc import connect_unix_hermes
        from workflow.domains.hermes_agent.independent_admission import IndependentAdmission
        from workflow.domains.hermes_agent.independent_retirement import prepare_and_commit_retirement, request_owned_stop, UnixRetirementHTTP
        from workflow.domains.hermes_agent.independent_exit_evidence import record_namespace_exit
        from workflow.domains.hermes_agent.independent_process_registry import ProcessRegistryConflict, open_private_process_registry, observe_private_process_registry
        from workflow.common.management_gateway import MANAGEMENT_SERVICE_ROUTES, identify_management_command
        from workflow.common.management_runtime import ManagementServiceRuntime, bind_stored_management_service
        from workflow.domains.hermes_agent.service import HermesServiceManager
        try:
            import websockets.sync.client  # noqa: F401
        except ImportError:
            self.skipTest('관리 Python의 websockets가 없습니다.')
        if not hasattr(os, 'pidfd_open') or not shutil.which('bwrap') or inspect_bubblewrap()['state'] != 'available':
            self.skipTest('현재 테스트 실행 환경에서 pidfd 또는 bubblewrap을 사용할 수 없습니다.')
        workspace = Path(__file__).resolve().parents[2]
        runtime = workspace / '.local/hermes-agent-runtime'
        environment = workspace / '.local/hermes-independent/venv'
        if not (environment / 'bin/python').is_file():
            self.skipTest('독립 Hermes Python 환경이 없습니다.')
        helpers = workspace / 'workflow/domains/hermes_agent'
        program = r'''
import importlib.util, json, os, socket, subprocess, sys, threading
from websockets.sync.server import serve
from websockets.exceptions import ConnectionClosed
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
handoff = load('handoff', '/control/handoff.py')
relay = load('relay', '/control/relay.py')
stop = threading.Event()
child = subprocess.Popen([sys.executable, '-c', 'import os,time; os.setsid(); print("ready",flush=True); time.sleep(30)'],
                         stdout=subprocess.PIPE, text=True)
assert child.stdout.readline().strip() == 'ready'
connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
connection.connect('/control/provision.sock')
listener, secret_fd = handoff.receive_listener_and_secret(connection)
connection.close()
token = os.read(secret_fd, 66).strip().decode('ascii')
os.close(secret_fd)
def handler(ws):
    try:
        assert ws.request.path == '/api/ws?token=' + token
        ws.send(json.dumps({'jsonrpc':'2.0','method':'event','params':{'type':'gateway.ready','payload':{'replay_epoch':'a'*32}}}))
        request = json.loads(ws.recv())
        ws.send(json.dumps({'jsonrpc':'2.0','id':request['id'],'result':{'ok':True, 'pid':os.getpid()}}))
        try: ws.recv()
        except ConnectionClosed: pass
    finally:
        stop.set()
with serve(handler, '127.0.0.1', 0) as backend:
    port = backend.socket.getsockname()[1]
    threading.Thread(target=backend.serve_forever, daemon=True).start()
    with listener:
        relay.serve_unix_to_loopback(listener, port, stop, idle_timeout=10)
    backend.shutdown()
'''
        with tempfile.TemporaryDirectory(prefix='hermes-ws-relay-') as directory, ExitStack() as stack:
            root = Path(directory)
            readonly_path = None
            bridge_calls = []
            if with_mcp:
                manager = HermesServiceManager(root / 'jobs', root / 'sessions')
                def handle(request):
                    _service, command, payload = identify_management_command(request.path, request.command, request.management_command_payload)
                    bridge_calls.append((command, payload))
                    if fail_bridge:
                        raise ValueError('fixture bridge unavailable')
                    return manager.handle_hermes_request(request)
                bindings = {name: bind_stored_management_service(lambda request: False, root / name)
                            for name in MANAGEMENT_SERVICE_ROUTES}
                bindings['hermes-agent'] = bind_stored_management_service(handle, root / 'jobs')
                management = ManagementServiceRuntime(bindings, lambda request: False, lambda: None)
                stack.callback(management.close_runtime_services)
                readonly_directory = root / 'readonly'
                readonly_directory.mkdir(mode=0o700)
                readonly_path = management.start_independent_readonly_bridge(readonly_directory, 8771)
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as provision, \
                 socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
                provision.bind(str(root / 'provision.sock'))
                os.chmod(root / 'provision.sock', 0o600)
                provision.listen(1)
                provision.settimeout(10)
                listener.bind(str(root / 'rpc.sock'))
                os.chmod(root / 'rpc.sock', 0o600)
                listener.listen(2)
                read_fd, write_fd = os.pipe()
                command = ['bwrap', '--unshare-all', '--die-with-parent', '--clearenv', '--ro-bind', '/usr', '/usr',
                           '--ro-bind', '/bin', '/bin', '--ro-bind', '/lib', '/lib', '--ro-bind', '/lib64', '/lib64',
                           '--ro-bind', str(runtime), '/runtime', '--ro-bind', str(environment), '/runtime/.venv',
                           '--dir', '/control', '--ro-bind', str(helpers / 'independent_fd_handoff.py'), '/control/handoff.py',
                           '--ro-bind', str(helpers / 'independent_unix_relay.py'), '/control/relay.py',
                           '--ro-bind', str(helpers / 'independent_sandbox_entry.py'), '/control/entry.py',
                           '--ro-bind', str(root / 'provision.sock'), '/control/provision.sock',
                           '--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev', '--chdir', '/runtime',
                           '--setenv', 'HOME', '/tmp', '--setenv', 'HERMES_HOME', '/tmp/hermes', '--info-fd', str(write_fd),
                           '--', '/runtime/.venv/bin/python', '-B']
                command.extend(['/control/entry.py'] if actual_hermes else ['-c', program])
                config_fd = None
                if actual_hermes:
                    home = root / 'home'
                    home.mkdir(mode=0o700)
                    config = 'desktop: {auto_continue: {enabled: false}}\n'
                    if with_mcp:
                        config += ('mcp_servers:\n  slime-readonly:\n    enabled: true\n'
                                   '    command: /runtime/.venv/bin/python\n'
                                   '    args: [/control/slime-readonly-server.py]\n')
                    (home / 'config.yaml').write_text(config)
                    config_fd = open_sealed_config(home)
                    (home / 'config.yaml').write_text('desktop: {auto_continue: {enabled: true}}\n')
                    command = build_sandbox_command(runtime, environment, home, root / 'provision.sock', config_fd, write_fd,
                                                    readonly_bridge=readonly_path)
                token = uuid.uuid4().hex
                secret_fd = _open_sealed_bytes('fixture-token', b'a' * 64 + b'\n')
                registry_context = open_private_process_registry(root) if actual_hermes else None
                if registry_context is not None:
                    registry = registry_context.__enter__()
                    attempt = launch_reserved_sandbox(registry, 'd' * 32, command, read_fd, write_fd,
                                                      provision, listener, secret_fd, extra_fds=(config_fd,))
                    process = attempt.process
                else:
                    process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                               pass_fds=(write_fd,), start_new_session=True,
                                               env=dict(os.environ, SLIME_HERMES_PROCESS_TOKEN=token))
                    os.close(write_fd)
                init_fd = None
                proof = None
                detached_fd = None
                try:
                    if actual_hermes:
                        if fail_bridge:
                            self.assertEqual(attempt.state, 'unconfirmed')
                            self.assertEqual(registry.status()['state'], 'starting')
                            self.assertTrue(bridge_calls)
                            process.wait(timeout=15)
                            process.communicate()
                            return
                        self.assertEqual((attempt.state, attempt.reason), ('prepared', 'handoff_verified'))
                        if with_mcp:
                            self.assertEqual(bridge_calls, [('hermes-service-registration', {'query': '', 'offset': 0, 'limit': 1})])
                        self.assertIn('enabled: true', (home / 'config.yaml').read_text())
                        record, proof = attempt.process_record, attempt.identity
                        attempt.identity = None
                        self.assertEqual(provision.fileno(), -1)
                        self.assertEqual(observe_private_process_registry(root), {'state': 'owned', 'process_identity': 'observed_live', 'restart_safe': False})
                        with self.assertRaises(ProcessRegistryConflict):
                            registry.reserve('e' * 32)
                        saved_identity = json.loads(json.dumps(proof.recovery_record()))
                        proof.close()
                        proof = None
                        self.assertIsNone(recover_sandbox_identity(record, {**saved_identity, 'server_start': '0'}))
                        self.assertIsNone(recover_sandbox_identity({**record, 'worker_start_token': '0'}, saved_identity))
                        recovery_program = '''import sys
from workflow.domains.hermes_agent.independent_process_registry import open_private_process_registry
with open_private_process_registry(sys.argv[1]) as registry:
    restored = registry.recover()
    assert restored is not None
    record, proof = restored
    assert proof.alive()
    proof.close()
'''
                        recovered = subprocess.run([sys.executable, '-B', '-c', recovery_program, str(root)], cwd=workspace,
                                                   text=True,
                                                   capture_output=True, timeout=10)
                        self.assertEqual(recovered.returncode, 0, recovered.stderr[-1200:])
                        proof = recover_sandbox_identity(record, saved_identity)
                        self.assertIsNotNone(proof)
                    else:
                        self.assertTrue(select.select([read_fd], [], [], 10)[0])
                        init_pid = json.loads(os.read(read_fd, 8192))['child-pid']
                        init_fd = os.pidfd_open(init_pid)
                        init_start = Path(f'/proc/{init_pid}/stat').read_text().rpartition(') ')[2].split()[19]
                        leader_start = Path(f'/proc/{process.pid}/stat').read_text().rpartition(') ')[2].split()[19]
                        record = {'worker_pgid': process.pid, 'worker_start_token': leader_start,
                                  'worker_process_token': token,
                                  'boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                                  'pid_namespace': os.readlink('/proc/self/ns/pid')}
                        with provision.accept()[0] as connection:
                            proof = send_listener_to_verified_sandbox(connection, listener, record, init_fd, init_pid, init_start,
                                                                      secret_fd=secret_fd, capture_identity=True)
                        children = Path(f'/proc/{proof._peer_pid}/task/{proof._peer_pid}/children').read_text().split()
                        self.assertEqual(len(children), 1)
                        detached_pid = int(children[0])
                        self.assertEqual(os.getpgid(detached_pid), detached_pid)
                        detached_fd = os.pidfd_open(detached_pid)
                    events = []
                    if lose_control:
                        process.stdin.close()
                        process.stdin = None
                    try:
                        rpc = connect_unix_hermes(root / 'rpc.sock', 'a' * 64, events.append, timeout=5)
                    except Exception as exc:
                        if actual_hermes:
                            process.kill()
                            _, stderr = process.communicate(timeout=5)
                            detail = (str(exc.__context__)[:500] + ' / ' + (stderr or b'').decode(errors='replace')[-2000:]).replace('a' * 64, '[fixture]')
                            self.fail('Hermes 연결 실패: ' + detail)
                        raise
                    try:
                        if actual_hermes and not lose_control:
                            process.stdin.write(b'S')
                            process.stdin.flush()
                        result = rpc.call('gateway.ping', {})
                        self.assertTrue(result['ok'])
                        if with_mcp:
                            from websockets.sync.client import unix_connect
                            import inspect
                            options = {'legacy': True} if 'legacy' in inspect.signature(unix_connect).parameters else {}
                            with unix_connect(str(root / 'rpc.sock'), uri='ws://127.0.0.1/api/ws?token=' + 'a' * 64,
                                              open_timeout=5, close_timeout=5, proxy=None, **options) as ws:
                                ws.recv(timeout=5)
                                def call(method, params):
                                    request_id = uuid.uuid4().hex
                                    ws.send(json.dumps({'jsonrpc': '2.0', 'id': request_id, 'method': method, 'params': params}))
                                    while True:
                                        frame = json.loads(ws.recv(timeout=30))
                                        if frame.get('id') == request_id:
                                            self.assertNotIn('error', frame)
                                            return frame['result']
                                status = call('mcp.servers.status', {})['servers']
                                self.assertTrue(any(item['name'] == 'slime-readonly' and item['connected']
                                                    and item['tools'] >= 4 for item in status), status)
                                self.assertEqual(call('reload.mcp', {'confirm': True})['status'], 'reloaded')
                        identity = (UnixRetirementHTTP(root / 'rpc.sock', 'a' * 64)('GET', '/api/host/identity', None)
                                    if actual_hermes else {'ok': True, 'pid': result['pid'], 'role': 'serve', 'servesSpa': False})
                        if actual_hermes:
                            with self.assertRaises(RuntimeError):
                                UnixRetirementHTTP(root / 'rpc.sock', 'wrong')('GET', '/api/host/identity', None)
                            with self.assertRaises(RuntimeError):
                                connect_unix_hermes(root / 'rpc.sock', 'wrong', lambda event: None, timeout=5)
                        self.assertTrue(proof.matches(identity, process.pid))
                        self.assertFalse(proof.matches({**identity, 'pid': identity['pid'] + 1}, process.pid))
                        self.assertFalse(proof.matches(identity, process.pid + 1))
                        def http(method, path, body):
                            if path == '/api/host/identity':
                                return identity
                            return {'ok': True, 'idle': True, 'token': 'fixture'} if body['action'] == 'prepare' else {'ok': True}
                        db_context = nullcontext(registry.db) if lose_control else closing(sqlite3.connect(':memory:'))
                        with db_context as db:
                            admission = IndependentAdmission(db)
                            transport = UnixRetirementHTTP(root / 'rpc.sock', 'a' * 64) if actual_hermes else http
                            outcome = prepare_and_commit_retirement(admission, 'a' * 32, record, transport,
                                                                    sandbox_identity=proof)
                            self.assertEqual(outcome['state'], 'committed')
                            if lose_control:
                                with self.assertRaises(ValueError):
                                    record_namespace_exit(registry, admission, 'd' * 32, 'a' * 32, record, proof)
                                with self.assertRaises(ValueError):
                                    request_owned_stop(admission, 'a' * 32, record, timeout=5)
                                outcome = request_owned_stop(admission, 'a' * 32, record, timeout=5,
                                                             sandbox_identity=proof)
                                self.assertEqual(outcome, {'state': 'cleanup_unverified', 'reason': 'server_exited'})
                        self.assertEqual(events[0]['params']['type'], 'gateway.ready')
                    finally:
                        rpc.close()
                    if actual_hermes:
                        if not lose_control:
                            process.stdin.write(b'S')
                            process.stdin.flush()
                    _, stderr = process.communicate(timeout=10)
                    if not lose_control:
                        self.assertEqual(process.returncode, 0, (stderr or b'').decode(errors='replace')[-1500:])
                    self.assertFalse(proof.alive())
                    exited = proof.observe_exit()
                    self.assertEqual(exited['namespace_init'], 'exited')
                    self.assertEqual(exited['server'], 'exited')
                    self.assertEqual(exited['leader'], 'exited')
                    self.assertFalse(exited['external_cleanup_verified'])
                    if lose_control:
                        evidence = record_namespace_exit(registry, admission, 'd' * 32, 'a' * 32, record, proof)
                        self.assertEqual(evidence, {'state': 'recorded', 'duplicate': False,
                                                    'external_cleanup_verified': False, 'restart_safe': False})
                        self.assertTrue(record_namespace_exit(registry, admission, 'd' * 32, 'a' * 32, record, proof)['duplicate'])
                        with self.assertRaises(ValueError):
                            record_namespace_exit(registry, admission, 'e' * 32, 'a' * 32, record, proof)
                        with self.assertRaises(ValueError):
                            record_namespace_exit(registry, admission, 'd' * 32, 'a' * 32,
                                                  {**record, 'worker_start_token': '0'}, proof)
                        with open_private_process_registry(root) as reopened:
                            self.assertEqual(reopened.db.execute('SELECT count(*) FROM independent_namespace_exit').fetchone()[0], 1)
                    if detached_fd is not None:
                        self.assertTrue(select.select([detached_fd], [], [], 5)[0])
                    if actual_hermes:
                        self.assertIsNone(recover_sandbox_identity(record, saved_identity))
                        self.assertIsNone(registry.recover())
                        self.assertEqual(observe_private_process_registry(root), {'state': 'owned', 'process_identity': 'unconfirmed', 'restart_safe': False})
                finally:
                    if detached_fd is not None:
                        try:
                            signal.pidfd_send_signal(detached_fd, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        os.close(detached_fd)
                    if proof is not None:
                        proof.close()
                    os.close(secret_fd)
                    if config_fd is not None:
                        os.close(config_fd)
                    if init_fd is not None:
                        os.close(init_fd)
                    os.close(read_fd)
                    if process is not None and process.poll() is None:
                        process.kill()
                        process.communicate(timeout=5)
                    if registry_context is not None:
                        registry_context.__exit__(None, None, None)

    @unittest.skipUnless(hasattr(os, 'pidfd_open'), 'pidfd가 필요합니다')
    def test_handoff_verifies_exact_peer_and_owned_leader(self):
        from workflow.domains.hermes_agent.independent_handoff_verify import send_listener_to_verified_peer
        probe_left, probe_right = socket.socketpair()
        try:
            try:
                descriptor = probe_left.getsockopt(socket.SOL_SOCKET, 77)
            except OSError:
                self.skipTest('커널이 SO_PEERPIDFD를 지원하지 않습니다.')
            os.close(descriptor)
        finally:
            probe_left.close()
            probe_right.close()
        root = Path(__file__).resolve().parents[2]
        program = r'''
import socket, sys
from workflow.domains.hermes_agent.independent_fd_handoff import receive_listener
with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
    connection.connect(sys.argv[1])
    with receive_listener(connection) as listener:
        listener.settimeout(5)
        with listener.accept()[0] as peer:
            peer.sendall(b'ok')
'''
        with tempfile.TemporaryDirectory(prefix='hermes-owned-handoff-') as directory:
            path = Path(directory)
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as provision, \
                 socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
                provision.bind(str(path / 'provision.sock'))
                provision.listen(1)
                provision.settimeout(5)
                listener.bind(str(path / 'listener.sock'))
                listener.listen(1)
                token = uuid.uuid4().hex
                child = subprocess.Popen([sys.executable, '-B', '-c', program, str(path / 'provision.sock')],
                                         cwd=root, env=dict(os.environ, SLIME_HERMES_PROCESS_TOKEN=token),
                                         start_new_session=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                try:
                    with provision.accept()[0] as connection:
                        fields = Path(f'/proc/{child.pid}/stat').read_text().rpartition(') ')[2].split()
                        record = {'worker_pgid': child.pid, 'worker_start_token': fields[19],
                                  'worker_process_token': token,
                                  'boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                                  'pid_namespace': os.readlink('/proc/self/ns/pid')}
                        with self.assertRaises(ValueError):
                            send_listener_to_verified_peer(connection, listener, record, child.pid, '0')
                        send_listener_to_verified_peer(connection, listener, record, child.pid, fields[19])
                    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                        client.settimeout(5)
                        client.connect(str(path / 'listener.sock'))
                        self.assertEqual(client.recv(2), b'ok')
                    _, stderr = child.communicate(timeout=5)
                    self.assertEqual(child.returncode, 0, stderr.decode(errors='replace')[-1200:])
                finally:
                    if child.poll() is None:
                        child.kill()
                        child.communicate(timeout=5)

    def test_listener_handoff_across_bubblewrap(self):
        from workflow.domains.hermes_agent.independent_prepare import inspect_bubblewrap
        from workflow.domains.hermes_agent.independent_handoff_verify import send_listener_to_verified_sandbox
        if not shutil.which('bwrap') or inspect_bubblewrap()['state'] != 'available':
            self.skipTest('현재 테스트 실행 환경에서 bubblewrap을 사용할 수 없습니다.')
        helper = Path(__file__).resolve().parents[1] / 'domains/hermes_agent/independent_fd_handoff.py'
        relay_helper = Path(__file__).resolve().parents[1] / 'domains/hermes_agent/independent_unix_relay.py'
        program = r'''
import importlib.util, socket, threading
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
handoff = load('handoff', '/control/handoff.py')
relay = load('relay', '/control/relay.py')
stop = threading.Event()
backend = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
backend.bind(('127.0.0.1', 0))
backend.listen(1)
backend.settimeout(5)
def serve_fixture():
    with backend:
        with backend.accept()[0] as client:
            if client.recv(4) != b'ping': raise RuntimeError('bad request')
            client.sendall(b'pong')
            client.recv(1)
    stop.set()
threading.Thread(target=serve_fixture, daemon=True).start()
with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
    connection.connect('/control/provision.sock')
    with handoff.receive_listener(connection) as listener:
        relay.serve_unix_to_loopback(listener, backend.getsockname()[1], stop, idle_timeout=5)
'''
        with tempfile.TemporaryDirectory(prefix='hermes-handoff-sandbox-') as directory:
            root = Path(directory)
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as provision, \
                 socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
                provision.bind(str(root / 'provision.sock'))
                provision.listen(1)
                provision.settimeout(10)
                listener.bind(str(root / 'listener.sock'))
                listener.listen(1)
                read_fd, write_fd = os.pipe()
                command = ['bwrap', '--unshare-all', '--clearenv', '--ro-bind', '/usr', '/usr',
                           '--ro-bind', '/bin', '/bin', '--ro-bind', '/lib', '/lib', '--ro-bind', '/lib64', '/lib64',
                           '--dir', '/control', '--ro-bind', str(helper), '/control/handoff.py',
                           '--ro-bind', str(relay_helper), '/control/relay.py',
                           '--ro-bind', str(root / 'provision.sock'), '/control/provision.sock',
                           '--proc', '/proc', '--dev', '/dev', '--info-fd', str(write_fd),
                           '--', '/usr/bin/python3', '-B', '-c', program]
                token = uuid.uuid4().hex
                process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                           pass_fds=(write_fd,), start_new_session=True,
                                           env=dict(os.environ, SLIME_HERMES_PROCESS_TOKEN=token))
                os.close(write_fd)
                init_fd = None
                try:
                    self.assertTrue(select.select([read_fd], [], [], 10)[0], 'bwrap child-pid 누락')
                    info = json.loads(os.read(read_fd, 8192))
                    peer_pid = info['child-pid']
                    init_fd = os.pidfd_open(peer_pid)
                    peer_start = Path(f'/proc/{peer_pid}/stat').read_text().rpartition(') ')[2].split()[19]
                    leader_start = Path(f'/proc/{process.pid}/stat').read_text().rpartition(') ')[2].split()[19]
                    record = {'worker_pgid': process.pid, 'worker_start_token': leader_start,
                              'worker_process_token': token,
                              'boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                              'pid_namespace': os.readlink('/proc/self/ns/pid')}
                    with provision.accept()[0] as connection:
                        with self.assertRaises(ValueError):
                            send_listener_to_verified_sandbox(connection, listener, record, init_fd, peer_pid, '0')
                        send_listener_to_verified_sandbox(connection, listener, record, init_fd, peer_pid, peer_start)
                    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                        client.settimeout(5)
                        client.connect(str(root / 'listener.sock'))
                        client.sendall(b'ping')
                        self.assertEqual(client.recv(4), b'pong')
                        client.sendall(b'x')
                    _, stderr = process.communicate(timeout=10)
                    self.assertEqual(process.returncode, 0, stderr.decode(errors='replace')[-1500:])
                finally:
                    if init_fd is not None:
                        os.close(init_fd)
                    os.close(read_fd)
                    if process.poll() is None:
                        process.kill()
                        process.communicate(timeout=5)

    def test_received_listener_accepts_connections_and_is_not_inheritable(self):
        with tempfile.TemporaryDirectory(prefix='hermes-handoff-') as directory:
            path = str(Path(directory) / 'listener.sock')
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
                listener.bind(path)
                listener.listen(1)
                left, right = socket.socketpair()
                with left, right:
                    send_listener(left, listener)
                    with receive_listener(right) as received:
                        self.assertFalse(os.get_inheritable(received.fileno()))
                        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                            client.connect(path)
                            with received.accept()[0] as peer:
                                client.sendall(b'hello')
                                self.assertEqual(peer.recv(5), b'hello')

    def test_rejects_wrong_file_and_malformed_message(self):
        left, right = socket.socketpair()
        read_fd, write_fd = os.pipe()
        try:
            descriptors = array.array('i', [read_fd])
            left.sendmsg([b'wrong'], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, descriptors)])
            with self.assertRaises(ValueError):
                receive_listener(right)
            with self.assertRaises(ValueError):
                send_listener(left, right)
        finally:
            left.close()
            right.close()
            os.close(read_fd)
            os.close(write_fd)
