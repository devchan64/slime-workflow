from pathlib import Path
import socket
import tempfile
import threading
import unittest

from workflow.domains.hermes_agent.independent_unix_relay import serve_unix_to_loopback


class IndependentUnixRelayTests(unittest.TestCase):
    def test_half_closed_request_still_receives_response_and_stops(self):
        with tempfile.TemporaryDirectory(prefix='hermes-relay-unit-') as directory:
            unix_path = str(Path(directory) / 'relay.sock')
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as upstream, \
                 socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
                upstream.bind(('127.0.0.1', 0))
                upstream.listen(1)
                upstream.settimeout(5)
                listener.bind(unix_path)
                listener.listen(1)
                stop = threading.Event()
                errors = []
                def backend():
                    try:
                        with upstream.accept()[0] as connection:
                            connection.settimeout(5)
                            data = b''
                            while chunk := connection.recv(4096):
                                data += chunk
                            connection.sendall(data.upper())
                    except BaseException as error:
                        errors.append(error)
                def relay():
                    try:
                        serve_unix_to_loopback(listener, upstream.getsockname()[1], stop, idle_timeout=5)
                    except BaseException as error:
                        errors.append(error)
                backend_thread = threading.Thread(target=backend)
                relay_thread = threading.Thread(target=relay)
                backend_thread.start()
                relay_thread.start()
                try:
                    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                        client.settimeout(5)
                        client.connect(unix_path)
                        client.sendall(b'hello')
                        client.shutdown(socket.SHUT_WR)
                        self.assertEqual(client.recv(5), b'HELLO')
                    backend_thread.join(5)
                finally:
                    stop.set()
                    relay_thread.join(6)
                    backend_thread.join(1)
                self.assertFalse(relay_thread.is_alive())
                self.assertFalse(backend_thread.is_alive())
                self.assertEqual(errors, [])

    def test_invalid_port_is_rejected(self):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            with tempfile.TemporaryDirectory() as directory:
                listener.bind(str(Path(directory) / 'relay.sock'))
                listener.listen(1)
                with self.assertRaises(ValueError):
                    serve_unix_to_loopback(listener, 0, threading.Event())
