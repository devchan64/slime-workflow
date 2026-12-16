import os
import json
from pathlib import Path
import select
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from types import SimpleNamespace

from workflow.common.management_gateway import MANAGEMENT_SERVICE_ROUTES
from workflow.common.management_runtime import ManagementServiceRuntime, bind_stored_management_service
from workflow.domains.hermes_agent.independent_admission import IndependentAdmission
from workflow.domains.hermes_agent.independent_prepare import inspect_bubblewrap
from workflow.domains.hermes_agent.independent_rpc import connect_unix_hermes
from workflow.domains.hermes_agent.independent_retirement import UnixRetirementHTTP
from workflow.domains.hermes_agent.independent_secrets import prepare_server_secret
from workflow.domains.hermes_agent.independent_supervisor import IndependentRuntimeSupervisor
from workflow.domains.hermes_agent.service import HermesServiceManager


class IndependentSupervisorTests(unittest.TestCase):
    def test_advance_retirement_never_repeats_uncertain_or_sent_stop(self):
        with tempfile.TemporaryDirectory(prefix='hermes-supervisor-stages-') as directory:
            root = Path(directory)
            db = sqlite3.connect(':memory:')
            self.addCleanup(db.close)
            db.execute('CREATE TABLE independent_retirement (drain_id TEXT PRIMARY KEY, state TEXT)')
            db.execute('INSERT INTO independent_retirement VALUES (?, ?)', ('b' * 32, 'unconfirmed'))
            db.commit()
            supervisor = IndependentRuntimeSupervisor(root / 'runtime', root, None, 8771)
            supervisor.registry, supervisor.attempt, supervisor._launch_id = SimpleNamespace(db=db), object(), 'a' * 32
            with patch.object(supervisor, 'request_retirement') as request, \
                 patch.object(supervisor, 'observe_retirement', return_value={'state': 'recorded'}) as observe, \
                 patch.object(supervisor, 'cleanup_retired_sockets', return_value={'state': 'cleaned'}) as sockets, \
                 patch.object(supervisor, 'close_retired_readonly_bridge', return_value={'state': 'waiting'}) as bridge:
                self.assertEqual(supervisor.advance_retirement('b' * 32),
                                 {'state': 'unconfirmed', 'phase': 'retirement', 'reason': 'unconfirmed', 'restart_safe': False})
                request.assert_not_called()
                observe.assert_not_called()
                db.execute("UPDATE independent_retirement SET state='stop_requested'")
                db.commit()
                self.assertEqual(supervisor.advance_retirement('b' * 32),
                                 {'state': 'waiting', 'phase': 'mcp_bridge', 'restart_safe': False})
                request.assert_not_called()
                observe.assert_called_once()
                sockets.assert_called_once()
                bridge.assert_called_once()

    def test_pending_mcp_request_does_not_record_exit_or_allow_restart(self):
        with tempfile.TemporaryDirectory(prefix='hermes-supervisor-pending-') as directory:
            root = Path(directory)
            db = sqlite3.connect(':memory:')
            self.addCleanup(db.close)
            admission = IndependentAdmission(db)
            drain, launch, binding = 'b' * 32, 'a' * 32, 'c' * 64
            admission.begin_drain(drain)
            endpoint = {'device': 1, 'inode': 2, 'readonly_mcp': True,
                        'bridge_directory': {'device': 3, 'inode': 4, 'socket_device': 5, 'socket_inode': 6}}
            db.execute('CREATE TABLE independent_process_registry (singleton INTEGER PRIMARY KEY, launch_id TEXT, state TEXT, sandbox_json TEXT, endpoint_json TEXT)')
            db.execute('CREATE TABLE independent_namespace_exit (launch_id TEXT, drain_id TEXT, server_sha256 TEXT)')
            db.execute('INSERT INTO independent_process_registry VALUES (1, ?, ?, ?, ?)',
                       (launch, 'owned', json.dumps({'binding': binding}), json.dumps(endpoint)))
            db.execute('INSERT INTO independent_namespace_exit VALUES (?, ?, ?)', (launch, drain, binding))
            db.commit()
            management = SimpleNamespace(stop_independent_readonly_bridge=lambda *args: {'state': 'waiting'})
            supervisor = IndependentRuntimeSupervisor(root / 'runtime', root, management, 8771)
            supervisor.registry, supervisor._launch_id = SimpleNamespace(db=db), launch
            self.assertEqual(supervisor.close_retired_readonly_bridge(drain),
                             {'state': 'waiting', 'reason': 'mcp_request_active', 'restart_safe': False})
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='independent_bridge_exit'").fetchone())

    def test_separate_owner_process_recovers_readonly_mcp_server(self):
        self._check_separate_owner_process(crash=False)

    def test_staged_release_runs_with_its_own_environment(self):
        from workflow.domains.hermes_agent.runtime_integrity import HERMES_RUNTIME_REVISION
        if not shutil.which('bwrap') or inspect_bubblewrap()['state'] != 'available':
            self.skipTest('현재 테스트 환경에서 bubblewrap을 사용할 수 없습니다.')
        workspace = Path(__file__).resolve().parents[2]
        runtime = workspace / '.local/hermes-independent/releases' / HERMES_RUNTIME_REVISION
        if not (runtime / 'prepared-local.json').is_file():
            self.skipTest('고정 Hermes 업데이트 후보가 준비되지 않았습니다.')
        with tempfile.TemporaryDirectory(prefix='hermes-staged-release-') as directory:
            root = Path(directory)
            self.setup_root(root)
            management = self.management(root)
            supervisor = IndependentRuntimeSupervisor(runtime, root, management, 8771)
            process = None
            try:
                self.assertEqual(supervisor.environment, runtime / '.venv')
                self.assertEqual(supervisor.start('a' * 32)['state'], 'prepared')
                process = supervisor.attempt.process
                wrong = IndependentRuntimeSupervisor(workspace / '.local/hermes-agent-runtime', root, management, 8771)
                try:
                    self.assertEqual(wrong.recover()['state'], 'unconfirmed')
                    self.assertIsNone(process.poll())
                finally:
                    wrong.close_observation()
                recovered = IndependentRuntimeSupervisor(runtime, root, management, 8771)
                try:
                    self.assertEqual(recovered.recover()['state'], 'observed_live')
                finally:
                    recovered.close_observation()
                deadline = time.monotonic() + 15
                while True:
                    result = supervisor.advance_retirement('b' * 32)
                    if result['state'] != 'waiting' or time.monotonic() >= deadline:
                        break
                    time.sleep(0.05)
                self.assertEqual(result['state'], 'retired')
                self.assertFalse(result['restart_safe'])
                process.wait(timeout=5)
            finally:
                if process is not None and process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=5)
                supervisor.close_observation()
                management.close_runtime_services()

    def test_advance_retirement_waits_then_cleans_actual_server(self):
        if not shutil.which('bwrap') or inspect_bubblewrap()['state'] != 'available':
            self.skipTest('현재 테스트 환경에서 bubblewrap을 사용할 수 없습니다.')
        workspace = Path(__file__).resolve().parents[2]
        runtime = workspace / '.local/hermes-agent-runtime'
        if not (runtime.parent / 'hermes-independent/venv/bin/python').is_file():
            self.skipTest('독립 Hermes Python 환경이 없습니다.')
        with tempfile.TemporaryDirectory(prefix='hermes-supervisor-stages-') as directory:
            root = Path(directory)
            self.setup_root(root, readonly_mcp=True)
            management = self.management(root)
            supervisor = IndependentRuntimeSupervisor(runtime, root, management, 8771)
            process = None
            try:
                self.assertEqual(supervisor.start('a' * 32, readonly_mcp=True)['state'], 'prepared')
                process = supervisor.attempt.process
                admission = IndependentAdmission(supervisor.registry.db)
                admission.admit('c' * 32, 'fixture-123', 'd' * 64)
                self.assertEqual(supervisor.advance_retirement('b' * 32),
                                 {'state': 'waiting', 'phase': 'admission', 'unresolved': 1, 'restart_safe': False})
                self.assertIsNone(process.poll())
                admission.record_terminal('c' * 32, 'fixture-123', 'cancelled')
                deadline = time.monotonic() + 15
                while True:
                    result = supervisor.advance_retirement('b' * 32)
                    if result['state'] != 'waiting' or time.monotonic() >= deadline:
                        break
                    time.sleep(0.05)
                self.assertEqual(result, {'state': 'retired', 'external_cleanup_verified': False, 'restart_safe': False})
                self.assertEqual(supervisor.advance_retirement('b' * 32), result)
                self.assertFalse((root / 'sockets/rpc.sock').exists())
                self.assertFalse((root / 'sockets/readonly/slime-readonly.sock').exists())
                process.wait(timeout=5)
            finally:
                if process is not None and process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=5)
                supervisor.close_observation()
                management.close_runtime_services()

    def test_selected_config_is_sealed_for_actual_sandbox(self):
        import yaml
        from workflow.domains.hermes_agent import independent_supervisor as supervisor_module
        from workflow.domains.hermes_agent.runtime_home import DEFAULTS, apply_runtime_defaults
        from workflow.domains.hermes_agent.independent_config_selection import preview_config_candidate, select_config_candidate
        if not shutil.which('bwrap') or inspect_bubblewrap()['state'] != 'available':
            self.skipTest('현재 테스트 환경에서 bubblewrap을 사용할 수 없습니다.')
        workspace = Path(__file__).resolve().parents[2]
        runtime = workspace / '.local/hermes-agent-runtime'
        if not (runtime.parent / 'hermes-independent/venv/bin/python').is_file():
            self.skipTest('독립 Hermes Python 환경이 없습니다.')
        with tempfile.TemporaryDirectory(prefix='hermes-selected-config-') as directory:
            root = Path(directory)
            self.setup_root(root)
            home = root / 'home'
            (home / 'config.yaml').unlink()
            old = root / 'old-defaults'
            old.mkdir()
            template = (DEFAULTS / 'config.yaml').read_text()
            (old / 'config.yaml').write_text(template.replace('max_turns: 20', 'max_turns: 19'))
            apply_runtime_defaults(home, old)
            config = home / 'config.yaml'
            config.write_text(config.read_text() + '\noperator_marker: preserved\n')
            preview = preview_config_candidate(home)
            expected = {key: preview[key] for key in ('base_sha256', 'current_sha256', 'desired_sha256', 'candidate_sha256')}
            select_config_candidate(home, expected, preview['selection_revision'])
            management = self.management(root)
            supervisor = IndependentRuntimeSupervisor(runtime, root, management, 8771)
            process = None
            captured = []
            original = supervisor_module.build_sandbox_command
            def inspect_command(source, environment, target_home, provision, config_fd, info_fd, **kwargs):
                captured.append(os.pread(config_fd, 1024 * 1024, 0))
                return original(source, environment, target_home, provision, config_fd, info_fd, **kwargs)
            try:
                with patch.object(supervisor_module, 'build_sandbox_command', side_effect=inspect_command):
                    self.assertEqual(supervisor.start('a' * 32)['state'], 'prepared')
                process = supervisor.attempt.process
                effective = yaml.safe_load(captured[0])
                self.assertEqual(effective['agent']['max_turns'], 20)
                self.assertEqual(effective['operator_marker'], 'preserved')
                self.assertIn('max_turns: 19', config.read_text())
                deadline = time.monotonic() + 15
                while True:
                    outcome = supervisor.advance_retirement('b' * 32)
                    if outcome['state'] != 'waiting' or time.monotonic() >= deadline:
                        break
                    time.sleep(0.05)
                self.assertEqual(outcome['state'], 'retired')
                process.wait(timeout=5)
            finally:
                if process is not None and process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=5)
                supervisor.close_observation()
                management.close_runtime_services()

    def test_backup_selection_is_sealed_for_actual_sandbox(self):
        import yaml
        from workflow.domains.hermes_agent import independent_supervisor as supervisor_module
        from workflow.domains.hermes_agent.independent_config_selection import (
            clear_config_selection, create_config_backup, preview_config_backup, select_config_backup,
        )
        if not shutil.which('bwrap') or inspect_bubblewrap()['state'] != 'available':
            self.skipTest('현재 테스트 환경에서 bubblewrap을 사용할 수 없습니다.')
        workspace = Path(__file__).resolve().parents[2]
        runtime = workspace / '.local/hermes-agent-runtime'
        if not (runtime.parent / 'hermes-independent/venv/bin/python').is_file():
            self.skipTest('독립 Hermes Python 환경이 없습니다.')
        with tempfile.TemporaryDirectory(prefix='hermes-backup-config-') as directory:
            root = Path(directory)
            self.setup_root(root)
            config = root / 'home/config.yaml'
            config.write_text('desktop: {auto_continue: {enabled: false}}\nagent: {max_turns: 17}\n')
            backup = create_config_backup(root / 'home')
            config.write_text('desktop: {auto_continue: {enabled: false}}\nagent: {max_turns: 19}\n')
            preview = preview_config_backup(root / 'home', backup['backup_sha256'])
            selected = select_config_backup(root / 'home', backup['backup_sha256'], preview['current_sha256'], preview['selection_revision'])
            management = self.management(root)
            supervisor = IndependentRuntimeSupervisor(runtime, root, management, 8771)
            process, captured = None, []
            original = supervisor_module.build_sandbox_command
            def inspect_command(source, environment, home, provision, config_fd, info_fd, **kwargs):
                captured.append(os.pread(config_fd, 1024 * 1024, 0))
                return original(source, environment, home, provision, config_fd, info_fd, **kwargs)
            try:
                with patch.object(supervisor_module, 'build_sandbox_command', side_effect=inspect_command):
                    self.assertEqual(supervisor.start('a' * 32)['state'], 'prepared')
                process = supervisor.attempt.process
                self.assertEqual(yaml.safe_load(captured[0])['agent']['max_turns'], 17)
                self.assertEqual(yaml.safe_load(config.read_text())['agent']['max_turns'], 19)
                clear_config_selection(root / 'home', selected['selection_sha256'])
                self.assertIsNone(process.poll())
                self.assertEqual(yaml.safe_load(captured[0])['agent']['max_turns'], 17)
                deadline = time.monotonic() + 15
                while True:
                    outcome = supervisor.advance_retirement('b' * 32)
                    if outcome['state'] != 'waiting' or time.monotonic() >= deadline:
                        break
                    time.sleep(0.05)
                self.assertEqual(outcome['state'], 'retired')
                process.wait(timeout=5)
            finally:
                if process is not None and process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=5)
                supervisor.close_observation()
                management.close_runtime_services()

    def test_owner_crash_recovers_matching_stale_mcp_socket(self):
        self._check_separate_owner_process(crash=True)

    def _check_separate_owner_process(self, *, crash):
        if not shutil.which('bwrap') or inspect_bubblewrap()['state'] != 'available':
            self.skipTest('현재 테스트 환경에서 bubblewrap을 사용할 수 없습니다.')
        workspace = Path(__file__).resolve().parents[2]
        runtime = workspace / '.local/hermes-agent-runtime'
        if not (runtime.parent / 'hermes-independent/venv/bin/python').is_file():
            self.skipTest('독립 Hermes Python 환경이 없습니다.')
        common = r'''
import json, os, signal, sys, time
from pathlib import Path
from workflow.common.management_gateway import MANAGEMENT_SERVICE_ROUTES
from workflow.common.management_runtime import ManagementServiceRuntime, bind_stored_management_service
from workflow.domains.hermes_agent.independent_supervisor import IndependentRuntimeSupervisor
from workflow.domains.hermes_agent.service import HermesServiceManager
root, source = Path(sys.argv[1]), Path(sys.argv[2])
bindings = {name: bind_stored_management_service(lambda request: False, root / name) for name in MANAGEMENT_SERVICE_ROUTES}
manager = HermesServiceManager(root / 'jobs', root / 'sessions')
bindings['hermes-agent'] = bind_stored_management_service(manager.handle_hermes_request, root / 'jobs')
management = ManagementServiceRuntime(bindings, lambda request: False, lambda: None)
supervisor = IndependentRuntimeSupervisor(source, root, management, 8771)
'''
        owner_program = common + r'''
ready = False
try:
    result = supervisor.start('a' * 32, readonly_mcp=True)
    assert result['state'] == 'prepared', result
    record = supervisor.attempt.process_record
    print(json.dumps({'pid': record['worker_pgid'], 'start': record['worker_start_token']}), flush=True)
    ready = True
    sys.stdin.buffer.read(1)
finally:
    if not ready and supervisor.attempt and supervisor.attempt.process and supervisor.attempt.process.poll() is None:
        os.killpg(supervisor.attempt.process.pid, signal.SIGKILL)
        supervisor.attempt.process.wait(timeout=5)
    supervisor.close_observation()
    management.close_runtime_services()
'''
        recovery_program = common + r'''
try:
    recovered = supervisor.recover()
    assert recovered == {'state': 'observed_live', 'integration': 'not_connected', 'restart_safe': False}, recovered
    stopped = supervisor.request_retirement('b' * 32)
    assert stopped['state'] in ('stop_requested', 'cleanup_unverified'), stopped
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        evidence = supervisor.observe_retirement('b' * 32)
        if evidence['state'] == 'recorded':
            break
        time.sleep(0.1)
    assert evidence['state'] == 'recorded' and not evidence['restart_safe'], evidence
    cleaned = supervisor.cleanup_retired_sockets('b' * 32)
    assert cleaned['state'] == 'cleaned' and not cleaned['restart_safe'], cleaned
    bridge = supervisor.close_retired_readonly_bridge('b' * 32)
    assert bridge['state'] == 'closed' and not bridge['restart_safe'], bridge
    print('RECOVERED_AND_RETIRED', flush=True)
finally:
    supervisor.close_observation()
    management.close_runtime_services()
'''
        with tempfile.TemporaryDirectory(prefix='hermes-process-recovery-') as directory:
            root = Path(directory)
            self.setup_root(root, readonly_mcp=True)
            owner = subprocess.Popen([sys.executable, '-B', '-c', owner_program, str(root), str(runtime)], cwd=workspace,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            leader_fd = None
            try:
                self.assertTrue(select.select([owner.stdout], [], [], 45)[0], '시험 감독기 준비 시간 초과')
                line = owner.stdout.readline()
                if not line:
                    _, stderr = owner.communicate(timeout=5)
                    self.fail('시험 감독기 기동 실패: ' + stderr[-2000:])
                identity = json.loads(line)
                leader_fd = os.pidfd_open(identity['pid'])
                if crash:
                    owner.kill()
                else:
                    owner.stdin.write('x')
                    owner.stdin.flush()
                _, stderr = owner.communicate(timeout=15)
                if not crash:
                    self.assertEqual(owner.returncode, 0, stderr[-2000:])
                self.assertFalse(select.select([leader_fd], [], [], 0)[0])
                result = subprocess.run([sys.executable, '-B', '-c', recovery_program, str(root), str(runtime)],
                                        cwd=workspace, capture_output=True, text=True, timeout=40)
                self.assertEqual(result.returncode, 0, result.stderr[-2500:])
                self.assertIn('RECOVERED_AND_RETIRED', result.stdout)
                self.assertTrue(select.select([leader_fd], [], [], 5)[0])
            finally:
                if owner.poll() is None:
                    owner.kill()
                    owner.communicate(timeout=5)
                if leader_fd is not None:
                    if not select.select([leader_fd], [], [], 0)[0]:
                        fields = Path(f"/proc/{identity['pid']}/stat").read_text().rpartition(') ')[2].split()
                        if fields[19] == identity['start'] and int(fields[2]) == identity['pid']:
                            os.killpg(identity['pid'], signal.SIGKILL)
                    os.close(leader_fd)

    def management(self, root):
        bindings = {name: bind_stored_management_service(lambda request: False, root / name)
                    for name in MANAGEMENT_SERVICE_ROUTES}
        hermes = HermesServiceManager(root / 'jobs', root / 'sessions')
        bindings['hermes-agent'] = bind_stored_management_service(hermes.handle_hermes_request, root / 'jobs')
        return ManagementServiceRuntime(bindings, lambda request: False, lambda: None)

    def setup_root(self, root, *, readonly_mcp=False):
        home = root / 'home'
        home.mkdir(mode=0o700)
        config = 'desktop: {auto_continue: {enabled: false}}\n'
        if readonly_mcp:
            config += ('mcp_servers:\n  slime-readonly:\n    enabled: true\n'
                       '    command: /runtime/.venv/bin/python\n'
                       '    args: [/control/slime-readonly-server.py]\n')
        (home / 'config.yaml').write_text(config)
        prepare_server_secret(root)
        (root / 'secrets/server-token').write_bytes(b'a' * 64 + b'\n')

    def test_existing_socket_path_is_preserved(self):
        with tempfile.TemporaryDirectory(prefix='hermes-supervisor-') as directory:
            root = Path(directory)
            self.setup_root(root)
            sockets = root / 'sockets'
            sockets.mkdir(mode=0o700)
            target = sockets / 'provision.sock'
            target.write_text('preserve')
            management = self.management(root)
            runtime = Path(__file__).resolve().parents[2] / '.local/hermes-agent-runtime'
            supervisor = IndependentRuntimeSupervisor(runtime, root, management, 8771)
            try:
                with patch('workflow.domains.hermes_agent.independent_supervisor.inspect_bubblewrap', return_value={'state': 'available'}), \
                     patch('workflow.domains.hermes_agent.independent_supervisor.inspect_independent_lock', return_value={'state': 'metadata_matched'}):
                    with self.assertRaises(OSError):
                        supervisor.start('a' * 32)
                self.assertEqual(target.read_text(), 'preserve')
                self.assertEqual(supervisor.registry.status()['state'], 'not_reserved')
            finally:
                supervisor.close_observation()
                management.close_runtime_services()

    def test_supervisor_starts_and_records_actual_sandbox_exit(self):
        self._check_supervisor(readonly_mcp=False)

    def test_supervisor_starts_with_gateway_mcp_bridge(self):
        self._check_supervisor(readonly_mcp=True)

    def test_supervisor_recovers_live_server_after_owner_closes(self):
        self._check_supervisor(readonly_mcp=False, recover=True)

    def test_supervisor_rejects_replaced_socket(self):
        self._check_supervisor(readonly_mcp=False, recover=True, replace_socket=True)

    def test_supervisor_recovers_gateway_mcp_bridge(self):
        self._check_supervisor(readonly_mcp=True, recover=True)

    def test_supervisor_preserves_existing_bridge_path_during_recovery(self):
        self._check_supervisor(readonly_mcp=True, recover=True, stale_bridge=True)

    def _check_supervisor(self, *, readonly_mcp, recover=False, replace_socket=False, stale_bridge=False):
        if not shutil.which('bwrap') or inspect_bubblewrap()['state'] != 'available':
            self.skipTest('현재 테스트 환경에서 bubblewrap을 사용할 수 없습니다.')
        runtime = Path(__file__).resolve().parents[2] / '.local/hermes-agent-runtime'
        if not (runtime.parent / 'hermes-independent/venv/bin/python').is_file():
            self.skipTest('독립 Hermes Python 환경이 없습니다.')
        with tempfile.TemporaryDirectory(prefix='hermes-supervisor-') as directory:
            root = Path(directory)
            self.setup_root(root, readonly_mcp=readonly_mcp)
            management = self.management(root)
            supervisor = IndependentRuntimeSupervisor(runtime, root, management, 8771)
            owned_process = None
            replacement = None
            try:
                with ThreadPoolExecutor(max_workers=1) as executor:
                    result = executor.submit(supervisor.start, 'a' * 32, readonly_mcp=readonly_mcp).result(timeout=50)
                self.assertEqual(result, {'state': 'prepared', 'reason': 'handoff_verified',
                                          'integration': 'not_connected', 'restart_safe': False})
                owned_process = supervisor.attempt.process
                if readonly_mcp:
                    self.assertTrue((root / 'sockets/readonly/slime-readonly.sock').exists())
                    with self.assertRaises(RuntimeError):
                        UnixRetirementHTTP(supervisor.rpc_path, 'wrong')('GET', '/api/slime/readonly-ready', None)
                with self.assertRaises(ValueError):
                    supervisor.start('b' * 32)
                events = []
                rpc = connect_unix_hermes(supervisor.rpc_path, 'a' * 64, events.append, timeout=5)
                try:
                    self.assertEqual(rpc.call('gateway.ping', {}), {'ok': True})
                finally:
                    rpc.close()
                if recover:
                    supervisor.close_observation()
                    self.assertIsNone(owned_process.poll())
                    if readonly_mcp:
                        management.close_runtime_services()
                        bridge_path = root / 'sockets/readonly/slime-readonly.sock'
                        self.assertFalse(bridge_path.exists())
                        if stale_bridge:
                            bridge_path.write_text('preserve')
                        management = self.management(root)
                    if replace_socket:
                        path = root / 'sockets/rpc.sock'
                        path.unlink()
                        replacement = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                        replacement.bind(str(path))
                        path.chmod(0o600)
                        replacement.listen(1)
                    supervisor = IndependentRuntimeSupervisor(runtime, root, management, 8771)
                    recovered = supervisor.recover()
                    if replace_socket or stale_bridge:
                        self.assertEqual(recovered, {'state': 'unconfirmed', 'reason': 'socket_identity' if replace_socket else 'mcp_bridge_conflict',
                                                     'restart_safe': False})
                        if stale_bridge:
                            self.assertEqual(bridge_path.read_text(), 'preserve')
                        self.assertIsNone(owned_process.poll())
                        return
                    self.assertEqual(recovered, {'state': 'observed_live', 'integration': 'not_connected', 'restart_safe': False})
                    self.assertIsNone(supervisor.attempt.process)
                attempt = supervisor.attempt
                self.assertEqual(supervisor.cleanup_retired_sockets('b' * 32)['state'], 'unconfirmed')
                self.assertEqual(supervisor.close_retired_readonly_bridge('b' * 32)['state'], 'unconfirmed')
                with self.assertRaises(ValueError):
                    supervisor.request_retirement('b' * 32, timeout=0)
                admission = IndependentAdmission(supervisor.registry.db)
                admission.admit('c' * 32, 'fixture-123', 'd' * 64)
                waiting = supervisor.request_retirement('b' * 32)
                self.assertEqual(waiting, {'state': 'waiting', 'unresolved': 1, 'restart_safe': False})
                self.assertIsNone(owned_process.poll())
                self.assertEqual(supervisor.cancel_retirement('b' * 32), {'state': 'open', 'unresolved': 1})
                admission.admit('e' * 32, 'fixture-456', 'f' * 64)
                admission.record_terminal('e' * 32, 'fixture-456', 'cancelled')
                admission.record_terminal('c' * 32, 'fixture-123', 'cancelled')
                stopped = supervisor.request_retirement('b' * 32, timeout=5)
                self.assertEqual(stopped['state'], 'cleanup_unverified')
                owned_process.wait(timeout=10)
                deadline = time.monotonic() + 10
                while True:
                    evidence = supervisor.observe_retirement('b' * 32)
                    if evidence['state'] == 'recorded' or time.monotonic() >= deadline:
                        break
                    time.sleep(0.05)
                self.assertFalse(evidence['restart_safe'])
                self.assertFalse(evidence['external_cleanup_verified'])
                cleaned = supervisor.cleanup_retired_sockets('b' * 32)
                self.assertEqual(cleaned, {'state': 'cleaned', 'duplicate': False, 'restart_safe': False})
                self.assertFalse((root / 'sockets/provision.sock').exists())
                self.assertFalse((root / 'sockets/rpc.sock').exists())
                self.assertTrue(supervisor.cleanup_retired_sockets('b' * 32)['duplicate'])
                if readonly_mcp:
                    with patch('workflow.domains.hermes_agent.independent_supervisor.os.fsync', side_effect=OSError('fixture sync error')):
                        self.assertEqual(supervisor.close_retired_readonly_bridge('b' * 32)['state'], 'unconfirmed')
                bridge = supervisor.close_retired_readonly_bridge('b' * 32)
                self.assertEqual(bridge['state'], 'closed' if readonly_mcp else 'not_used')
                self.assertFalse(bridge['restart_safe'])
                if readonly_mcp:
                    self.assertTrue(bridge['duplicate'])
                    self.assertFalse((root / 'sockets/readonly/slime-readonly.sock').exists())
                    self.assertTrue(supervisor.close_retired_readonly_bridge('b' * 32)['duplicate'])
            finally:
                if replacement is not None:
                    replacement.close()
                if owned_process is not None and owned_process.poll() is None:
                    os.killpg(owned_process.pid, signal.SIGKILL)
                    owned_process.wait(timeout=5)
                supervisor.close_observation()
                management.close_runtime_services()
