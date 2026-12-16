"""조회 전용 소켓 브리지가 명령 경계를 강제하는지 검사한다."""
import json
import os
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch
from pathlib import Path

from workflow.domains.hermes_agent.readonly_mcp_bridge import gateway_inprocess_readonly_dispatch, gateway_readonly_dispatch, handle_readonly_connection, open_readonly_bridge, open_managed_readonly_bridge


class ReadonlyBridgeTests(unittest.TestCase):
    def test_managed_bridge_preserves_live_and_unknown_sockets_and_recovers_known_stale(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'readonly'
            root.mkdir(mode=0o700)
            target = root / 'slime-readonly.sock'
            dispatch = lambda command, payload: {}
            with open_managed_readonly_bridge(root, dispatch):
                with self.assertRaises(BlockingIOError):
                    with open_managed_readonly_bridge(root, dispatch):
                        pass
                self.assertTrue(target.exists())
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
                listener.bind(str(target))
                os.chmod(target, 0o600)
                listener.listen(1)
                info = target.lstat()
                expected = {'device': info.st_dev, 'inode': info.st_ino}
                with self.assertRaises(ValueError):
                    with open_managed_readonly_bridge(root, dispatch, stale_expected=expected):
                        pass
                self.assertEqual(target.lstat().st_ino, info.st_ino)
            with self.assertRaises(ValueError):
                with open_managed_readonly_bridge(root, dispatch, stale_expected={**expected, 'inode': info.st_ino + 1}):
                    pass
            self.assertEqual(target.lstat().st_ino, info.st_ino)
            with open_managed_readonly_bridge(root, dispatch, stale_expected=expected):
                self.assertTrue(target.exists())
            self.assertFalse(target.exists())

    def test_inprocess_gateway_dispatches_existing_service_and_rejects_writes(self):
        from workflow.domains.hermes_agent.service import HermesServiceManager
        with tempfile.TemporaryDirectory(prefix='hermes-gateway-dispatch-') as directory:
            root = Path(directory)
            manager = HermesServiceManager(root / 'jobs', root / 'sessions')
            dispatch = gateway_inprocess_readonly_dispatch({'hermes-agent': manager.handle_hermes_request}, 8771)
            result = dispatch('hermes-service-registration', {'query': 'hermes', 'limit': 1})
            self.assertGreater(result['total'], 0)
            with self.assertRaises(ValueError):
                dispatch('hermes-submit', {})
            with self.assertRaises(ValueError):
                dispatch('hermes-service-registration', {'limit': 999999})
            self.assertFalse((root / 'jobs').exists())

    def test_gateway_dispatch_uses_fixed_service_and_rejects_writes(self):
        with self.assertRaises(ValueError):
            gateway_readonly_dispatch('http://example.com:8771')
        dispatch = gateway_readonly_dispatch('http://127.0.0.1:8771')
        with patch('workflow.common.management_gateway.execute_management_command', return_value={'records': []}) as execute:
            self.assertEqual(dispatch('hermes-service-registration', {'limit': 1}), {'records': []})
            execute.assert_called_once_with('hermes-agent', 'hermes-service-registration', {'limit': 1}, 'http://127.0.0.1:8771')
            for command, payload in [('hermes-submit', {}), ('hermes-world-map', {'action': 'save'})]:
                with self.assertRaises(ValueError):
                    dispatch(command, payload)
            self.assertEqual(execute.call_count, 1)

    def request(self, raw):
        client, server = socket.socketpair()
        calls = []
        def dispatch(command, payload):
            calls.append((command, payload))
            return {'records': ['example']}
        thread = threading.Thread(target=handle_readonly_connection, args=(server, dispatch))
        thread.start()
        with client:
            client.settimeout(3)
            client.sendall(raw)
            data = b''
            while not data.endswith(b'\n'):
                data += client.recv(4096)
        thread.join(timeout=3)
        self.assertFalse(thread.is_alive())
        return json.loads(data), calls

    def test_only_readonly_command_reaches_dispatch(self):
        response, calls = self.request(b'{"command":"hermes-world-map","payload":{"map":"town"}}\n')
        self.assertEqual(calls, [('hermes-world-map', {'map': 'town'})])
        self.assertEqual(response, {'result': {'records': ['example']}})
        for raw in (b'{"command":"hermes-submit","payload":{}}\n',
                    b'{"command":"hermes-world-map","payload":{"request_id":"x"}}\n',
                    b'{"command":"hermes-world-map","command":"hermes-submit","payload":{}}\n'):
            with self.subTest(raw=raw):
                response, calls = self.request(raw)
                self.assertIn('error', response)
                self.assertEqual(calls, [])

    def test_private_socket_lifecycle_and_existing_path_preservation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'slime-readonly.sock'
            with open_readonly_bridge(root, lambda command, payload: {'command': command}) as path:
                self.assertEqual(path, target)
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                    client.settimeout(3)
                    client.connect(str(path))
                    client.sendall(b'{"command":"hermes-service-registration","payload":{}}\n')
                    self.assertEqual(json.loads(client.recv(4096))['result']['command'], 'hermes-service-registration')
            self.assertFalse(target.exists())
            target.write_text('existing')
            with self.assertRaises(OSError):
                with open_readonly_bridge(root, lambda command, payload: {}):
                    pass
            self.assertEqual(target.read_text(), 'existing')
