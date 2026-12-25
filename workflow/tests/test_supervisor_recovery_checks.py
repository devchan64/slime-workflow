"""별도 서버를 기동하지 않고 복구 중 자원 소유권과 실패 처리를 확인한다."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from workflow.domains.hermes_agent import independent_rpc, independent_retirement
from workflow.domains.hermes_agent import independent_supervisor as supervisor_runtime_module


class SupervisorRecoveryChecks(TestCase):
    def setUp(self):
        temporary_runtime_root = Path(self.enterContext(TemporaryDirectory()))
        self.current_runtime_supervisor = supervisor_runtime_module.IndependentRuntimeSupervisor(
            temporary_runtime_root / 'runtime', temporary_runtime_root, None, 8771
        )
        self.addCleanup(self.current_runtime_supervisor.close_observation)
        self.gateway_socket_path = temporary_runtime_root / 'sockets/rpc.sock'
        self.gateway_socket_path.parent.mkdir()
        self.gateway_socket_path.touch()
        original_socket_stat = self.gateway_socket_path.lstat()
        self.process_identity_proof = Mock()
        self.process_identity_proof.matches.return_value = True
        self.process_identity_proof.alive.return_value = True
        registry_context_factory = self.enterContext(
            patch.object(supervisor_runtime_module, 'open_private_process_registry')
        )
        process_registry_mock = registry_context_factory.return_value.__enter__.return_value
        process_registry_mock.recover_with_endpoint.return_value = (
            'a' * 32, {'worker_pgid': 42}, self.process_identity_proof,
            {'device': original_socket_stat.st_dev, 'inode': original_socket_stat.st_ino,
             'readonly_mcp': False},
        )
        self.enterContext(patch.object(supervisor_runtime_module, 'inspect_independent_lock',
                                       return_value={'state': 'metadata_matched'}))
        self.enterContext(patch.object(supervisor_runtime_module, '_runtime_binding', return_value={}))
        self.enterContext(patch.object(supervisor_runtime_module, '_read_supervisor_token', return_value='fixture'))
        self.enterContext(patch.object(independent_retirement, 'UnixRetirementHTTP'))
        self.enterContext(patch.object(independent_rpc, 'validate_private_unix_socket'))
        self.gateway_rpc_client = self.enterContext(patch.object(independent_rpc, 'connect_unix_hermes')).return_value
        self.gateway_rpc_client.call.return_value = {'ok': True}

    def test_success_transfers_identity_until_observation_closes(self):
        self.assertEqual(self.current_runtime_supervisor.recover(), {
            'state': 'observed_live', 'integration': 'not_connected', 'restart_safe': False,
        })
        self.gateway_rpc_client.call.assert_called_once_with('gateway.ping', {})
        self.gateway_rpc_client.close.assert_called_once_with()
        self.process_identity_proof.close.assert_not_called()
        self.current_runtime_supervisor.close_observation()
        self.process_identity_proof.close.assert_called_once_with()

    def test_socket_replaced_during_ping_blocks_recovery(self):
        def replace_socket_during_ping(*_gateway_call_arguments):
            self.gateway_socket_path.rename(self.gateway_socket_path.with_suffix('.old'))
            self.gateway_socket_path.touch()
            return {'ok': True}

        self.gateway_rpc_client.call.side_effect = replace_socket_during_ping
        self.assertEqual(self.current_runtime_supervisor.recover(), {
            'state': 'unconfirmed', 'reason': 'socket_or_process_changed', 'restart_safe': False,
        })
        self.process_identity_proof.close.assert_called_once_with()
        self.gateway_rpc_client.close.assert_called_once_with()

    def test_ping_exception_releases_connection_and_proof(self):
        self.gateway_rpc_client.call.side_effect = OSError()
        self.assertEqual(self.current_runtime_supervisor.recover(), {
            'state': 'unconfirmed', 'reason': 'recovery_failed', 'restart_safe': False,
        })
        self.gateway_rpc_client.close.assert_called_once_with()
        self.process_identity_proof.close.assert_called_once_with()

    def test_failed_ping_keeps_admission_closed_during_cancellation(self):
        from workflow.domains.hermes_agent.independent_admission import IndependentAdmission

        self.current_runtime_supervisor.recover()
        recover_registered_endpoint = self.current_runtime_supervisor.registry.recover_with_endpoint
        registered_launch_id, saved_process_record, original_identity_proof, saved_socket_endpoint = (
            recover_registered_endpoint.return_value
        )
        cancellation_identity_proof = Mock()
        cancellation_identity_proof.binding.return_value = original_identity_proof.binding()
        cancellation_identity_proof.matches.return_value = True
        recover_registered_endpoint.return_value = (
            registered_launch_id, saved_process_record, cancellation_identity_proof, saved_socket_endpoint,
        )
        self.gateway_rpc_client.call.return_value = {'ok': False}
        with patch.object(IndependentAdmission, 'cancel_drain') as cancel_pending_drain:
            self.assertEqual(self.current_runtime_supervisor.cancel_retirement('b' * 32), {
                'state': 'unconfirmed', 'reason': 'server_not_ready',
            })
            cancel_pending_drain.assert_not_called()
        cancellation_identity_proof.close.assert_called_once_with()
        original_identity_proof.close.assert_not_called()
