"""서버를 실행하지 않고 준비 단계별 실패와 정리 순서를 확인한다."""
import os
import sys
from unittest import TestCase
from unittest.mock import Mock, patch

from workflow.domains.hermes_agent import independent_sandbox_entry as sandbox_entry_module


class SandboxEntryLifecycleTests(TestCase):
    def setUp(self):
        self.asgi_server_mock = Mock(started=True, should_exit=False)
        self.provision_socket_mock = Mock()
        self.relay_module_mock = Mock()
        self.asgi_worker_thread = self.enterContext(patch.object(sandbox_entry_module.threading, 'Thread')).return_value
        self.asgi_worker_thread.is_alive.return_value = False
        self.enterContext(patch.object(sandbox_entry_module.signal, 'signal'))
        self.verify_readonly_bridge = self.enterContext(patch.object(sandbox_entry_module, '_verify_readonly_bridge'))
        self.mcp_lifecycle_module = Mock()
        self.enterContext(patch.dict(sys.modules, {'tools.mcp_tool_lifecycle': self.mcp_lifecycle_module}))

    def _run_entry_lifecycle(self):
        sandbox_entry_module._serve_until_shutdown(
            self.asgi_server_mock, Mock(), True, self.provision_socket_mock, Mock(), self.relay_module_mock
        )

    def _assert_startup_stopped(self):
        self.assertTrue(self.asgi_server_mock.should_exit)
        self.asgi_worker_thread.join.assert_called_once_with(15)
        self.relay_module_mock.serve_unix_to_loopback.assert_not_called()

    def test_backend_start_failure_skips_mcp_discovery(self):
        self.asgi_server_mock.started = False
        with self.assertRaises(RuntimeError):
            self._run_entry_lifecycle()
        self._assert_startup_stopped()
        self.verify_readonly_bridge.assert_not_called()
        self.mcp_lifecycle_module.shutdown_mcp_servers.assert_not_called()
        self.provision_socket_mock.sendall.assert_not_called()

    def test_bridge_failure_stops_backend_and_mcp_without_ready_signal(self):
        self.verify_readonly_bridge.side_effect = RuntimeError()
        with self.assertRaises(RuntimeError):
            self._run_entry_lifecycle()
        self._assert_startup_stopped()
        self.mcp_lifecycle_module.shutdown_mcp_servers.assert_called_once_with()
        self.provision_socket_mock.sendall.assert_not_called()

    def test_lost_ready_connection_stops_backend_and_mcp(self):
        self.provision_socket_mock.sendall.side_effect = BrokenPipeError()
        with self.assertRaises(BrokenPipeError):
            self._run_entry_lifecycle()
        self._assert_startup_stopped()
        self.provision_socket_mock.sendall.assert_called_once_with(b'R')
        self.mcp_lifecycle_module.shutdown_mcp_servers.assert_called_once_with()

    def test_failed_import_removes_secret_path_and_closes_descriptor(self):
        secret_file_descriptor = os.open(os.devnull, os.O_RDONLY)
        with patch.dict(os.environ), patch.dict(sys.modules, {'hermes_cli.web_server': None}):
            with self.assertRaises(ImportError):
                sandbox_entry_module._import_authenticated_server(secret_file_descriptor)
            self.assertNotIn('HERMES_DASHBOARD_SESSION_TOKEN', os.environ)
        with self.assertRaises(OSError):
            os.fstat(secret_file_descriptor)

    def test_invalid_readonly_settings_are_rejected(self):
        for invalid_mcp_settings in (
            {'unexpected': {}}, {'slime-readonly': {'enabled': 1}}, {'slime-readonly': {'enabled': True}},
        ):
            with self.subTest(settings=invalid_mcp_settings), self.assertRaises(RuntimeError):
                sandbox_entry_module.validate_readonly_mcp_config({'mcp_servers': invalid_mcp_settings})
