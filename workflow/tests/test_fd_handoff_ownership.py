"""거절된 핸드오프에서 수신 복제본만 닫히고 송신 원본은 유지되는지 확인한다."""
import array
import errno
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from workflow.domains.hermes_agent.independent_config_snapshot import _open_sealed_bytes
from workflow.domains.hermes_agent.independent_fd_handoff import receive_listener_and_secret, send_listener_and_secret


class HandoffDescriptorOwnershipTests(TestCase):
    def setUp(self):
        temporary_socket_directory = Path(self.enterContext(TemporaryDirectory()))
        self.unix_listener_socket = self.enterContext(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
        self.unix_listener_socket.bind(str(temporary_socket_directory / 'listener.sock'))
        self.unix_listener_socket.listen(1)
        self.secret_file_descriptor = _open_sealed_bytes('fixture-token', b'a' * 64 + b'\n')
        self.addCleanup(os.close, self.secret_file_descriptor)

    def _assert_descriptors_closed(self, received_file_descriptors):
        for received_file_descriptor in received_file_descriptors:
            with self.assertRaises(OSError) as descriptor_access_error:
                os.fstat(received_file_descriptor)
            self.assertEqual(descriptor_access_error.exception.errno, errno.EBADF)
        os.fstat(self.unix_listener_socket.fileno())
        os.fstat(self.secret_file_descriptor)

    def test_short_send_does_not_retry_or_close_originals(self):
        outgoing_connection_mock = Mock()
        outgoing_connection_mock.sendmsg.return_value = 1
        with self.assertRaises(OSError):
            send_listener_and_secret(outgoing_connection_mock, self.unix_listener_socket, self.secret_file_descriptor)
        outgoing_connection_mock.sendmsg.assert_called_once()
        os.fstat(self.unix_listener_socket.fileno())
        os.fstat(self.secret_file_descriptor)

    def test_invalid_control_message_still_collects_later_descriptors(self):
        received_file_descriptors = [os.dup(self.unix_listener_socket.fileno()), os.dup(self.secret_file_descriptor)]
        incoming_connection_mock = Mock()
        incoming_connection_mock.recvmsg.return_value = (b'SLIME-HERMES-BUNDLE-1', [
            (socket.SOL_SOCKET, socket.SCM_CREDENTIALS, b''),
            (socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array('i', received_file_descriptors).tobytes()),
        ], 0, None)
        with self.assertRaises(ValueError):
            receive_listener_and_secret(incoming_connection_mock)
        self._assert_descriptors_closed(received_file_descriptors)

    def test_truncated_message_closes_every_delivered_descriptor(self):
        sending_socket_endpoint, receiving_socket_endpoint = socket.socketpair()
        received_file_descriptors = []

        def record_received_descriptors(*receive_call_arguments):
            received_socket_message = receiving_socket_endpoint.recvmsg(*receive_call_arguments)
            for _, _, descriptor_byte_payload in received_socket_message[1]:
                received_file_descriptors.extend(array.array('i', descriptor_byte_payload))
            return received_socket_message

        with sending_socket_endpoint, receiving_socket_endpoint:
            outgoing_file_descriptors = array.array('i', [self.secret_file_descriptor] * 12)
            sending_socket_endpoint.sendmsg(
                [b'SLIME-HERMES-BUNDLE-1'], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, outgoing_file_descriptors)]
            )
            incoming_connection_mock = Mock()
            incoming_connection_mock.recvmsg.side_effect = record_received_descriptors
            with self.assertRaises(ValueError):
                receive_listener_and_secret(incoming_connection_mock)
        self.assertGreater(len(received_file_descriptors), 0)
        self.assertLess(len(received_file_descriptors), len(outgoing_file_descriptors))
        self._assert_descriptors_closed(received_file_descriptors)

    def test_extra_secret_byte_releases_socket_and_secret(self):
        oversized_secret_descriptor = _open_sealed_bytes('fixture-token', b'a' * 64 + b'\nX')
        received_file_descriptors = [os.dup(self.unix_listener_socket.fileno()), oversized_secret_descriptor]
        incoming_connection_mock = Mock()
        incoming_connection_mock.recvmsg.return_value = (b'SLIME-HERMES-BUNDLE-1', [
            (socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array('i', received_file_descriptors).tobytes()),
        ], 0, None)
        with self.assertRaises(ValueError):
            receive_listener_and_secret(incoming_connection_mock)
        self._assert_descriptors_closed(received_file_descriptors)
