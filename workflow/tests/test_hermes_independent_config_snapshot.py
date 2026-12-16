import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workflow.domains.hermes_agent.independent_config_snapshot import open_sealed_config


class IndependentConfigSnapshotTests(unittest.TestCase):
    def test_isolated_probe_uses_sealed_config_and_closed_environment(self):
        import subprocess
        from workflow.domains.hermes_agent.independent_effective_policy import inspect_isolated_snapshot_policy
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, environment, home = root / 'runtime', root / 'venv', root / 'home'
            runtime.mkdir()
            (environment / 'bin').mkdir(parents=True)
            (environment / 'bin/python').touch()
            home.mkdir()
            (home / 'config.yaml').write_text('desktop: {auto_continue: {enabled: false}}\n')
            fd = open_sealed_config(home)
            try:
                with patch('workflow.domains.hermes_agent.independent_effective_policy.shutil.which', return_value='/usr/bin/bwrap'), \
                     patch('workflow.domains.hermes_agent.independent_effective_policy.subprocess.run') as run:
                    run.return_value = subprocess.CompletedProcess([], 0)
                    self.assertEqual(inspect_isolated_snapshot_policy(fd, runtime, environment)['state'], 'observed_disabled')
                    command = run.call_args.args[0]
                    self.assertIn('--unshare-all', command)
                    self.assertIn('--clearenv', command)
                    self.assertEqual(command[command.index('--ro-bind-data') + 1], str(fd))
                    self.assertEqual(run.call_args.kwargs['pass_fds'], (fd,))
                    run.return_value = subprocess.CompletedProcess([], 1)
                    self.assertEqual(inspect_isolated_snapshot_policy(fd, runtime, environment)['state'], 'unconfirmed')
            finally:
                os.close(fd)

    def test_effective_probe_uses_sealed_bytes_and_refuses_mutable_overlay(self):
        from workflow.domains.hermes_agent.independent_effective_policy import inspect_sealed_auto_continue
        workspace = Path(__file__).resolve().parents[2]
        runtime = workspace / '.local/hermes-agent-runtime'
        python = runtime / '.venv/bin/python'
        if not python.is_file():
            self.skipTest('고정 Hermes 실행 환경이 없습니다.')
        with tempfile.TemporaryDirectory(prefix='hermes-sealed-policy-') as directory:
            root = Path(directory)
            home = root / 'home'
            home.mkdir()
            config = home / 'config.yaml'
            config.write_text('desktop: {auto_continue: {enabled: false}}\n')
            env = {'PATH': '/usr/bin:/bin', 'HOME': str(root), 'HERMES_HOME': str(home),
                   'HERMES_MANAGED_DIR': str(root / 'managed')}
            fd = open_sealed_config(home)
            try:
                config.write_text('desktop: {auto_continue: {enabled: true}}\n')
                result = inspect_sealed_auto_continue(fd, python, runtime, env)
                self.assertEqual(result['state'], 'observed_disabled')
                (root / 'managed').mkdir()
                result = inspect_sealed_auto_continue(fd, python, runtime, env)
                self.assertEqual(result['reason'], 'managed_or_worker_overlay')
                env['HERMES_CONFIG_BACKEND'] = 'remote'
                result = inspect_sealed_auto_continue(fd, python, runtime, env)
                self.assertEqual(result['reason'], 'config_backend')
            finally:
                os.close(fd)

    def test_validated_snapshot_is_immutable_when_operator_changes_file(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            config = home / 'config.yaml'
            original = b'desktop: {auto_continue: {enabled: false}}\n'
            config.write_bytes(original)
            fd = open_sealed_config(home)
            try:
                config.write_bytes(b'desktop: {auto_continue: {enabled: true}}\n')
                self.assertEqual(os.read(fd, 4096), original)
                with self.assertRaises(OSError):
                    os.write(fd, b'changed')
            finally:
                os.close(fd)
            with self.assertRaises(ValueError):
                open_sealed_config(home)
