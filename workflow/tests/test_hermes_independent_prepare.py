import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow.domains.hermes_agent.independent_prepare import inspect_bubblewrap, inspect_independent_lock, inspect_mcp_dependencies, prepare_independent_runtime


class IndependentPrepareTests(unittest.TestCase):
    @patch('workflow.domains.hermes_agent.independent_prepare.verify_hermes_runtime_integrity')
    def test_prepare_accepts_verified_backup_selection(self, _verify):
        from workflow.domains.hermes_agent.runtime_home import apply_runtime_defaults
        from workflow.domains.hermes_agent.independent_config_selection import create_config_backup, preview_config_backup, select_config_backup
        workspace = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / 'home'
            apply_runtime_defaults(home)
            backup = create_config_backup(home)
            config = home / 'config.yaml'
            config.write_text(config.read_text() + '\noperator_marker: current\n')
            preview = preview_config_backup(home, backup['backup_sha256'])
            select_config_backup(home, backup['backup_sha256'], preview['current_sha256'], preview['selection_revision'])
            result = prepare_independent_runtime('/runtime', home, workspace)
            self.assertEqual(result['state'], 'prepared')
            self.assertEqual(result['config']['source'], 'backup')
            self.assertIn('operator_marker: current', config.read_text())
            config.write_text(config.read_text() + 'operator_edit: later\n')
            self.assertEqual(prepare_independent_runtime('/runtime', home, workspace)['state'], 'blocked')

    @patch('workflow.domains.hermes_agent.independent_prepare.verify_hermes_runtime_integrity')
    def test_prepare_uses_selected_candidate_and_rejects_later_edit(self, _verify):
        from workflow.domains.hermes_agent.runtime_home import DEFAULTS, apply_runtime_defaults
        from workflow.domains.hermes_agent.independent_config_selection import preview_config_candidate, select_config_candidate
        workspace = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            root, home = Path(directory), Path(directory) / 'home'
            old = root / 'old-defaults'
            old.mkdir()
            template = (DEFAULTS / 'config.yaml').read_text()
            (old / 'config.yaml').write_text(template.replace('max_turns: 20', 'max_turns: 19'))
            apply_runtime_defaults(home, old)
            config = home / 'config.yaml'
            config.write_text(config.read_text() + '\noperator_marker: preserved\n')
            preview = preview_config_candidate(home)
            expected = {key: preview[key] for key in ('base_sha256', 'current_sha256', 'desired_sha256', 'candidate_sha256')}
            select_config_candidate(home, expected, preview['selection_revision'])
            prepared = prepare_independent_runtime('/runtime', home, workspace)
            self.assertEqual(prepared['state'], 'prepared')
            self.assertEqual(prepared['config']['status'], 'selected')
            self.assertIn('max_turns: 19', config.read_text())
            config.write_text(config.read_text() + 'operator_edit: later\n')
            blocked = prepare_independent_runtime('/runtime', home, workspace)
            self.assertEqual(blocked['state'], 'blocked')
            self.assertEqual(blocked['reason'], 'config_conflict')

    def test_effective_policy_detects_managed_override(self):
        from workflow.domains.hermes_agent.independent_effective_policy import inspect_effective_auto_continue
        workspace = Path(__file__).resolve().parents[2]
        runtime = workspace / '.local/hermes-agent-runtime'
        python = runtime / '.venv/bin/python'
        if not python.is_file():
            self.skipTest('고정 Hermes 실행 환경이 없습니다.')
        with tempfile.TemporaryDirectory(prefix='hermes-policy-') as directory:
            root = Path(directory)
            home, managed = root / 'home', root / 'managed'
            home.mkdir()
            managed.mkdir()
            (home / 'config.yaml').write_text('desktop: {auto_continue: {enabled: false}}\n')
            env = {'PATH': '/usr/bin:/bin', 'HOME': str(root), 'HERMES_HOME': str(home),
                   'HERMES_MANAGED_DIR': str(managed), 'PYTHONDONTWRITEBYTECODE': '1'}
            result = inspect_effective_auto_continue(python, runtime, home, env)
            self.assertEqual(result['state'], 'observed_disabled')
            (managed / 'config.yaml').write_text('desktop: {auto_continue: {enabled: true}}\n')
            result = inspect_effective_auto_continue(python, runtime, home, env)
            self.assertEqual(result['state'], 'enabled')
            (home / 'config.yaml').write_text('desktop: {auto_continue: {enabled: false, enabled: true}}\n')
            result = inspect_effective_auto_continue(python, runtime, home, env)
            self.assertEqual(result['reason'], 'raw_policy')

    def test_independent_lock_check_is_offline_and_never_syncs(self):
        import subprocess
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime = root / '.local/hermes-agent-runtime'
            environment = root / '.local/hermes-independent/venv'
            (environment / 'bin').mkdir(parents=True)
            (environment / 'bin/python').touch()
            (environment / 'pyvenv.cfg').touch()
            uv = root / 'management/bin/uv'
            uv.parent.mkdir(parents=True)
            uv.touch(mode=0o755)
            with patch('workflow.common.management_environment.resolve_management_environment', return_value=root / 'management'), \
                 patch('workflow.domains.hermes_agent.independent_prepare.subprocess.run') as run:
                run.return_value = subprocess.CompletedProcess([], 0)
                self.assertEqual(inspect_independent_lock(runtime)['state'], 'metadata_matched')
                command = run.call_args.args[0]
                self.assertTrue({'--check', '--locked', '--offline', '--no-cache'}.issubset(command))
                self.assertEqual(run.call_args.kwargs['env']['UV_PROJECT_ENVIRONMENT'], str(environment))
                run.return_value = subprocess.CompletedProcess([], 1)
                self.assertEqual(inspect_independent_lock(runtime)['reason'], 'check_failed')

    def test_release_uses_own_environment_and_requires_private_parent(self):
        from workflow.domains.hermes_agent.independent_prepare import independent_environment_for_runtime
        from workflow.domains.hermes_agent.runtime_integrity import HERMES_RUNTIME_REVISION
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / 'hermes-independent'
            releases = root / 'releases'
            releases.mkdir(parents=True, mode=0o700)
            root.chmod(0o700)
            runtime = releases / HERMES_RUNTIME_REVISION
            self.assertEqual(independent_environment_for_runtime(runtime), runtime / '.venv')
            releases.chmod(0o755)
            with self.assertRaises(ValueError):
                independent_environment_for_runtime(runtime)
            self.assertEqual(inspect_independent_lock(runtime)['reason'], 'release_path_invalid')

    def test_gateway_prepares_only_fixed_private_home_and_preserves_conflicts(self):
        import shutil
        from workflow.common.management_gateway import identify_management_command, resolve_management_command
        from workflow.domains.hermes_agent import service
        command = 'hermes-independent-prepare'
        method, route = resolve_management_command('hermes-agent', command, {})
        self.assertEqual(identify_management_command(route, method, {}), ('hermes-agent', command, {}))
        source = Path(__file__).resolve().parents[2] / 'workflow/domains/hermes_agent/skills'
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / '.local').mkdir()
            target = root / 'workflow/domains/hermes_agent/skills'
            shutil.copytree(source, target)
            manager = service.HermesServiceManager(root / 'jobs', root / 'sessions')
            with patch.object(service, 'WORKFLOW_ROOT_DIRECTORY', root), \
                 patch('workflow.domains.hermes_agent.independent_prepare.verify_hermes_runtime_integrity'), \
                 patch('workflow.domains.hermes_agent.independent_prepare.inspect_bubblewrap', return_value={'state': 'unavailable'}):
                result = manager.execute_hermes_command(command, {})
                self.assertEqual(result['state'], 'prepared')
                self.assertEqual(result['integration'], 'not_connected')
                home = root / '.local/hermes-independent/home'
                self.assertEqual((home.parent.stat().st_mode & 0o777), 0o700)
                (home / 'config.yaml').write_text('operator: true\n')
                self.assertEqual(manager.execute_hermes_command(command, {})['reason'], 'config_conflict')
                self.assertEqual((home / 'config.yaml').read_text(), 'operator: true\n')
                with self.assertRaises(ValueError):
                    manager.execute_hermes_command(command, {'path': '/tmp/elsewhere'})

    def test_gateway_status_is_observation_only_and_rejects_inputs(self):
        from workflow.common.management_gateway import identify_management_command, resolve_management_command
        from workflow.domains.hermes_agent.service import HermesServiceManager
        command = 'hermes-independent-status'
        method, route = resolve_management_command('hermes-agent', command, {})
        self.assertEqual(identify_management_command(route, method, {}), ('hermes-agent', command, {}))
        with tempfile.TemporaryDirectory() as directory:
            manager = HermesServiceManager(Path(directory) / 'jobs', Path(directory) / 'sessions')
            with patch('workflow.domains.hermes_agent.service.WORKFLOW_ROOT_DIRECTORY', Path(directory)), \
                 patch('workflow.domains.hermes_agent.independent_prepare.verify_hermes_runtime_integrity'), \
                 patch('workflow.domains.hermes_agent.independent_prepare.inspect_mcp_dependencies', return_value={'state': 'unavailable'}), \
                 patch('workflow.domains.hermes_agent.independent_prepare.inspect_bubblewrap', return_value={'state': 'unavailable'}):
                result = manager.execute_hermes_command(command, {})
            self.assertEqual(result['integration'], 'not_connected')
            self.assertEqual(result['process_state'], 'unobserved')
            self.assertEqual(result['process_record']['state'], 'not_recorded')
            self.assertFalse((Path(directory) / '.local').exists())
            self.assertEqual(result['runtime_integrity']['state'], 'verified')
            self.assertEqual(result['tool_isolation']['state'], 'unverified')
            self.assertEqual(result['effective_policy']['state'], 'unverified')
            self.assertFalse((Path(directory) / 'jobs').exists())
            with self.assertRaises(ValueError):
                manager.execute_hermes_command(command, {'start': True})

    @patch('workflow.domains.hermes_agent.independent_prepare.shutil.which', return_value='/usr/bin/bwrap')
    @patch('workflow.domains.hermes_agent.independent_prepare.subprocess.run')
    def test_sandbox_probe_does_not_fallback_on_namespace_failure(self, run, _which):
        import subprocess
        run.return_value = subprocess.CompletedProcess([], 1)
        self.assertEqual(inspect_bubblewrap(), {'state': 'unavailable', 'reason': 'namespace_unavailable'})
        command = run.call_args.args[0]
        self.assertIn('--unshare-all', command)
        self.assertIn('--clearenv', command)
        self.assertIn('/lib64', command)
        self.assertEqual(command[-1], '/bin/true')
        run.assert_called_once()
        run.side_effect = subprocess.TimeoutExpired(command, 10)
        self.assertEqual(inspect_bubblewrap()['reason'], 'probe_failed')

    @patch('workflow.domains.hermes_agent.independent_prepare.verify_hermes_runtime_integrity')
    def test_prepare_and_block_modified_config(self, verify):
        workspace = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / 'home'
            result = prepare_independent_runtime('/runtime', home, workspace)
            verify.assert_called_with(Path('/runtime'))
            self.assertEqual(result['state'], 'prepared')
            self.assertGreater(result['skill_count'], 0)
            self.assertEqual(result['mcp_dependencies']['reason'], 'python_missing')
            (home / 'config.yaml').write_text('operator: true\n')
            result = prepare_independent_runtime('/runtime', home, workspace)
            self.assertEqual(result['reason'], 'config_conflict')
            self.assertEqual(result['reconciliation']['state'], 'unchanged')
            self.assertEqual(result['reconciliation']['reason'], 'no_upstream_change')
            self.assertEqual((home / 'config.yaml').read_text(), 'operator: true\n')

    @patch('workflow.domains.hermes_agent.independent_prepare.verify_hermes_runtime_integrity', side_effect=ValueError('invalid runtime'))
    def test_failed_integrity_does_not_create_home(self, _verify):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory) / 'home'
            with self.assertRaises(ValueError):
                prepare_independent_runtime('/runtime', home, directory)
            self.assertFalse(home.exists())

    def test_dependency_check_reports_missing_and_matching_versions(self):
        import json
        import subprocess
        with tempfile.TemporaryDirectory() as directory:
            python = Path(directory) / '.venv/bin/python'
            python.parent.mkdir(parents=True)
            python.touch()
            versions = {'mcp': None, 'httpx2': '2.15.1', 'starlette': '1.9.0'}
            with patch('workflow.domains.hermes_agent.independent_prepare.subprocess.run') as run:
                run.return_value = subprocess.CompletedProcess([], 0, json.dumps(versions), '')
                self.assertEqual(inspect_mcp_dependencies(directory)['reason'], 'version_mismatch')
                versions['mcp'] = '2.3.0'
                run.return_value = subprocess.CompletedProcess([], 0, json.dumps(versions), '')
                self.assertEqual(inspect_mcp_dependencies(directory)['state'], 'available')
