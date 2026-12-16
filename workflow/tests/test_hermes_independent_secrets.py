import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from workflow.domains.hermes_agent.independent_secrets import open_sealed_server_secret, prepare_server_secret


class IndependentSecretTests(unittest.TestCase):
    def test_hermes_reads_sealed_fixture_via_inherited_descriptor(self):
        workspace = Path(__file__).resolve().parents[2]
        runtime = workspace / '.local/hermes-agent-runtime'
        python = runtime / '.venv/bin/python'
        if not python.is_file():
            self.skipTest('고정 Hermes 실행 환경이 없습니다.')
        with tempfile.TemporaryDirectory(prefix='hermes-token-contract-') as directory:
            root = Path(directory)
            prepare_server_secret(root)
            (root / 'secrets/server-token').write_bytes(b'a' * 64 + b'\n')
            fd = open_sealed_server_secret(root)
            try:
                env = dict(os.environ, HOME=directory, HERMES_HOME=str(root / 'home'),
                           HERMES_DASHBOARD_SESSION_TOKEN=f'file:/proc/self/fd/{fd}', PYTHONDONTWRITEBYTECODE='1')
                program = r'''
import os
from starlette.testclient import TestClient
import hermes_cli.web_server as server
fd = int(os.environ.pop('HERMES_DASHBOARD_SESSION_TOKEN').rsplit('/', 1)[1])
os.close(fd)
with TestClient(server.app, base_url='http://127.0.0.1:9119') as client:
    assert client.get('/api/host/identity').status_code == 401
    assert client.get('/api/host/identity', headers={'X-Hermes-Session-Token': 'wrong'}).status_code == 401
    assert client.get('/api/host/identity', headers={'X-Hermes-Session-Token': 'a' * 64}).status_code == 200
'''
                result = subprocess.run([str(python), '-B', '-c',
                                         program],
                                        cwd=runtime, env=env, pass_fds=(fd,), capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stderr[-2000:])
            finally:
                os.close(fd)

    def test_sealed_secret_keeps_snapshot_and_rejects_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            prepare_server_secret(root)
            path = root / 'secrets/server-token'
            original = path.read_bytes()
            fd = open_sealed_server_secret(root)
            try:
                path.write_bytes(b'a' * 64 + b'\n')
                self.assertEqual(os.read(fd, 66), original)
                with self.assertRaises(OSError):
                    os.write(fd, b'modified')
            finally:
                os.close(fd)
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                open_sealed_server_secret(root)

    def test_create_preserve_and_reject_unsafe_permissions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertEqual(prepare_server_secret(root), {'state': 'created'})
            path = root / 'secrets/server-token'
            value = path.read_bytes()
            self.assertEqual(len(value), 65)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(prepare_server_secret(root), {'state': 'preserved'})
            self.assertEqual(path.read_bytes(), value)
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                prepare_server_secret(root)
            self.assertEqual(path.read_bytes(), value)

    def test_symlink_is_not_followed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / 'target'
            target.write_text('unchanged')
            secrets_dir = root / 'secrets'
            secrets_dir.mkdir(mode=0o700)
            (secrets_dir / 'server-token').symlink_to(target)
            with self.assertRaises(OSError):
                prepare_server_secret(root)
            self.assertEqual(target.read_text(), 'unchanged')
