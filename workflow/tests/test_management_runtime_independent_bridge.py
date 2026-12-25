import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from workflow.common.management_gateway import MANAGEMENT_SERVICE_ROUTES
from workflow.common.management_runtime import ManagementServiceRuntime, bind_stored_management_service
from workflow.domains.hermes_agent.service import HermesServiceManager


class ManagementRuntimeIndependentBridgeTests(unittest.TestCase):
    def test_explicit_stop_checks_identity_and_keeps_other_services_open(self):
        with tempfile.TemporaryDirectory(prefix='hermes-runtime-bridge-') as directory:
            root = Path(directory)
            bridge_dir = root / 'readonly'
            bridge_dir.mkdir(mode=0o700)
            bindings = {name: bind_stored_management_service(Mock(return_value=True), root / name)
                        for name in MANAGEMENT_SERVICE_ROUTES}
            cleanup = Mock()
            runtime = ManagementServiceRuntime(bindings, Mock(), cleanup)
            path = runtime.start_independent_readonly_bridge(bridge_dir, 8771)
            self.assertEqual(runtime.start_independent_readonly_bridge(bridge_dir, 8771), path)
            with self.assertRaises(ValueError):
                runtime.start_independent_readonly_bridge(bridge_dir, 8772)
            parent, sock = bridge_dir.lstat(), path.lstat()
            identity = {'device': parent.st_dev, 'inode': parent.st_ino,
                        'socket_device': sock.st_dev, 'socket_inode': sock.st_ino}
            with self.assertRaises(ValueError):
                runtime.stop_independent_readonly_bridge(bridge_dir, 8771, {**identity, 'socket_inode': sock.st_ino + 1})
            self.assertTrue(path.exists())
            self.assertEqual(runtime.stop_independent_readonly_bridge(bridge_dir, 8771, identity), {'state': 'closed', 'duplicate': False})
            self.assertEqual(runtime.stop_independent_readonly_bridge(bridge_dir, 8771, identity), {'state': 'closed', 'duplicate': True})
            self.assertFalse(path.exists())
            cleanup.assert_not_called()
            with self.assertRaises(RuntimeError):
                runtime.start_independent_readonly_bridge(bridge_dir, 8771)
            runtime.close_runtime_services()
            cleanup.assert_called_once()

    def test_running_request_prevents_bridge_close_and_replacement(self):
        from workflow.domains.hermes_agent import readonly_mcp_bridge as bridge
        with tempfile.TemporaryDirectory(prefix='hermes-runtime-bridge-') as directory:
            root = Path(directory)
            bridge_dir = root / 'readonly'
            bridge_dir.mkdir(mode=0o700)
            bindings = {name: bind_stored_management_service(Mock(return_value=True), root / name)
                        for name in MANAGEMENT_SERVICE_ROUTES}
            runtime = ManagementServiceRuntime(bindings, Mock(), Mock())
            started, release, stopped = threading.Event(), threading.Event(), threading.Event()
            def dispatch(command, payload):
                started.set()
                if not release.wait(10):
                    raise RuntimeError('fixture timeout')
                return {'ok': True}
            original_serve = bridge.serve_readonly_connections
            def serve(*args):
                try:
                    original_serve(*args)
                finally:
                    stopped.set()
            with patch.object(bridge, 'gateway_inprocess_readonly_dispatch', return_value=dispatch), \
                 patch.object(bridge, 'serve_readonly_connections', side_effect=serve):
                path = runtime.start_independent_readonly_bridge(bridge_dir, 8771)
                parent, sock = bridge_dir.lstat(), path.lstat()
                identity = {'device': parent.st_dev, 'inode': parent.st_ino,
                            'socket_device': sock.st_dev, 'socket_inode': sock.st_ino}
                client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                try:
                    client.settimeout(5)
                    client.connect(str(path))
                    client.sendall(b'{"command":"hermes-service-registration","payload":{}}\n')
                    self.assertTrue(started.wait(3))
                    self.assertEqual(runtime.stop_independent_readonly_bridge(bridge_dir, 8771, identity), {'state': 'waiting'})
                    # 대기 중에도 최초 종료 요청과 같은 소켓만 정리를 이어갈 수 있다.
                    changed_socket_identity = {**identity, 'socket_inode': identity['socket_inode'] + 1}
                    with self.assertRaisesRegex(ValueError, '종료 대상이 다릅니다'):
                        runtime.stop_independent_readonly_bridge(bridge_dir, 8771, changed_socket_identity)
                    self.assertEqual(runtime.stop_independent_readonly_bridge(bridge_dir, 8771, identity), {'state': 'waiting'})
                    self.assertTrue(path.exists())
                    with self.assertRaises(RuntimeError):
                        runtime.start_independent_readonly_bridge(bridge_dir, 8771)
                    with self.assertRaises(BlockingIOError):
                        with bridge.open_managed_readonly_bridge(bridge_dir, dispatch):
                            pass
                    release.set()
                    self.assertEqual(json.loads(client.recv(4096))['result'], {'ok': True})
                    self.assertTrue(stopped.wait(5))
                    runtime._independent_bridge_pending[1].active.thread.join(timeout=3)
                    with patch.object(bridge.os, 'fsync', side_effect=OSError('fixture sync failure')):
                        with self.assertRaises(OSError):
                            runtime.stop_independent_readonly_bridge(bridge_dir, 8771, identity)
                    self.assertFalse(path.exists())
                    with self.assertRaises(BlockingIOError):
                        with bridge.open_managed_readonly_bridge(bridge_dir, dispatch):
                            pass
                    self.assertEqual(runtime.stop_independent_readonly_bridge(bridge_dir, 8771, identity), {'state': 'closed', 'duplicate': False})
                    self.assertEqual(runtime.stop_independent_readonly_bridge(bridge_dir, 8771, identity), {'state': 'closed', 'duplicate': True})
                finally:
                    release.set()
                    client.close()
                    if runtime._independent_bridge is not None:
                        runtime.close_runtime_services()
                    self.assertTrue(stopped.wait(5))
                    if runtime._independent_bridge_pending is not None:
                        runtime._independent_bridge_pending[1].active.thread.join(timeout=3)
                        runtime.stop_independent_readonly_bridge(bridge_dir, 8771, identity)
                    runtime.close_runtime_services()

    def test_explicit_stop_preserves_replaced_path(self):
        with tempfile.TemporaryDirectory(prefix='hermes-runtime-bridge-') as directory:
            root = Path(directory)
            bridge_dir = root / 'readonly'
            bridge_dir.mkdir(mode=0o700)
            bindings = {name: bind_stored_management_service(Mock(return_value=True), root / name)
                        for name in MANAGEMENT_SERVICE_ROUTES}
            runtime = ManagementServiceRuntime(bindings, Mock(), Mock())
            path = runtime.start_independent_readonly_bridge(bridge_dir, 8771)
            parent, sock = bridge_dir.lstat(), path.lstat()
            identity = {'device': parent.st_dev, 'inode': parent.st_ino,
                        'socket_device': sock.st_dev, 'socket_inode': sock.st_ino}
            path.unlink()
            path.write_text('preserve')
            with self.assertRaises(ValueError):
                runtime.stop_independent_readonly_bridge(bridge_dir, 8771, identity)
            runtime.close_runtime_services()
            self.assertEqual(path.read_text(), 'preserve')

    def test_supervisor_uses_fixed_workspace_without_starting(self):
        with tempfile.TemporaryDirectory(prefix='hermes-runtime-supervisor-') as directory:
            root = Path(directory)
            bindings = {name: bind_stored_management_service(Mock(return_value=True), root / name)
                        for name in MANAGEMENT_SERVICE_ROUTES}
            runtime = ManagementServiceRuntime(bindings, Mock(), Mock())
            with patch('workflow.common.management_environment.WORKFLOW_ROOT_DIRECTORY', root):
                supervisor = runtime.independent_supervisor(8771)
                self.assertEqual(supervisor.root, root / '.local/hermes-independent')
                self.assertEqual(supervisor.runtime, root / '.local/hermes-agent-runtime')
                self.assertIs(runtime.independent_supervisor(8771), supervisor)
                with self.assertRaises(ValueError):
                    runtime.independent_supervisor(8772)
                self.assertFalse((root / '.local').exists())
                runtime.close_runtime_services()
                with self.assertRaises(RuntimeError):
                    runtime.independent_supervisor(8771)

    def test_bridge_cleanup_failure_still_closes_runtime_services(self):
        with tempfile.TemporaryDirectory(prefix='hermes-runtime-bridge-') as directory:
            root = Path(directory)
            bindings = {name: bind_stored_management_service(Mock(return_value=True), root / name)
                        for name in MANAGEMENT_SERVICE_ROUTES}
            cleanup = Mock()
            runtime = ManagementServiceRuntime(bindings, Mock(), cleanup)
            context = Mock()
            context.__enter__ = Mock(return_value=root / 'slime-readonly.sock')
            context.__exit__ = Mock(side_effect=RuntimeError('fixture active request'))
            with patch('workflow.domains.hermes_agent.readonly_mcp_bridge.open_managed_readonly_bridge', return_value=context):
                runtime.start_independent_readonly_bridge(root, 8771)
                with self.assertRaises(RuntimeError):
                    runtime.close_runtime_services()
            cleanup.assert_called_once()
            runtime.close_runtime_services()
            cleanup.assert_called_once()

    def test_bridge_is_opt_in_dispatches_and_closes_with_runtime(self):
        with tempfile.TemporaryDirectory(prefix='hermes-runtime-bridge-') as directory:
            root = Path(directory)
            manager = HermesServiceManager(root / 'jobs', root / 'sessions')
            bindings = {name: bind_stored_management_service(Mock(return_value=True), root / name)
                        for name in MANAGEMENT_SERVICE_ROUTES}
            bindings['hermes-agent'] = bind_stored_management_service(manager.handle_hermes_request, root / 'jobs')
            cleanup = Mock()
            runtime = ManagementServiceRuntime(bindings, Mock(), cleanup)
            bridge_dir = root / 'readonly'
            bridge_dir.mkdir(mode=0o700)
            path = bridge_dir / 'slime-readonly.sock'
            self.assertFalse(path.exists())
            self.assertEqual(runtime.start_independent_readonly_bridge(bridge_dir, 8771), path)
            self.assertEqual(runtime.start_independent_readonly_bridge(bridge_dir, 8771), path)
            with self.assertRaises(ValueError):
                runtime.start_independent_readonly_bridge(bridge_dir, 8772)
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                client.settimeout(5)
                client.connect(str(path))
                client.sendall(b'{"command":"hermes-service-registration","payload":{"query":"hermes","limit":1}}\n')
                response = b''
                while not response.endswith(b'\n'):
                    response += client.recv(65536)
            self.assertGreater(json.loads(response)['result']['total'], 0)
            runtime.close_runtime_services()
            runtime.close_runtime_services()
            self.assertFalse(path.exists())
            cleanup.assert_called_once()
            with self.assertRaises(RuntimeError):
                runtime.start_independent_readonly_bridge(bridge_dir, 8771)
            self.assertFalse((root / 'jobs').exists())

    def test_existing_path_is_preserved(self):
        with tempfile.TemporaryDirectory(prefix='hermes-runtime-bridge-') as directory:
            root = Path(directory)
            bridge_dir = root / 'readonly'
            bridge_dir.mkdir(mode=0o700)
            path = bridge_dir / 'slime-readonly.sock'
            path.write_text('preserve')
            bindings = {name: bind_stored_management_service(Mock(return_value=True), root / name)
                        for name in MANAGEMENT_SERVICE_ROUTES}
            cleanup = Mock()
            runtime = ManagementServiceRuntime(bindings, Mock(), cleanup)
            with self.assertRaises(OSError):
                runtime.start_independent_readonly_bridge(bridge_dir, 8771)
            self.assertEqual(path.read_text(), 'preserve')
            runtime.close_runtime_services()
            cleanup.assert_called_once()
