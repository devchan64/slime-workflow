from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from workflow.domains.hermes_agent.independent_boundary_probe import inspect_isolated_workspace


class IndependentBoundaryProbeTests(unittest.TestCase):
    def test_gateway_boundary_check_has_fixed_paths_and_rejects_input(self):
        from workflow.common.management_gateway import identify_management_command, resolve_management_command
        from workflow.domains.hermes_agent import service
        name = 'hermes-independent-boundary-check'
        method, route = resolve_management_command('hermes-agent', name, {})
        self.assertEqual(identify_management_command(route, method, {}), ('hermes-agent', name, {}))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manager = service.HermesServiceManager(root / 'jobs', root / 'sessions')
            with patch.object(service, 'WORKFLOW_ROOT_DIRECTORY', root), \
                 patch('workflow.domains.hermes_agent.independent_boundary_probe.inspect_isolated_workspace', return_value={'state': 'observed'}) as inspect, \
                 patch('workflow.domains.hermes_agent.independent_boundary_probe.inspect_direct_workspace_masks', return_value={'state': 'observed'}) as inspect_masks:
                result = manager.execute_hermes_command(name, {})
                self.assertEqual(result['state'], 'observed')
                self.assertEqual(result['integration'], 'not_connected')
                self.assertEqual(result['direct_workspace']['state'], 'observed')
                inspect.assert_called_once_with(root / '.local/hermes-agent-runtime', root / '.local/hermes-independent/venv')
                inspect_masks.assert_called_once_with(root / '.local/hermes-agent-runtime', root / '.local/hermes-independent/venv')
                with self.assertRaises(ValueError):
                    manager.execute_hermes_command(name, {'path': '/tmp'})

    def test_partial_boundary_observation_preserves_both_results(self):
        from workflow.domains.hermes_agent import independent_boundary_probe, independent_prepare

        observed_probe_result = {'state': 'observed'}
        failed_probe_result = {'state': 'unconfirmed', 'reason': 'runtime_unavailable'}
        for isolated_workspace_result, direct_workspace_result in (
            (observed_probe_result, failed_probe_result),
            (failed_probe_result, observed_probe_result),
        ):
            with self.subTest(isolation=isolated_workspace_result):
                with patch.object(independent_boundary_probe, 'inspect_isolated_workspace',
                                  return_value=isolated_workspace_result), \
                     patch.object(independent_boundary_probe, 'inspect_direct_workspace_masks',
                                  return_value=direct_workspace_result):
                    boundary_check_result = independent_prepare.inspect_gateway_boundary(Path.cwd())
                self.assertEqual(boundary_check_result, {
                    'state': 'unconfirmed',
                    'isolation': isolated_workspace_result,
                    'direct_workspace': direct_workspace_result,
                    'integration': 'not_connected',
                })

    def test_probe_checks_result_and_workspace_write(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, environment = root / 'runtime', root / 'venv'
            runtime.mkdir()
            (environment / 'bin').mkdir(parents=True)
            (environment / 'bin/python').touch()
            def run(command, **kwargs):
                workspace = Path(command[command.index('--bind') + 1])
                (workspace / 'inside-probe').write_bytes(b'workspace fixture')
                self.assertIn('--unshare-all', command)
                self.assertIn('--clearenv', command)
                return subprocess.CompletedProcess(command, 0)
            with patch('workflow.domains.hermes_agent.independent_boundary_probe.shutil.which', return_value='/usr/bin/bwrap'), \
                 patch('workflow.domains.hermes_agent.independent_boundary_probe.subprocess.run', side_effect=run):
                self.assertEqual(inspect_isolated_workspace(runtime, environment)['state'], 'observed')
            with patch('workflow.domains.hermes_agent.independent_boundary_probe.shutil.which', return_value='/usr/bin/bwrap'), \
                 patch('workflow.domains.hermes_agent.independent_boundary_probe.subprocess.run', return_value=subprocess.CompletedProcess([], 1)):
                self.assertEqual(inspect_isolated_workspace(runtime, environment)['state'], 'unconfirmed')

    def test_external_python_runtime_has_separate_readonly_mount(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            runtime, environment, python_runtime = root / 'runtime', root / 'venv', root / 'tools'
            runtime.mkdir()
            python_runtime.mkdir()
            (environment / 'bin').mkdir(parents=True)
            (environment / 'bin/python').touch()
            def run(command, **kwargs):
                workspace = Path(command[command.index('--bind') + 1])
                (workspace / 'inside-probe').write_bytes(b'workspace fixture')
                self.assertIn('/venv/bin/python', command)
                self.assertEqual(command[command.index(str(python_runtime)) - 1], '--ro-bind')
                return subprocess.CompletedProcess(command, 0)
            with patch('workflow.domains.hermes_agent.independent_boundary_probe.shutil.which', return_value='/usr/bin/bwrap'), \
                 patch('workflow.domains.hermes_agent.independent_boundary_probe.subprocess.run', side_effect=run):
                self.assertEqual(inspect_isolated_workspace(runtime, environment, python_runtime=python_runtime)['state'], 'observed')


class BoundaryRuntimeValidationTests(unittest.TestCase):
    def setUp(self):
        from workflow.domains.hermes_agent import independent_boundary_probe

        self.boundary_probe_module = independent_boundary_probe
        self.temporary_root_path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.runtime_source_path = self.temporary_root_path / 'runtime'
        self.runtime_source_path.mkdir()
        self.python_environment_path = self.temporary_root_path / 'venv'
        (self.python_environment_path / 'bin').mkdir(parents=True)
        (self.python_environment_path / 'bin/python').touch()
        self.find_probe_tool = self.enterContext(patch.object(independent_boundary_probe.shutil, 'which'))

    def test_invalid_paths_stop_both_checks_before_tool_lookup(self):
        linked_runtime_path = self.temporary_root_path / 'linked'
        linked_runtime_path.symlink_to(self.runtime_source_path)
        for inspect_workspace_boundary in (
            self.boundary_probe_module.inspect_isolated_workspace,
            self.boundary_probe_module.inspect_direct_workspace_masks,
        ):
            for runtime_source_path, external_python_path in (
                (linked_runtime_path, None),
                (self.runtime_source_path, Path('relative')),
                (self.runtime_source_path, linked_runtime_path),
            ):
                with self.subTest(probe=inspect_workspace_boundary.__name__, external=external_python_path):
                    boundary_probe_result = inspect_workspace_boundary(
                        runtime_source_path, self.python_environment_path, python_runtime=external_python_path,
                    )
                    self.assertEqual(boundary_probe_result, {'state': 'unconfirmed', 'reason': 'runtime_unavailable'})
        self.find_probe_tool.assert_not_called()

    def test_missing_tools_keep_distinct_failure_reasons(self):
        self.find_probe_tool.return_value = None
        self.assertEqual(inspect_isolated_workspace(self.runtime_source_path, self.python_environment_path),
                         {'state': 'unconfirmed', 'reason': 'bubblewrap_missing'})
        self.find_probe_tool.side_effect = ['/usr/bin/bwrap', None]
        self.assertEqual(self.boundary_probe_module.inspect_direct_workspace_masks(
            self.runtime_source_path, self.python_environment_path,
        ), {'state': 'unconfirmed', 'reason': 'tool_missing'})

    def test_successful_process_without_workspace_write_is_unconfirmed(self):
        with patch.object(self.boundary_probe_module, '_run_boundary_probe', return_value=True) as run_boundary_probe:
            isolated_probe_result = inspect_isolated_workspace(self.runtime_source_path, self.python_environment_path)
            direct_probe_result = self.boundary_probe_module.inspect_direct_workspace_masks(
                self.runtime_source_path, self.python_environment_path,
            )
        self.assertEqual(run_boundary_probe.call_count, 2)
        self.assertEqual(isolated_probe_result, {'state': 'unconfirmed', 'reason': 'boundary_probe_failed'})
        self.assertEqual(direct_probe_result, {'state': 'unconfirmed', 'reason': 'mask_probe_failed'})

    def test_direct_probe_requires_both_private_files_to_be_preserved(self):
        probe_repository_path = self.temporary_root_path / 'repo'
        self.boundary_probe_module._prepare_probe_repository(probe_repository_path)
        (probe_repository_path / 'tracked.txt').write_text('after')
        for private_file_path in (probe_repository_path / '.env', probe_repository_path / '.local/credential'):
            with self.subTest(path=private_file_path):
                self.assertTrue(self.boundary_probe_module._direct_files_match(probe_repository_path))
                private_file_path.write_text('changed')
                self.assertFalse(self.boundary_probe_module._direct_files_match(probe_repository_path))
                private_file_path.write_text('private fixture')
