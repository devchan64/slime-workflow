"""임시 파이프와 가상 시계로 핸드오프의 시간 제한과 신원 증명 소유권을 검증한다."""
import os
import socket
import subprocess
from unittest import TestCase
from unittest.mock import MagicMock, Mock, patch

from workflow.domains.hermes_agent import independent_sandbox_handoff as sandbox_handoff_module


class SandboxHandoffDeadlineTests(TestCase):
    def setUp(self):
        self.info_read_descriptor, self.info_write_descriptor = os.pipe()
        self.addCleanup(os.close, self.info_read_descriptor)
        self.addCleanup(os.close, self.info_write_descriptor)
        self.sandbox_leader_process = Mock(spec=subprocess.Popen)
        self.sandbox_leader_process.poll.return_value = None
        self.provision_socket_mock = Mock(spec=socket.socket)
        self.rpc_listener_socket = Mock(spec=socket.socket)
        self.handoff_connection_socket = MagicMock(spec=socket.socket)
        self.handoff_connection_socket.__enter__.return_value = self.handoff_connection_socket
        self.handoff_connection_socket.recv.return_value = b'R'
        self.provision_socket_mock.accept.return_value = (self.handoff_connection_socket, None)
        self.server_identity_proof = Mock()
        self.server_identity_proof.alive.return_value = True
        self.handoff_test_clock = self.enterContext(patch.object(sandbox_handoff_module, 'time'))
        self.handoff_test_clock.monotonic.side_effect = [100, 101, 103, 108]
        self.open_init_descriptor = self.enterContext(patch.object(sandbox_handoff_module.os, 'pidfd_open'))
        self.open_init_descriptor.side_effect = self._duplicate_info_descriptor
        self.enterContext(patch.object(sandbox_handoff_module, '_read_init_start_token', return_value='123'))
        self.enterContext(patch.object(
            sandbox_handoff_module, 'capture_owned_hermes_process', return_value={'worker_pgid': 42}
        ))
        self.send_verified_listener = self.enterContext(patch.object(
            sandbox_handoff_module, 'send_listener_to_verified_sandbox', return_value=self.server_identity_proof
        ))

    def _duplicate_info_descriptor(self, sandbox_init_pid):
        self.init_process_descriptor = os.dup(self.info_read_descriptor)
        return self.init_process_descriptor

    def _perform_test_handoff(self, sandbox_info_bytes=b'{"child-pid":43}\n'):
        os.write(self.info_write_descriptor, sandbox_info_bytes)
        return sandbox_handoff_module.handoff_started_sandbox(
            self.sandbox_leader_process, self.info_read_descriptor, self.provision_socket_mock,
            self.rpc_listener_socket, -1, 'a' * 32, timeout=10,
        )

    def _assert_temporary_resources_closed(self):
        self.provision_socket_mock.close.assert_called_once_with()
        self.rpc_listener_socket.close.assert_not_called()
        os.fstat(self.info_read_descriptor)
        with self.assertRaises(OSError):
            os.fstat(self.init_process_descriptor)

    def test_success_spends_one_timeout_budget_and_transfers_identity(self):
        saved_process_record, returned_identity_proof = self._perform_test_handoff()
        self.assertEqual(saved_process_record, {'worker_pgid': 42})
        self.provision_socket_mock.settimeout.assert_called_once_with(7)
        self.handoff_connection_socket.settimeout.assert_called_once_with(2)
        self.assertIs(returned_identity_proof, self.server_identity_proof)
        self.server_identity_proof.close.assert_not_called()
        self._assert_temporary_resources_closed()

    def test_expired_deadline_after_transfer_closes_proof_without_retry(self):
        self.handoff_test_clock.monotonic.side_effect = [100, 101, 103, 110]
        with self.assertRaises(TimeoutError):
            self._perform_test_handoff()
        self.handoff_connection_socket.recv.assert_not_called()
        self.send_verified_listener.assert_called_once()
        self.server_identity_proof.close.assert_called_once_with()
        self._assert_temporary_resources_closed()

    def test_invalid_ready_signal_releases_proof(self):
        self.handoff_connection_socket.recv.return_value = b'X'
        with self.assertRaises(ValueError):
            self._perform_test_handoff()
        self.send_verified_listener.assert_called_once()
        self.server_identity_proof.close.assert_called_once_with()
        self._assert_temporary_resources_closed()

    def test_ready_signal_from_dead_server_releases_proof(self):
        self.server_identity_proof.alive.return_value = False
        with self.assertRaises(ValueError):
            self._perform_test_handoff()
        self.server_identity_proof.close.assert_called_once_with()
        self._assert_temporary_resources_closed()

    def test_multiline_info_survives_split_after_child_pid(self):
        self.handoff_test_clock.monotonic.side_effect = [100, 101, 102, 103, 108]
        chunks = [b'{\n  "child-pid": 43', b',\n  "userns": 7\n}\n']
        with patch.object(sandbox_handoff_module.os, 'read', side_effect=chunks):
            _, proof = self._perform_test_handoff()
        self.open_init_descriptor.assert_called_once_with(43)
        self.provision_socket_mock.settimeout.assert_called_once_with(7)
        self.assertIs(proof, self.server_identity_proof)
        self._assert_temporary_resources_closed()

    def test_oversized_info_stops_before_opening_identity(self):
        with patch.object(sandbox_handoff_module, 'MAX_SANDBOX_INFO_BYTES', 32):
            with self.assertRaisesRegex(ValueError, '크기 초과'):
                self._perform_test_handoff(b' ' * 33)
        self.open_init_descriptor.assert_not_called()
        self.send_verified_listener.assert_not_called()
        self.provision_socket_mock.close.assert_called_once_with()
