from contextlib import contextmanager
from pathlib import Path
import unittest
from unittest.mock import patch

from workflow.domains.hermes_agent.official_qwen_connection import connect_verified_qwen


class OfficialQwenConnectionTests(unittest.TestCase):
    def test_lease_spans_socket_and_stream_and_closes_after_socket(self):
        events = []
        @contextmanager
        def lease(resident, session, *, root):
            self.assertEqual((resident, session, root), ('resident_123', 'a' * 32, Path('/tmp')))
            events.append('lease-open')
            try:
                yield
            finally:
                events.append('lease-close')
        class Socket:
            def __enter__(self): events.append('socket-open'); return self
            def __exit__(self, *args): events.append('socket-close')
            def settimeout(self, value): self.timeout = value
        socket = Socket()
        with patch('workflow.domains.hermes_agent.official_qwen_connection.hold_verified_resident_lease', side_effect=lease), \
             patch('workflow.domains.hermes_agent.official_qwen_connection.connect_resident_socket', return_value=socket) as connect:
            with connect_verified_qwen('a' * 32, 'resident_123', root='/tmp') as client:
                self.assertIs(client, socket)
                self.assertIsNone(client.timeout)
                self.assertEqual(events, ['lease-open', 'socket-open'])
                events.append('stream')
        connect.assert_called_once_with(Path('/tmp/resident_123'), 'resident-model.sock', timeout=15)
        self.assertEqual(events, ['lease-open', 'socket-open', 'stream', 'socket-close', 'lease-close'])

    def test_invalid_reservation_does_not_open_socket(self):
        with patch('workflow.domains.hermes_agent.official_qwen_connection.hold_verified_resident_lease', side_effect=ValueError('invalid')), \
             patch('workflow.domains.hermes_agent.official_qwen_connection.connect_resident_socket') as connect:
            with self.assertRaises(ValueError):
                with connect_verified_qwen('a' * 32, 'resident_123', root='/tmp'):
                    self.fail('검증되지 않은 예약')
        connect.assert_not_called()

    def test_socket_failure_releases_lease(self):
        events = []
        @contextmanager
        def lease(*args, **kwargs):
            try: yield
            finally: events.append('lease-close')
        with patch('workflow.domains.hermes_agent.official_qwen_connection.hold_verified_resident_lease', side_effect=lease), \
             patch('workflow.domains.hermes_agent.official_qwen_connection.connect_resident_socket', side_effect=OSError('closed')):
            with self.assertRaises(OSError):
                with connect_verified_qwen('a' * 32, 'resident_123', root='/tmp'):
                    pass
        self.assertEqual(events, ['lease-close'])

    def test_interrupted_stream_closes_socket_before_releasing_lease(self):
        events = []
        @contextmanager
        def lease(*args, **kwargs):
            try: yield
            finally: events.append('lease-close')
        class Socket:
            def __enter__(self): return self
            def __exit__(self, *args): events.append('socket-close')
            def settimeout(self, value): pass
        with patch('workflow.domains.hermes_agent.official_qwen_connection.hold_verified_resident_lease', side_effect=lease), \
             patch('workflow.domains.hermes_agent.official_qwen_connection.connect_resident_socket', return_value=Socket()):
            with self.assertRaises(RuntimeError):
                with connect_verified_qwen('a' * 32, 'resident_123', root='/tmp'):
                    raise RuntimeError('스트림 중단')
        self.assertEqual(events, ['socket-close', 'lease-close'])
