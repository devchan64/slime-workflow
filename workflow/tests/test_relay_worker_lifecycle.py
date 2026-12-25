"""중계 연결 수 제한과 종료 기한을 실제 서버 없이 확인한다."""
import socket
import threading
from unittest import TestCase
from unittest.mock import Mock, patch

from workflow.domains.hermes_agent import independent_unix_relay as unix_relay_module


class RelayWorkerLifecycleTests(TestCase):
    def setUp(self):
        self.relay_stop_event = threading.Event()
        self.relay_connection_workers = unix_relay_module._RelayConnectionWorkers(1234, self.relay_stop_event, 1, 5)

    def test_thread_creation_failure_closes_client_and_restores_slot(self):
        with socket.socket() as accepted_client_socket:
            with patch.object(threading, 'Thread', side_effect=RuntimeError()):
                with self.assertRaises(RuntimeError):
                    self.relay_connection_workers.start_relay_connection(accepted_client_socket)
            self.assertEqual(accepted_client_socket.fileno(), -1)
        self.assertFalse(self.relay_connection_workers.active_worker_threads)
        self.assertTrue(self.relay_connection_workers.available_connection_slots.acquire(blocking=False))

    def test_thread_start_failure_does_not_leave_worker_to_join(self):
        with socket.socket() as accepted_client_socket:
            with patch.object(threading.Thread, 'start', side_effect=RuntimeError()):
                with self.assertRaises(RuntimeError):
                    self.relay_connection_workers.start_relay_connection(accepted_client_socket)
            self.assertEqual(accepted_client_socket.fileno(), -1)
        self.relay_connection_workers.stop_and_wait()
        self.assertTrue(self.relay_stop_event.is_set())
        self.assertTrue(self.relay_connection_workers.available_connection_slots.acquire(blocking=False))

    def test_full_relay_rejects_only_new_connection(self):
        def wait_for_shutdown(accepted_client_socket, loopback_server_port, relay_stop_event, idle_timeout_seconds):
            with accepted_client_socket:
                relay_stop_event.wait(timeout=5)

        with socket.socket() as active_client_socket, socket.socket() as excess_client_socket:
            with patch.object(unix_relay_module, '_relay_connection', side_effect=wait_for_shutdown) as relay_connection:
                try:
                    self.relay_connection_workers.start_relay_connection(active_client_socket)
                    self.relay_connection_workers.start_relay_connection(excess_client_socket)
                    self.assertEqual(excess_client_socket.fileno(), -1)
                    self.assertNotEqual(active_client_socket.fileno(), -1)
                finally:
                    self.relay_connection_workers.stop_and_wait()
                relay_connection.assert_called_once()
            self.assertEqual(active_client_socket.fileno(), -1)
            self.assertFalse(self.relay_connection_workers.active_worker_threads)

    def test_workers_share_deadline_and_report_incomplete_shutdown(self):
        first_relay_worker = Mock()
        second_relay_worker = Mock()
        first_relay_worker.is_alive.return_value = False
        second_relay_worker.is_alive.return_value = True
        self.relay_connection_workers.active_worker_threads.update((first_relay_worker, second_relay_worker))
        with patch.object(unix_relay_module, 'time') as relay_test_clock:
            relay_test_clock.monotonic.side_effect = [100, 101, 106]
            with self.assertRaises(RuntimeError):
                self.relay_connection_workers.stop_and_wait()
        self.assertCountEqual([
            first_relay_worker.join.call_args.kwargs['timeout'],
            second_relay_worker.join.call_args.kwargs['timeout'],
        ], [4, 0])
        self.assertTrue(self.relay_stop_event.is_set())
