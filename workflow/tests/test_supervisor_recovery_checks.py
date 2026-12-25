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
        self.management_runtime_mock = Mock()
        self.current_runtime_supervisor = supervisor_runtime_module.IndependentRuntimeSupervisor(
            temporary_runtime_root / 'runtime', temporary_runtime_root, self.management_runtime_mock, 8771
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
        self.process_registry_mock = registry_context_factory.return_value.__enter__.return_value
        self.process_registry_mock.recover_with_endpoint.return_value = (
            'a' * 32, {'worker_pgid': 42}, self.process_identity_proof,
            {'device': original_socket_stat.st_dev, 'inode': original_socket_stat.st_ino,
             'readonly_mcp': False},
        )
        self.enterContext(patch.object(supervisor_runtime_module, 'inspect_independent_lock',
                                       return_value={'state': 'metadata_matched'}))
        self.enterContext(patch.object(supervisor_runtime_module, '_runtime_binding', return_value={}))
        self.enterContext(patch.object(supervisor_runtime_module, '_read_supervisor_token', return_value='fixture'))
        self.server_status_query = self.enterContext(
            patch.object(independent_retirement, 'UnixRetirementHTTP')
        ).return_value
        self.server_status_query.return_value = {'ok': True}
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

    def _prepare_retirement_cancellation(self):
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
        return cancellation_identity_proof

    def test_failed_ping_keeps_admission_closed_during_cancellation(self):
        from workflow.domains.hermes_agent.independent_admission import IndependentAdmission

        cancellation_identity_proof = self._prepare_retirement_cancellation()
        self.gateway_rpc_client.call.return_value = {'ok': False}
        with patch.object(IndependentAdmission, 'cancel_drain') as cancel_pending_drain:
            self.assertEqual(self.current_runtime_supervisor.cancel_retirement('b' * 32), {
                'state': 'unconfirmed', 'reason': 'server_not_ready',
            })
            cancel_pending_drain.assert_not_called()
        cancellation_identity_proof.close.assert_called_once_with()
        self.process_identity_proof.close.assert_not_called()

    def _register_readonly_bridge(self):
        readonly_bridge_directory = self.gateway_socket_path.parent / 'readonly'
        readonly_bridge_directory.mkdir(mode=0o700)
        bridge_directory_stat = readonly_bridge_directory.lstat()
        registered_endpoint_data = self.process_registry_mock.recover_with_endpoint.return_value[-1]
        registered_endpoint_data.update(readonly_mcp=True, bridge_directory={
            'device': bridge_directory_stat.st_dev, 'inode': bridge_directory_stat.st_ino,
            'socket_device': 11, 'socket_inode': 22,
        })
        return readonly_bridge_directory

    def test_unexpected_file_blocks_bridge_recovery(self):
        unexpected_bridge_file = self._register_readonly_bridge() / 'unexpected'
        unexpected_bridge_file.touch()
        self.assertEqual(self.current_runtime_supervisor.recover(), {
            'state': 'unconfirmed', 'reason': 'mcp_bridge_conflict', 'restart_safe': False,
        })
        self.assertTrue(unexpected_bridge_file.exists())
        self.management_runtime_mock.start_independent_readonly_bridge.assert_not_called()
        self.process_registry_mock.update_bridge_socket.assert_not_called()
        self.process_identity_proof.close.assert_called_once_with()

    def test_failed_bridge_health_preserves_registry(self):
        self._register_readonly_bridge()
        self.server_status_query.side_effect = [{'ok': True}, {'ok': False}]
        self.assertEqual(self.current_runtime_supervisor.recover(), {
            'state': 'unconfirmed', 'reason': 'mcp_bridge_unconfirmed', 'restart_safe': False,
        })
        self.process_registry_mock.update_bridge_socket.assert_not_called()
        self.process_identity_proof.close.assert_called_once_with()

    def test_verified_bridge_updates_registered_socket(self):
        readonly_bridge_directory = self._register_readonly_bridge()
        start_readonly_bridge = self.management_runtime_mock.start_independent_readonly_bridge
        self.assertEqual(self.current_runtime_supervisor.recover()['state'], 'observed_live')
        start_readonly_bridge.assert_called_once_with(
            readonly_bridge_directory, 8771, stale_expected={'device': 11, 'inode': 22}
        )
        self.server_status_query.assert_called_with('GET', '/api/slime/readonly-ready', None)
        self.process_registry_mock.update_bridge_socket.assert_called_once_with(
            'a' * 32, self.process_registry_mock.recover_with_endpoint.return_value[-1],
            start_readonly_bridge.return_value, self.process_identity_proof,
        )
        self.process_identity_proof.close.assert_not_called()

    def test_wrong_server_identity_blocks_ping_and_bridge(self):
        self._register_readonly_bridge()
        self.process_identity_proof.matches.return_value = False
        self.assertEqual(self.current_runtime_supervisor.recover(), {
            'state': 'unconfirmed', 'reason': 'server_identity', 'restart_safe': False,
        })
        self.gateway_rpc_client.call.assert_not_called()
        self.management_runtime_mock.start_independent_readonly_bridge.assert_not_called()
        self.process_identity_proof.close.assert_called_once_with()

    def _prepare_retirement_request(self):
        self.current_runtime_supervisor.recover()
        registered_identity_proof = Mock()
        registered_identity_proof.binding.return_value = self.process_identity_proof.binding()
        self.process_registry_mock.recover.return_value = (
            self.current_runtime_supervisor.attempt.process_record, registered_identity_proof
        )
        self.prepare_retirement_mock = self.enterContext(
            patch.object(independent_retirement, 'prepare_and_commit_retirement')
        )
        self.request_stop_mock = self.enterContext(patch.object(independent_retirement, 'request_owned_stop'))
        return registered_identity_proof

    def test_changed_identity_blocks_retirement_before_admission(self):
        registered_identity_proof = self._prepare_retirement_request()
        registered_identity_proof.binding.return_value = 'different'
        self.assertEqual(self.current_runtime_supervisor.request_retirement('b' * 32), {
            'state': 'unconfirmed', 'reason': 'registry_identity', 'restart_safe': False,
        })
        self.prepare_retirement_mock.assert_not_called()
        self.request_stop_mock.assert_not_called()
        registered_identity_proof.close.assert_called_once_with()
        self.process_identity_proof.close.assert_not_called()

    def test_uncommitted_retirement_does_not_request_stop(self):
        registered_identity_proof = self._prepare_retirement_request()
        self.prepare_retirement_mock.return_value = {'state': 'waiting'}
        self.assertEqual(self.current_runtime_supervisor.request_retirement('b' * 32), {
            'state': 'waiting', 'restart_safe': False,
        })
        self.request_stop_mock.assert_not_called()
        registered_identity_proof.close.assert_called_once_with()

    def test_committed_retirement_uses_supervisor_identity(self):
        registered_identity_proof = self._prepare_retirement_request()
        self.prepare_retirement_mock.return_value = {'state': 'committed'}
        self.request_stop_mock.return_value = {'state': 'stop_requested'}
        self.assertEqual(self.current_runtime_supervisor.request_retirement('b' * 32, timeout=3), {
            'state': 'stop_requested', 'restart_safe': False,
        })
        self.request_stop_mock.assert_called_once_with(
            self.prepare_retirement_mock.call_args.args[0], 'b' * 32,
            self.current_runtime_supervisor.attempt.process_record,
            timeout=3, sandbox_identity=self.process_identity_proof,
        )
        registered_identity_proof.close.assert_called_once_with()
        self.process_identity_proof.close.assert_not_called()

    def test_bridge_not_ready_keeps_admission_closed(self):
        from workflow.domains.hermes_agent.independent_admission import IndependentAdmission

        self._register_readonly_bridge()
        registered_identity_proof = self._prepare_retirement_cancellation()
        self.server_status_query.side_effect = [{'ok': True}, {'ok': False}]
        with patch.object(IndependentAdmission, 'cancel_drain') as cancel_pending_drain:
            self.assertEqual(self.current_runtime_supervisor.cancel_retirement('b' * 32), {
                'state': 'unconfirmed', 'reason': 'mcp_bridge_unconfirmed',
            })
            cancel_pending_drain.assert_not_called()
        registered_identity_proof.close.assert_called_once_with()
        self.process_identity_proof.close.assert_not_called()
