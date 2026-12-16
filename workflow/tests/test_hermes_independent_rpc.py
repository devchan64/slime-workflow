import json
import os
from pathlib import Path
import queue
import subprocess
import tempfile
import threading
import unittest

from workflow.domains.hermes_agent.independent_rpc import IndependentRPC, IndependentRPCError


class Socket:
    def __init__(self, frames):
        self.frames, self.closed = queue.Queue(), False
        self.initial_frames = frames
    def send(self, value):
        self.request = json.loads(value)
        for frame in self.initial_frames:
            if frame == 'response':
                frame = {'jsonrpc': '2.0', 'id': self.request['id'], 'result': {'ok': True}}
            self.frames.put(frame)
    def recv(self):
        frame = self.frames.get(timeout=5)
        if isinstance(frame, Exception):
            raise frame
        return json.dumps(frame)
    def close(self):
        self.closed = True
        self.frames.put(EOFError())


class IndependentRPCTests(unittest.TestCase):
    def test_unix_websocket_transport_with_private_socket(self):
        root = Path(__file__).resolve().parents[2]
        python = root / '.venv/bin/python'
        if not python.is_file():
            self.skipTest('관리 Python 환경이 없습니다.')
        program = r'''
import json, os, sys, threading
from websockets.sync.server import unix_serve
from workflow.domains.hermes_agent.independent_rpc import connect_unix_hermes
def handle(ws):
    assert ws.request.path == '/api/ws?token=fixture-token'
    ws.send(json.dumps({'jsonrpc':'2.0', 'method':'event', 'params':{'type':'gateway.ready', 'payload':{'replay_epoch':'a'*32}}}))
    request = json.loads(ws.recv())
    ws.send(json.dumps({'jsonrpc':'2.0', 'id':request['id'], 'result':{'ok': True}}))
with unix_serve(handle, path=sys.argv[1]) as server:
    os.chmod(sys.argv[1], 0o600)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    rpc = connect_unix_hermes(sys.argv[1], 'fixture-token', lambda event: None, timeout=5)
    try:
        assert rpc.call('gateway.ping', {}) == {'ok': True}
    finally:
        rpc.close()
    os.chmod(sys.argv[1], 0o666)
    try:
        connect_unix_hermes(sys.argv[1], 'fixture-token', lambda event: None)
    except ValueError:
        pass
    else:
        raise AssertionError('insecure socket accepted')
    server.shutdown()
    thread.join(timeout=3)
'''
        runtimes = [python, root / '.local/hermes-independent/venv/bin/python']
        for runtime_python in runtimes:
            if not runtime_python.is_file():
                continue
            with self.subTest(python=runtime_python), tempfile.TemporaryDirectory(prefix='hermes-unix-rpc-') as directory:
                result = subprocess.run([str(runtime_python), '-c', program, str(Path(directory) / 'rpc.sock')],
                                        cwd=root, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'),
                                        capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stderr[-2500:])

    def test_events_are_delivered_before_matching_response(self):
        event = {'jsonrpc': '2.0', 'method': 'event', 'params': {'type': 'gateway.ready', 'payload': {'replay_epoch': 'a' * 32}}}
        socket = Socket([event, 'response'])
        events = []
        rpc = IndependentRPC(socket, events.append)
        self.assertEqual(rpc.call('gateway.ping', {}), {'ok': True})
        self.assertEqual(events, [event])
        rpc.close()
        self.assertTrue(socket.closed)

    def test_timeout_and_unexpected_frame_close_without_retry(self):
        for frame in (TimeoutError(), {'jsonrpc': '2.0', 'id': 'other', 'result': {}}):
            with self.subTest(frame=frame):
                socket = Socket([frame])
                rpc = IndependentRPC(socket, lambda event: None)
                with self.assertRaises(IndependentRPCError):
                    rpc.call('session.create', {})
                self.assertTrue(socket.closed)
                with self.assertRaises(IndependentRPCError):
                    rpc.call('session.create', {})

    def test_event_failure_closes_connection(self):
        socket = Socket([{'jsonrpc': '2.0', 'method': 'event', 'params': {}}])
        def fail(_event):
            raise ValueError('event not stored')
        with self.assertRaises(IndependentRPCError):
            IndependentRPC(socket, fail).call('session.create', {})
        self.assertTrue(socket.closed)

    def test_unimplemented_resume_method_is_rejected(self):
        socket = Socket([])
        rpc = IndependentRPC(socket, lambda event: None)
        with self.assertRaises(ValueError):
            rpc.call('session.resume', {})
        self.assertFalse(socket.closed)
        rpc.close()

    def test_idle_events_are_received_without_rpc(self):
        socket = Socket([])
        received = threading.Event()
        rpc = IndependentRPC(socket, lambda event: received.set())
        socket.frames.put({'jsonrpc': '2.0', 'method': 'event', 'params': {'type': 'token'}})
        self.assertTrue(received.wait(1))
        rpc.close()
