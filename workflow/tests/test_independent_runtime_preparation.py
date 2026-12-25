"""임시 운영 루트에서 등록부 조회 경로와 준비 실패 시 쓰기 범위를 확인한다."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from workflow.domains.hermes_agent import independent_prepare as runtime_prepare_module
from workflow.domains.hermes_agent.independent_process_registry import open_private_process_registry
from workflow.domains.hermes_agent.runtime_integrity import HERMES_RUNTIME_REVISION


class IndependentRuntimePreparationTests(TestCase):
    def setUp(self):
        self.temporary_workspace_path = Path(self.enterContext(TemporaryDirectory()))
        self.independent_runtime_root = self.temporary_workspace_path / 'hermes-independent'
        self.independent_runtime_root.mkdir(mode=0o700)
        self.enterContext(patch.object(runtime_prepare_module, 'verify_hermes_runtime_integrity'))
        self.enterContext(patch.object(runtime_prepare_module, 'inspect_bubblewrap'))
        self.enterContext(patch.object(runtime_prepare_module, 'inspect_independent_lock'))
        self.inspect_python_dependencies = self.enterContext(patch.object(runtime_prepare_module, 'inspect_mcp_python'))

    def test_release_uses_shared_registry_and_its_own_python(self):
        staged_runtime_path = self.independent_runtime_root / 'releases' / HERMES_RUNTIME_REVISION
        staged_runtime_path.parent.mkdir(mode=0o700)
        staged_runtime_path.mkdir(mode=0o700)
        with open_private_process_registry(self.independent_runtime_root) as process_registry:
            process_registry.reserve('a' * 32)
        runtime_status_result = runtime_prepare_module.inspect_independent_runtime(staged_runtime_path)
        self.assertEqual(runtime_status_result['process_record'], {
            'state': 'starting', 'process_identity': 'unconfirmed', 'restart_safe': False,
        })
        self.inspect_python_dependencies.assert_called_with(staged_runtime_path / '.venv/bin/python')
        self.assertFalse((staged_runtime_path.parent / 'hermes-independent').exists())

    def test_legacy_runtime_keeps_separate_python_and_registry(self):
        legacy_runtime_path = self.temporary_workspace_path / 'hermes-agent-runtime'
        with open_private_process_registry(self.independent_runtime_root) as process_registry:
            process_registry.reserve('b' * 32)
        runtime_status_result = runtime_prepare_module.inspect_independent_runtime(legacy_runtime_path)
        self.assertEqual(runtime_status_result['process_record']['state'], 'starting')
        self.inspect_python_dependencies.assert_called_with(self.independent_runtime_root / 'venv/bin/python')

    def test_unsafe_release_parent_skips_registry_observation(self):
        from workflow.domains.hermes_agent import independent_process_registry as registry_storage_module

        staged_runtime_path = self.independent_runtime_root / 'releases' / HERMES_RUNTIME_REVISION
        staged_runtime_path.parent.mkdir()
        staged_runtime_path.parent.chmod(0o755)
        with patch.object(registry_storage_module, 'observe_private_process_registry') as observe_process_registry:
            runtime_status_result = runtime_prepare_module.inspect_independent_runtime(staged_runtime_path)
        observe_process_registry.assert_not_called()
        self.assertEqual(runtime_status_result['process_record'], {'state': 'unconfirmed'})
        self.assertEqual(runtime_status_result['independent_lock']['reason'], 'release_path_invalid')

    def test_unconfirmed_selection_stops_before_staging_skills(self):
        from workflow.domains.hermes_agent import independent_config_selection as config_selection_module

        with (
            patch.object(runtime_prepare_module, 'apply_runtime_defaults', return_value={'status': 'applied'}),
            patch.object(config_selection_module, 'read_config_for_launch', side_effect=ValueError()),
            patch.object(runtime_prepare_module, 'stage_runtime_skills') as stage_prepared_skills,
        ):
            preparation_status_result = runtime_prepare_module.prepare_independent_runtime(
                self.temporary_workspace_path, self.independent_runtime_root, self.temporary_workspace_path
            )
        self.assertEqual(preparation_status_result['reason'], 'config_selection_unconfirmed')
        stage_prepared_skills.assert_not_called()

    def test_skill_conflict_stops_before_secret_creation(self):
        from workflow.domains.hermes_agent import independent_secrets as runtime_secrets_module

        (self.temporary_workspace_path / '.local').mkdir()
        conflicting_skill_record = {'example': {'status': 'conflict', 'reason': 'local_skill_collision'}}
        with (
            patch.object(runtime_prepare_module, 'stage_runtime_skills', return_value=conflicting_skill_record),
            patch.object(runtime_secrets_module, 'prepare_server_secret') as prepare_runtime_secret,
        ):
            preparation_status_result = runtime_prepare_module.prepare_gateway_runtime(self.temporary_workspace_path)
        self.assertEqual(preparation_status_result['reason'], 'skill_conflict')
        self.assertEqual(preparation_status_result['conflicts'], {'example': 'local_skill_collision'})
        prepare_runtime_secret.assert_not_called()
        self.inspect_python_dependencies.assert_not_called()


class IndependentLockEnvironmentTests(TestCase):
    def test_offline_check_discards_inherited_uv_settings(self):
        import os
        import subprocess

        temporary_workspace_path = Path(self.enterContext(TemporaryDirectory()))
        independent_python_path = temporary_workspace_path / 'hermes-independent/venv'
        (independent_python_path / 'bin').mkdir(parents=True)
        (independent_python_path / 'bin/python').touch()
        (independent_python_path / 'pyvenv.cfg').touch()
        inherited_environment_values = {
            'VIRTUAL_ENV': '/other', 'UV_PROJECT_ENVIRONMENT': '/other', 'UV_OFFLINE': '0', 'PATH': '/usr/bin',
        }
        with (
            patch.dict(os.environ, inherited_environment_values, clear=True),
            patch.object(runtime_prepare_module, '_find_uv_executable', return_value='/usr/bin/uv'),
            patch.object(subprocess, 'run', side_effect=subprocess.TimeoutExpired('uv', 30)) as run_lock_check,
        ):
            lock_check_result = runtime_prepare_module.inspect_independent_lock(temporary_workspace_path / 'runtime')
            self.assertEqual(dict(os.environ), inherited_environment_values)
        self.assertEqual(lock_check_result, {'state': 'unavailable', 'reason': 'check_failed'})
        run_lock_check.assert_called_once()
        self.assertEqual(run_lock_check.call_args.kwargs['env'], {
            'UV_PROJECT_ENVIRONMENT': str(independent_python_path), 'PATH': '/usr/bin',
        })


class RuntimeDependencyProbeTests(TestCase):
    def test_missing_bubblewrap_skips_process_launch(self):
        with patch.object(runtime_prepare_module.shutil, 'which', return_value=None), \
                patch.object(runtime_prepare_module.subprocess, 'run') as run_probe_process:
            self.assertEqual(runtime_prepare_module.inspect_bubblewrap(), {
                'state': 'unavailable', 'reason': 'bubblewrap_missing',
            })
            run_probe_process.assert_not_called()

    def test_isolated_python_reports_all_requested_packages(self):
        dependency_check_result = runtime_prepare_module.inspect_mcp_python(sys.executable)
        self.assertEqual(set(dependency_check_result['versions']), {'mcp', 'httpx2', 'starlette'})

    def test_invalid_package_report_is_an_inspection_failure(self):
        with patch.object(runtime_prepare_module.subprocess, 'run') as run_probe_process:
            run_probe_process.return_value.returncode = 0
            for invalid_probe_output in ('invalid', '[]', '{"mcp": null}'):
                with self.subTest(output=invalid_probe_output):
                    run_probe_process.return_value.stdout = invalid_probe_output
                    self.assertEqual(runtime_prepare_module.inspect_mcp_python(sys.executable), {
                        'state': 'unavailable', 'reason': 'inspection_failed',
                    })
