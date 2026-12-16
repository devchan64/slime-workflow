import sqlite3
import os
import subprocess
import sys
import uuid
import signal
import shutil
from contextlib import closing, contextmanager
from unittest.mock import patch
import tempfile
import unittest
from pathlib import Path

from workflow.domains.hermes_agent.independent_process_registry import IndependentProcessRegistry, ProcessRegistryConflict, open_private_process_registry, observe_private_process_registry


@contextmanager
def child_processes(path):
    """Enumerate real children, without depending on unrelated host sessions."""
    if path != '/proc':
        raise AssertionError(path)
    children = Path('/proc/thread-self/children').read_text().split()
    with os.scandir(path) as entries:
        yield (entry for entry in entries if entry.name in children)


def isolate_process_scan(case):
    registry_os = case.enterContext(patch(
        'workflow.domains.hermes_agent.independent_process_registry.os', wraps=os))
    registry_os.scandir.side_effect = child_processes


class IndependentProcessRegistryTests(unittest.TestCase):
    def test_runtime_binding_is_persisted_and_old_or_changed_identity_is_refused(self):
        binding = {'revision': 'a' * 40, 'runtime_path': '/release/a', 'runtime_device': 1, 'runtime_inode': 2,
                   'environment_path': '/release/a/.venv', 'environment_device': 1, 'environment_inode': 3}
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / 'state.sqlite3'
            with closing(sqlite3.connect(db_path)) as db:
                registry = IndependentProcessRegistry(db)
                registry.reserve('a' * 32, runtime_binding=binding)
            with closing(sqlite3.connect(db_path)) as db:
                registry = IndependentProcessRegistry(db)
                self.assertTrue(registry.require_runtime_binding('a' * 32, binding))
                for changed in ({**binding, 'runtime_inode': 4}, {**binding, 'environment_inode': 5},
                                {**binding, 'runtime_path': '/other'}):
                    with self.assertRaises(ProcessRegistryConflict):
                        registry.require_runtime_binding('a' * 32, changed)
                db.execute('UPDATE independent_process_registry SET runtime_json=NULL')
                db.commit()
                with self.assertRaises(ProcessRegistryConflict):
                    registry.require_runtime_binding('a' * 32, binding)
                self.assertEqual(registry.status()['state'], 'starting')

    def test_unrecorded_actual_bubblewrap_leader_is_discovered(self):
        from workflow.domains.hermes_agent.independent_prepare import inspect_bubblewrap
        if not shutil.which('bwrap') or inspect_bubblewrap()['state'] != 'available':
            self.skipTest('현재 테스트 환경에서 bubblewrap을 사용할 수 없습니다.')
        isolate_process_scan(self)
        token = uuid.uuid4().hex
        command = ['bwrap', '--unshare-all', '--clearenv', '--ro-bind', '/usr', '/usr',
                   '--ro-bind', '/bin', '/bin', '--ro-bind', '/lib', '/lib', '--ro-bind', '/lib64', '/lib64',
                   '--proc', '/proc', '--dev', '/dev', '--', '/bin/sleep', '30']
        with closing(sqlite3.connect(':memory:')) as db:
            registry = IndependentProcessRegistry(db)
            registry.reserve('a' * 32, process_token=token)
            child = subprocess.Popen(command, env=dict(os.environ, SLIME_HERMES_PROCESS_TOKEN=token), start_new_session=True)
            try:
                found = registry.find_unrecorded_leader()
                self.assertIsNotNone(found)
                record, fd = found
                os.close(fd)
                self.assertEqual(record['worker_pgid'], child.pid)
                registry.record_spawn('a' * 32, record)
                recovered = registry.recover_starting_leader()
                self.assertIsNotNone(recovered)
                _record, fd = recovered
                os.close(fd)
            finally:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait(timeout=5)

    def test_unrecorded_leader_recovery_refuses_ambiguity(self):
        isolate_process_scan(self)
        token = uuid.uuid4().hex
        with closing(sqlite3.connect(':memory:')) as db:
            registry = IndependentProcessRegistry(db)
            registry.reserve('a' * 32, process_token=token)
            self.assertIsNone(registry.find_unrecorded_leader())
            env = dict(os.environ, SLIME_HERMES_PROCESS_TOKEN=token)
            first = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], env=env, start_new_session=True)
            second = None
            try:
                with patch('workflow.domains.hermes_agent.independent_process_registry.open',
                           side_effect=PermissionError, create=True):
                    self.assertIsNone(registry.find_unrecorded_leader())
                    self.assertEqual(registry.status(), {'state': 'starting', 'restart_safe': False})
                recovered = registry.find_unrecorded_leader()
                self.assertIsNotNone(recovered)
                record, fd = recovered
                os.close(fd)
                self.assertEqual(record['worker_pgid'], first.pid)
                other_db = sqlite3.connect(':memory:')
                try:
                    other = IndependentProcessRegistry(other_db)
                    other.reserve('c' * 32, process_token='b' * 32)
                    with self.assertRaises(ProcessRegistryConflict):
                        other.record_spawn('c' * 32, record)
                finally:
                    other_db.close()
                second = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], env=env, start_new_session=True)
                self.assertIsNone(registry.find_unrecorded_leader())
                second.terminate()
                second.wait(timeout=5)
                second = None
                self.assertTrue(registry.record_spawn('a' * 32, record)['leader_recorded'])
                self.assertIsNone(registry.find_unrecorded_leader())
            finally:
                if second is not None:
                    second.terminate()
                    second.wait(timeout=5)
                first.terminate()
                first.wait(timeout=5)

    def test_private_store_persists_and_rejects_unsafe_file(self):
        with tempfile.TemporaryDirectory(prefix='hermes-private-registry-') as directory:
            root = Path(directory)
            self.assertEqual(observe_private_process_registry(root)['state'], 'not_recorded')
            self.assertFalse((root / 'state').exists())
            with open_private_process_registry(root) as registry:
                registry.reserve('a' * 32)
                self.assertEqual(registry.db.execute('PRAGMA synchronous').fetchone()[0], 2)
            path = root / 'state/process.sqlite3'
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
            self.assertEqual(observe_private_process_registry(root), {'state': 'starting', 'process_identity': 'unconfirmed', 'restart_safe': False})
            with open_private_process_registry(root) as registry:
                self.assertEqual(registry.status()['state'], 'starting')
                with self.assertRaises(ProcessRegistryConflict):
                    registry.reserve('b' * 32)
            path.chmod(0o644)
            self.assertEqual(observe_private_process_registry(root)['state'], 'unconfirmed')
            with self.assertRaises(ValueError):
                with open_private_process_registry(root):
                    self.fail('안전하지 않은 파일을 열면 안 됩니다.')
            self.assertEqual(path.stat().st_mode & 0o777, 0o644)

    def test_private_store_rejects_symlink_and_hardlink(self):
        with tempfile.TemporaryDirectory(prefix='hermes-private-registry-') as directory:
            root = Path(directory)
            target = root / 'target'
            target.write_text('keep')
            state = root / 'state'
            state.mkdir(mode=0o700)
            path = state / 'process.sqlite3'
            path.symlink_to(target)
            with self.assertRaises(OSError):
                with open_private_process_registry(root):
                    self.fail('심볼릭 링크를 열면 안 됩니다.')
            self.assertEqual(target.read_text(), 'keep')
            path.unlink()
            target.chmod(0o600)
            os.link(target, path)
            with self.assertRaises(ValueError):
                with open_private_process_registry(root):
                    self.fail('다중 하드 링크를 열면 안 됩니다.')
            self.assertEqual(target.read_text(), 'keep')

    def test_observer_refuses_wal_without_creating_sidecars(self):
        with tempfile.TemporaryDirectory(prefix='hermes-private-registry-') as directory:
            root = Path(directory)
            with open_private_process_registry(root) as registry:
                registry.reserve('a' * 32)
            path = root / 'state/process.sqlite3'
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute('PRAGMA journal_mode=WAL').fetchone()[0], 'wal')
            before = set(path.parent.iterdir())
            self.assertEqual(observe_private_process_registry(root)['state'], 'unconfirmed')
            self.assertEqual(set(path.parent.iterdir()), before)

    def test_reservation_survives_reopen_and_blocks_duplicate_start(self):
        with tempfile.TemporaryDirectory(prefix='hermes-registry-') as directory:
            path = Path(directory) / 'state.sqlite3'
            with closing(sqlite3.connect(path)) as db:
                registry = IndependentProcessRegistry(db)
                self.assertEqual(registry.reserve('a' * 32), {'state': 'starting'})
                self.assertIsNone(registry.recover())
            with closing(sqlite3.connect(path)) as db:
                registry = IndependentProcessRegistry(db)
                self.assertEqual(registry.status(), {'state': 'starting', 'restart_safe': False})
                for launch_id in ('a' * 32, 'b' * 32):
                    with self.assertRaises(ProcessRegistryConflict):
                        registry.reserve(launch_id)
                self.assertIsNone(registry.recover())

    def test_malformed_owned_record_is_unconfirmed(self):
        with closing(sqlite3.connect(':memory:')) as db:
            registry = IndependentProcessRegistry(db)
            registry.reserve('a' * 32)
            db.execute("UPDATE independent_process_registry SET state='owned', process_json='broken', sandbox_json='{}'")
            db.commit()
            self.assertIsNone(registry.recover())
            self.assertIsNone(registry.recover_with_endpoint())
            self.assertFalse(registry.status()['restart_safe'])
            with self.assertRaises(ProcessRegistryConflict):
                registry.reserve('b' * 32)
