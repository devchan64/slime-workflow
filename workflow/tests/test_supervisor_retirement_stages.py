"""종료 신호를 보내지 않고 감독기의 단계별 중단 조건을 확인한다."""
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from workflow.domains.hermes_agent.independent_supervisor import IndependentRuntimeSupervisor


class SupervisorRetirementStages(TestCase):
    def setUp(self):
        temporary_runtime_root = Path(self.enterContext(TemporaryDirectory()))
        self.registry_database_connection = sqlite3.connect(':memory:')
        self.addCleanup(self.registry_database_connection.close)
        self.current_drain_id = 'b' * 32
        self.current_runtime_supervisor = IndependentRuntimeSupervisor(
            temporary_runtime_root / 'runtime', temporary_runtime_root, None, 8771
        )
        self.current_runtime_supervisor.registry = SimpleNamespace(db=self.registry_database_connection)
        self.current_runtime_supervisor.attempt = object()
        self.current_runtime_supervisor._launch_id = 'a' * 32
        self.current_runtime_supervisor.request_retirement = Mock(return_value={'state': 'stop_requested'})
        self.current_runtime_supervisor.observe_retirement = Mock(return_value={'state': 'recorded'})
        self.current_runtime_supervisor.cleanup_retired_sockets = Mock(return_value={'state': 'cleaned'})
        self.current_runtime_supervisor.close_retired_readonly_bridge = Mock(return_value={'state': 'not_used'})

    def test_pending_admission_returns_unresolved_count_without_observation(self):
        runtime_under_test = self.current_runtime_supervisor
        runtime_under_test.request_retirement.return_value = {'state': 'waiting', 'unresolved': 2}
        self.assertEqual(runtime_under_test.advance_retirement(self.current_drain_id, timeout=7), {
            'state': 'waiting', 'phase': 'admission', 'unresolved': 2, 'restart_safe': False,
        })
        runtime_under_test.request_retirement.assert_called_once_with(self.current_drain_id, timeout=7)
        runtime_under_test.observe_retirement.assert_not_called()

    def test_registry_failure_does_not_trigger_first_stop(self):
        self.registry_database_connection.close()
        runtime_under_test = self.current_runtime_supervisor
        self.assertEqual(runtime_under_test.advance_retirement(self.current_drain_id), {
            'state': 'unconfirmed', 'phase': 'retirement', 'restart_safe': False,
        })
        runtime_under_test.request_retirement.assert_not_called()

    def test_resume_cleanup_requires_exit_evidence_before_sockets_and_bridge(self):
        runtime_under_test = self.current_runtime_supervisor
        self.registry_database_connection.execute('CREATE TABLE independent_retirement (drain_id TEXT, state TEXT)')
        self.registry_database_connection.execute(
            'INSERT INTO independent_retirement VALUES (?, ?)', (self.current_drain_id, 'cleanup_unverified')
        )
        runtime_under_test.observe_retirement.return_value = {'state': 'cleanup_unverified'}
        self.assertEqual(runtime_under_test.advance_retirement(self.current_drain_id), {
            'state': 'waiting', 'phase': 'namespace', 'restart_safe': False,
        })
        runtime_under_test.cleanup_retired_sockets.assert_not_called()
        runtime_under_test.observe_retirement.return_value = {'state': 'recorded'}
        runtime_under_test.cleanup_retired_sockets.return_value = {'state': 'unconfirmed'}
        self.assertEqual(runtime_under_test.advance_retirement(self.current_drain_id), {
            'state': 'unconfirmed', 'phase': 'sockets', 'restart_safe': False,
        })
        runtime_under_test.close_retired_readonly_bridge.assert_not_called()
        runtime_under_test.cleanup_retired_sockets.return_value = {'state': 'cleaned'}
        self.assertEqual(runtime_under_test.advance_retirement(self.current_drain_id), {
            'state': 'retired', 'external_cleanup_verified': False, 'restart_safe': False,
        })
        runtime_under_test.request_retirement.assert_not_called()
