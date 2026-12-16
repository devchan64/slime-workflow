import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from workflow.domains.hermes_agent.independent_process_registry import IndependentProcessRegistry, ProcessRegistryConflict
from workflow.domains.hermes_agent.independent_sandbox_launch import launch_reserved_sandbox
from workflow.domains.hermes_agent.independent_sandbox_command import build_sandbox_command


class IndependentSandboxLaunchTests(unittest.TestCase):
    def test_record_failure_does_not_run_sandbox(self):
        with tempfile.TemporaryDirectory(prefix='hermes-gate-') as directory, \
             closing(sqlite3.connect(':memory:')) as db, \
             socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as provision, \
             socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            marker = Path(directory) / 'started'
            executable = Path(directory) / 'bwrap'
            executable.write_text('#!/usr/bin/python3\nfrom pathlib import Path\nPath(' + repr(str(marker)) + ').write_text("started")\n')
            executable.chmod(0o700)
            registry = IndependentProcessRegistry(db)
            read_fd, write_fd = os.pipe()
            command = [str(executable), '--unshare-all', '--clearenv', '--info-fd', str(write_fd), '--', str(marker)]
            try:
                with patch.object(registry, 'record_spawn', side_effect=OSError('fixture write failure')):
                    attempt = launch_reserved_sandbox(registry, 'a' * 32, command, read_fd, write_fd, provision, listener, -1)
                self.assertEqual(attempt.reason, 'spawn_record_unconfirmed')
                attempt.process.communicate(timeout=5)
                self.assertEqual(attempt.process.returncode, 125)
                self.assertFalse(marker.exists())
                self.assertEqual(registry.status()['state'], 'starting')
            finally:
                os.close(read_fd)

    def test_gate_eof_on_owner_death_never_runs_target(self):
        from workflow.domains.hermes_agent.independent_sandbox_launch import _SPAWN_BARRIER
        with tempfile.TemporaryDirectory(prefix='hermes-gate-') as directory:
            marker = Path(directory) / 'started'
            target = 'from pathlib import Path; import sys; Path(sys.argv[1]).write_text("started")'
            parent = '''import os, subprocess, sys
read_fd, write_fd = os.pipe()
subprocess.Popen([sys.executable, '-I', '-B', '-c', sys.argv[1], str(read_fd),
                  sys.executable, '-c', sys.argv[2], sys.argv[3]], pass_fds=(read_fd,))
os._exit(0)
'''
            result = subprocess.run([sys.executable, '-B', '-c', parent, _SPAWN_BARRIER, target, str(marker)],
                                    capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(marker.exists())
            read_fd, write_fd = os.pipe()
            try:
                child = subprocess.Popen([sys.executable, '-I', '-B', '-c', _SPAWN_BARRIER, str(read_fd),
                                          sys.executable, '-c', target, str(marker)], pass_fds=(read_fd,))
                os.close(read_fd)
                read_fd = None
                os.write(write_fd, b'G')
                os.close(write_fd)
                write_fd = None
                self.assertEqual(child.wait(timeout=5), 0)
                self.assertEqual(marker.read_text(), 'started')
            finally:
                if read_fd is not None:
                    os.close(read_fd)
                if write_fd is not None:
                    os.close(write_fd)

    def test_leader_record_survives_handoff_failure(self):
        with tempfile.TemporaryDirectory(prefix='hermes-launch-') as directory, \
             closing(sqlite3.connect(Path(directory) / 'registry.sqlite3')) as db, \
             socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as provision, \
             socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            executable = Path(directory) / 'bwrap'
            executable.write_text('#!/bin/sh\nexec /usr/bin/python3 -c "import time; time.sleep(30)"\n')
            executable.chmod(0o700)
            registry = IndependentProcessRegistry(db)
            read_fd, write_fd = os.pipe()
            command = [str(executable), '--unshare-all', '--clearenv', '--info-fd', str(write_fd), '--', '/bin/true']
            attempt = None
            try:
                with patch('workflow.domains.hermes_agent.independent_sandbox_launch.handoff_started_sandbox', side_effect=TimeoutError):
                    attempt = launch_reserved_sandbox(registry, 'a' * 32, command, read_fd, write_fd, provision, listener, -1)
                self.assertEqual(attempt.reason, 'handoff_or_registration_unconfirmed')
                self.assertIsNotNone(attempt.process_record)
                recovered = registry.recover_starting_leader()
                self.assertIsNotNone(recovered)
                record, fd = recovered
                os.close(fd)
                self.assertEqual(record['worker_pgid'], attempt.process.pid)
                program = '''import os, sqlite3, sys
from workflow.domains.hermes_agent.independent_process_registry import IndependentProcessRegistry
db = sqlite3.connect(sys.argv[1])
record, fd = IndependentProcessRegistry(db).recover_starting_leader()
os.close(fd)
db.close()
'''
                result = subprocess.run([sys.executable, '-B', '-c', program, str(Path(directory) / 'registry.sqlite3')],
                                        capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr[-1000:])
                with self.assertRaises(ProcessRegistryConflict):
                    registry.reserve('b' * 32)
            finally:
                os.close(read_fd)
                if attempt is not None and attempt.process is not None:
                    attempt.process.terminate()
                    attempt.process.communicate(timeout=5)

    def test_mcp_configuration_requires_the_matching_bridge(self):
        from workflow.domains.hermes_agent.independent_config_snapshot import _open_sealed_bytes
        with tempfile.TemporaryDirectory(prefix='hermes-command-') as directory:
            root = Path(directory)
            runtime = root / 'hermes-agent-runtime'
            runtime.mkdir()
            environment = root / 'hermes-independent/venv'
            (environment / 'bin').mkdir(parents=True)
            (environment / 'bin/python').touch()
            home = root / 'home'
            home.mkdir(mode=0o700)
            path = root / 'provision.sock'
            configs = [b'desktop: {auto_continue: {enabled: false}}\nmcp_servers: {other: {enabled: true}}\n',
                       b'desktop: {auto_continue: {enabled: false}}\nmcp_servers: {slime-readonly: {enabled: true}}\n']
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as provision:
                provision.bind(str(path))
                path.chmod(0o600)
                with patch('workflow.domains.hermes_agent.independent_sandbox_command.verify_hermes_runtime_integrity'):
                    for raw in configs:
                        fd = _open_sealed_bytes('fixture-config', raw)
                        try:
                            with self.assertRaises(ValueError):
                                build_sandbox_command(runtime, environment, home, path, fd, 123)
                        finally:
                            os.close(fd)

    def test_staged_release_cannot_use_legacy_environment(self):
        from workflow.domains.hermes_agent.independent_config_snapshot import _open_sealed_bytes
        from workflow.domains.hermes_agent.runtime_integrity import HERMES_RUNTIME_REVISION
        with tempfile.TemporaryDirectory(prefix='hermes-release-command-') as directory:
            root = Path(directory) / 'hermes-independent'
            releases = root / 'releases'
            runtime = releases / HERMES_RUNTIME_REVISION
            environment = runtime / '.venv'
            (environment / 'bin').mkdir(parents=True, mode=0o700)
            root.chmod(0o700)
            releases.chmod(0o700)
            (environment / 'bin/python').touch()
            home = root / 'home'
            home.mkdir(mode=0o700)
            path = root / 'provision.sock'
            fd = _open_sealed_bytes('fixture-config', b'desktop: {auto_continue: {enabled: false}}\n')
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as provision:
                    provision.bind(str(path))
                    path.chmod(0o600)
                    with patch('workflow.domains.hermes_agent.independent_sandbox_command.verify_hermes_runtime_integrity'), \
                         patch('workflow.domains.hermes_agent.independent_sandbox_command.shutil.which', return_value='/usr/bin/bwrap'):
                        command = build_sandbox_command(runtime, environment, home, path, fd, 123)
                        self.assertIn(str(environment), command)
                        with self.assertRaises(ValueError):
                            build_sandbox_command(runtime, root / 'venv', home, path, fd, 123)
            finally:
                os.close(fd)

    def test_command_rejects_unsealed_config_and_unsafe_socket(self):
        with tempfile.TemporaryDirectory(prefix='hermes-command-') as directory:
            root = Path(directory)
            runtime = root / 'hermes-agent-runtime'
            runtime.mkdir()
            environment = root / 'hermes-independent/venv'
            (environment / 'bin').mkdir(parents=True)
            (environment / 'bin/python').touch()
            home = root / 'home'
            home.mkdir(mode=0o700)
            path = root / 'provision.sock'
            fd = os.memfd_create('fixture-config', os.MFD_ALLOW_SEALING)
            os.write(fd, b'desktop: {auto_continue: {enabled: false}}\n')
            try:
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as provision:
                    provision.bind(str(path))
                    path.chmod(0o600)
                    with patch('workflow.domains.hermes_agent.independent_sandbox_command.verify_hermes_runtime_integrity'):
                        with self.assertRaises(ValueError):
                            build_sandbox_command(runtime, environment, home, path, fd, 123)
                        path.chmod(0o666)
                        with self.assertRaises(ValueError):
                            build_sandbox_command(runtime, environment, home, path, fd, 123)
            finally:
                os.close(fd)

    def test_spawn_failure_preserves_reservation_and_does_not_retry(self):
        with closing(sqlite3.connect(':memory:')) as db, \
             socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as provision, \
             socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            registry = IndependentProcessRegistry(db)
            read_fd, write_fd = os.pipe()
            command = ['/usr/bin/bwrap', '--unshare-all', '--clearenv', '--info-fd', str(write_fd), '--', '/bin/true']
            try:
                with patch('workflow.domains.hermes_agent.independent_sandbox_launch.subprocess.Popen', side_effect=OSError('failed')) as spawn:
                    result = launch_reserved_sandbox(registry, 'a' * 32, command, read_fd, write_fd, provision, listener, -1)
                    self.assertEqual((result.state, result.reason), ('unconfirmed', 'spawn_unconfirmed'))
                    self.assertIsNone(result.process)
                    self.assertEqual(registry.status()['state'], 'starting')
                    with self.assertRaises(ProcessRegistryConflict):
                        launch_reserved_sandbox(registry, 'b' * 32, command, read_fd, write_fd, provision, listener, -1)
                    self.assertEqual(spawn.call_count, 1)
                with self.assertRaises(OSError):
                    os.fstat(write_fd)
            finally:
                os.close(read_fd)
