"""실제 샌드박스 없이 예약·실행 신호·등록 단계의 자원 소유권을 확인한다."""
import os
from unittest import TestCase
from unittest.mock import Mock, patch

from workflow.domains.hermes_agent import independent_sandbox_launch as sandbox_launch_module


class SandboxLaunchOwnershipTests(TestCase):
    def setUp(self):
        self.process_registry_mock = Mock()
        self.server_identity_proof = Mock()
        self.provision_socket_mock = Mock()
        self.info_read_descriptor, self.info_write_descriptor = os.pipe()
        self.addCleanup(os.close, self.info_read_descriptor)
        self.sandbox_launch_command = [
            '/usr/bin/bwrap', '--unshare-all', '--clearenv', '--info-fd', str(self.info_write_descriptor)
        ]
        self.spawn_waiting_process = self.enterContext(patch.object(sandbox_launch_module, '_spawn_waiting_process'))
        self.spawn_waiting_process.side_effect = self._retain_child_pipe
        self.enterContext(patch.object(
            sandbox_launch_module, 'capture_owned_hermes_process', return_value={'worker_pgid': 42}
        ))
        self.sandbox_handoff_mock = self.enterContext(patch.object(
            sandbox_launch_module, 'handoff_started_sandbox', return_value=({'worker_pgid': 42}, self.server_identity_proof)
        ))

    def _retain_child_pipe(self, command, gate_read_descriptor, *_remaining_launch_arguments):
        # 모의 자식도 부모와 별개로 실행 신호를 읽을 수 있도록 읽기 끝을 복제한다.
        self.child_gate_descriptor = os.dup(gate_read_descriptor)
        self.addCleanup(os.close, self.child_gate_descriptor)
        os.set_blocking(self.child_gate_descriptor, False)
        return Mock()

    def _launch_test_sandbox(self):
        return sandbox_launch_module.launch_reserved_sandbox(
            self.process_registry_mock, 'a' * 32, self.sandbox_launch_command,
            self.info_read_descriptor, self.info_write_descriptor, self.provision_socket_mock, Mock(), -1,
        )

    def test_rejected_reservation_preserves_caller_descriptors(self):
        self.addCleanup(os.close, self.info_write_descriptor)
        self.process_registry_mock.reserve.side_effect = ValueError()
        with self.assertRaises(ValueError):
            self._launch_test_sandbox()
        self.spawn_waiting_process.assert_not_called()
        os.fstat(self.info_write_descriptor)
        os.fstat(self.info_read_descriptor)

    def test_invalid_pipe_option_prevents_reservation(self):
        self.addCleanup(os.close, self.info_write_descriptor)
        self.sandbox_launch_command[-1] = str(self.info_read_descriptor)
        with self.assertRaises(ValueError):
            self._launch_test_sandbox()
        self.process_registry_mock.reserve.assert_not_called()
        os.fstat(self.info_write_descriptor)

    def test_failed_leader_record_closes_gate_without_signal(self):
        self.process_registry_mock.record_spawn.side_effect = OSError()
        current_launch_attempt = self._launch_test_sandbox()
        self.assertEqual(current_launch_attempt.reason, 'spawn_record_unconfirmed')
        self.assertEqual(os.read(self.child_gate_descriptor, 1), b'')
        self.provision_socket_mock.close.assert_called_once_with()
        self.sandbox_handoff_mock.assert_not_called()

    def test_registration_failure_releases_proof_and_keeps_process(self):
        self.process_registry_mock.register.side_effect = ValueError()
        current_launch_attempt = self._launch_test_sandbox()
        self.assertEqual(current_launch_attempt.reason, 'handoff_or_registration_unconfirmed')
        self.assertIsNotNone(current_launch_attempt.process)
        self.assertIsNone(current_launch_attempt.identity)
        self.server_identity_proof.close.assert_called_once_with()
        self.sandbox_handoff_mock.assert_called_once()

    def test_registered_attempt_owns_identity_until_closed(self):
        current_launch_attempt = self._launch_test_sandbox()
        self.assertEqual(os.read(self.child_gate_descriptor, 2), b'G')
        self.assertEqual(os.read(self.child_gate_descriptor, 1), b'')
        self.assertEqual(current_launch_attempt.state, 'prepared')
        self.assertIs(current_launch_attempt.identity, self.server_identity_proof)
        self.server_identity_proof.close.assert_not_called()
        current_launch_attempt.close_identity()
        current_launch_attempt.close_identity()
        self.server_identity_proof.close.assert_called_once_with()
