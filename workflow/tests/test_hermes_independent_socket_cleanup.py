import json
import socket
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from workflow.domains.hermes_agent.independent_process_registry import IndependentProcessRegistry
from workflow.domains.hermes_agent.independent_socket_cleanup import cleanup_retired_sockets


class IndependentSocketCleanupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.sockets = self.root / 'sockets'
        self.sockets.mkdir(mode=0o700)
        self.listeners = []
        identities = {}
        for name in ('provision.sock', 'rpc.sock'):
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            path = self.sockets / name
            listener.bind(str(path))
            path.chmod(0o600)
            listener.listen(1)
            self.listeners.append(listener)
            info = path.lstat()
            identities[name] = [info.st_dev, info.st_ino]
        parent = self.sockets.lstat()
        self.launch, self.drain, binding = 'a' * 32, 'b' * 32, 'c' * 64
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript('''
            CREATE TABLE independent_process_registry (singleton INTEGER PRIMARY KEY, launch_id TEXT, state TEXT, sandbox_json TEXT);
            CREATE TABLE independent_namespace_exit (launch_id TEXT, drain_id TEXT, server_sha256 TEXT);
            CREATE TABLE independent_gate (singleton INTEGER PRIMARY KEY, mode TEXT, drain_id TEXT);
            CREATE TABLE independent_admission (state TEXT);
            CREATE TABLE independent_socket_cleanup (launch_id TEXT PRIMARY KEY, binding TEXT, sockets_json TEXT, state TEXT);
        ''')
        value = json.dumps({'directory': [parent.st_dev, parent.st_ino], 'sockets': identities})
        self.db.execute('INSERT INTO independent_process_registry VALUES (1, ?, ?, ?)', (self.launch, 'owned', json.dumps({'binding': binding})))
        self.db.execute('INSERT INTO independent_namespace_exit VALUES (?, ?, ?)', (self.launch, self.drain, binding))
        self.db.execute('INSERT INTO independent_gate VALUES (1, ?, ?)', ('draining', self.drain))
        self.db.execute('INSERT INTO independent_socket_cleanup VALUES (?, ?, ?, ?)', (self.launch, binding, value, 'recorded'))
        self.db.commit()
        self.registry = SimpleNamespace(db=self.db, _launch_id=IndependentProcessRegistry._launch_id)

    def tearDown(self):
        for listener in self.listeners:
            listener.close()

    def close_listeners(self):
        for listener in self.listeners:
            listener.close()

    def test_live_socket_and_mismatched_path_are_preserved(self):
        with self.assertRaises(ValueError):
            cleanup_retired_sockets(self.registry, self.launch, self.drain, self.sockets)
        self.assertTrue((self.sockets / 'provision.sock').exists())
        self.close_listeners()
        path = self.sockets / 'rpc.sock'
        path.unlink()
        path.write_text('preserve')
        with self.assertRaises(ValueError):
            cleanup_retired_sockets(self.registry, self.launch, self.drain, self.sockets)
        self.assertEqual(path.read_text(), 'preserve')
        self.assertTrue((self.sockets / 'provision.sock').exists())

    def test_partial_cleanup_can_resume_without_deleting_other_paths(self):
        self.close_listeners()
        unlink = Path.unlink
        def fail_second(path, *args, **kwargs):
            if path.name == 'rpc.sock':
                raise OSError('fixture failure')
            return unlink(path, *args, **kwargs)
        with patch.object(Path, 'unlink', autospec=True, side_effect=fail_second):
            with self.assertRaises(OSError):
                cleanup_retired_sockets(self.registry, self.launch, self.drain, self.sockets)
        self.assertFalse((self.sockets / 'provision.sock').exists())
        self.assertTrue((self.sockets / 'rpc.sock').exists())
        self.assertEqual(self.db.execute('SELECT state FROM independent_socket_cleanup').fetchone()[0], 'cleaning')
        result = cleanup_retired_sockets(self.registry, self.launch, self.drain, self.sockets)
        self.assertEqual(result, {'state': 'cleaned', 'duplicate': False, 'restart_safe': False})
        self.assertTrue(cleanup_retired_sockets(self.registry, self.launch, self.drain, self.sockets)['duplicate'])

    def test_missing_exit_evidence_or_unresolved_request_blocks_cleanup(self):
        self.close_listeners()
        self.db.execute('DELETE FROM independent_namespace_exit')
        self.db.commit()
        with self.assertRaises(ValueError):
            cleanup_retired_sockets(self.registry, self.launch, self.drain, self.sockets)
        self.db.execute('INSERT INTO independent_namespace_exit VALUES (?, ?, ?)', (self.launch, self.drain, 'c' * 64))
        self.db.execute("INSERT INTO independent_admission VALUES ('active')")
        self.db.commit()
        with self.assertRaises(ValueError):
            cleanup_retired_sockets(self.registry, self.launch, self.drain, self.sockets)
        self.assertTrue(all((self.sockets / name).exists() for name in ('provision.sock', 'rpc.sock')))
