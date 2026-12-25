"""실제 브리지를 중단하지 않고 종료 전후의 증거와 재시도 동작을 확인한다."""
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from workflow.domains.hermes_agent.independent_admission import IndependentAdmission
from workflow.domains.hermes_agent.independent_supervisor import IndependentRuntimeSupervisor
from workflow.domains.hermes_agent.readonly_mcp_bridge import READONLY_BRIDGE_SOCKET_NAME


class SupervisorBridgeExitTests(TestCase):
    def setUp(self):
        temporary_runtime_root = Path(self.enterContext(TemporaryDirectory()))
        self.readonly_bridge_directory = temporary_runtime_root / 'sockets/readonly'
        self.readonly_bridge_directory.mkdir(parents=True)
        bridge_directory_stat = self.readonly_bridge_directory.stat()
        self.current_drain_id = 'b' * 32
        current_launch_id = 'a' * 32
        sandbox_process_binding = 'c' * 64
        saved_endpoint_data = {'readonly_mcp': True, 'bridge_directory': {
            'device': bridge_directory_stat.st_dev, 'inode': bridge_directory_stat.st_ino,
            'socket_device': 5, 'socket_inode': 6,
        }}
        self.registry_database_connection = sqlite3.connect(':memory:')
        self.addCleanup(self.registry_database_connection.close)
        IndependentAdmission(self.registry_database_connection).begin_drain(self.current_drain_id)
        self.registry_database_connection.executescript("""
            CREATE TABLE independent_process_registry (
                singleton INTEGER PRIMARY KEY, launch_id TEXT, state TEXT, sandbox_json TEXT, endpoint_json TEXT
            );
            CREATE TABLE independent_namespace_exit (launch_id TEXT, drain_id TEXT, server_sha256 TEXT);
        """)
        with self.registry_database_connection:
            self.registry_database_connection.execute(
                'INSERT INTO independent_process_registry VALUES (1, ?, ?, ?, ?)',
                (current_launch_id, 'owned', json.dumps({'binding': sandbox_process_binding}), json.dumps(saved_endpoint_data)),
            )
            self.registry_database_connection.execute(
                'INSERT INTO independent_namespace_exit VALUES (?, ?, ?)',
                (current_launch_id, self.current_drain_id, sandbox_process_binding),
            )
        management_runtime_mock = Mock()
        self.stop_readonly_bridge = management_runtime_mock.stop_independent_readonly_bridge
        self.stop_readonly_bridge.return_value = {'state': 'closed', 'duplicate': False}
        self.current_runtime_supervisor = IndependentRuntimeSupervisor(
            temporary_runtime_root / 'runtime', temporary_runtime_root, management_runtime_mock, 8771
        )
        self.current_runtime_supervisor.registry = SimpleNamespace(db=self.registry_database_connection)
        self.current_runtime_supervisor._launch_id = current_launch_id

    def _assert_exit_not_recorded(self):
        self.assertEqual(self.current_runtime_supervisor.close_retired_readonly_bridge(self.current_drain_id), {
            'state': 'unconfirmed', 'reason': 'mcp_bridge_cleanup', 'restart_safe': False,
        })
        self.assertIsNone(self.registry_database_connection.execute(
            "SELECT 1 FROM sqlite_master WHERE name='independent_bridge_exit'"
        ).fetchone())

    def test_endpoint_change_during_stop_prevents_exit_record(self):
        def replace_registered_endpoint(*_bridge_stop_arguments):
            self.assertFalse(self.registry_database_connection.in_transaction)
            with self.registry_database_connection:
                self.registry_database_connection.execute(
                    'UPDATE independent_process_registry SET endpoint_json=?', (json.dumps({'readonly_mcp': False}),)
                )
            return {'state': 'closed', 'duplicate': False}

        self.stop_readonly_bridge.side_effect = replace_registered_endpoint
        self._assert_exit_not_recorded()
        self.stop_readonly_bridge.assert_called_once()

    def test_remaining_socket_path_prevents_exit_record(self):
        remaining_socket_path = self.readonly_bridge_directory / READONLY_BRIDGE_SOCKET_NAME
        remaining_socket_path.touch()
        self._assert_exit_not_recorded()
        self.assertTrue(remaining_socket_path.exists())

    def test_duplicate_close_preserves_one_exit_record(self):
        for duplicate_close_request in (False, True):
            self.stop_readonly_bridge.return_value = {'state': 'closed', 'duplicate': duplicate_close_request}
            self.assertEqual(self.current_runtime_supervisor.close_retired_readonly_bridge(self.current_drain_id), {
                'state': 'closed', 'duplicate': duplicate_close_request, 'restart_safe': False,
            })
        self.assertEqual(self.registry_database_connection.execute(
            'SELECT drain_id FROM independent_bridge_exit'
        ).fetchall(), [(self.current_drain_id,)])

    def test_missing_binding_blocks_stop(self):
        with self.registry_database_connection:
            self.registry_database_connection.execute("UPDATE independent_process_registry SET sandbox_json='{}'")
        self._assert_exit_not_recorded()
        self.stop_readonly_bridge.assert_not_called()
