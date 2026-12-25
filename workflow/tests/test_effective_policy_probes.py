"""자동 계속 정책 검사의 실행 경계와 결과 계약을 확인한다."""
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from workflow.domains.hermes_agent import independent_effective_policy as effective_policy_module
from workflow.domains.hermes_agent.independent_config_snapshot import open_sealed_config

DISABLED_POLICY_BYTES = b'desktop: {auto_continue: {enabled: false}}\n'


class PolicyProbeTests(TestCase):
    def setUp(self):
        self.runtime_home_path = Path(self.enterContext(TemporaryDirectory()))
        (self.runtime_home_path / 'config.yaml').write_bytes(DISABLED_POLICY_BYTES)
        self.runtime_environment_path = self.runtime_home_path / 'venv'
        (self.runtime_environment_path / 'bin').mkdir(parents=True)
        self.runtime_python_path = self.runtime_environment_path / 'bin/python'
        self.runtime_python_path.touch()
        self.launch_environment_values = {'HERMES_HOME': str(self.runtime_home_path)}
        self.snapshot_file_descriptor = open_sealed_config(self.runtime_home_path)
        self.addCleanup(os.close, self.snapshot_file_descriptor)
        self.enterContext(patch.object(shutil, 'which', return_value='/usr/bin/bwrap'))
        self.run_policy_probe = self.enterContext(patch.object(subprocess, 'run'))

    def _inspect_sealed_policy(self, config_file_descriptor):
        return effective_policy_module.inspect_sealed_auto_continue(
            config_file_descriptor, self.runtime_python_path, self.runtime_home_path, self.launch_environment_values
        )

    def _inspect_isolated_policy(self):
        return effective_policy_module.inspect_isolated_snapshot_policy(
            self.snapshot_file_descriptor, self.runtime_home_path, self.runtime_environment_path
        )

    def test_only_direct_snapshot_observation_exposes_specific_rejection(self):
        for probe_exit_code, expected_failure_reason in (
            (11, 'managed_or_worker_overlay'), (12, 'profile_mismatch'), (13, 'config_backend'), (99, 'inspection_failed')
        ):
            with self.subTest(code=probe_exit_code):
                self.run_policy_probe.return_value.returncode = probe_exit_code
                self.assertEqual(self._inspect_sealed_policy(self.snapshot_file_descriptor), {
                    'state': 'unconfirmed', 'reason': expected_failure_reason,
                })
                self.assertEqual(self._inspect_isolated_policy()['reason'], 'inspection_failed')
                home_policy_result = effective_policy_module.inspect_effective_auto_continue(
                    self.runtime_python_path, self.runtime_home_path, self.runtime_home_path, self.launch_environment_values
                )
                self.assertEqual(home_policy_result['reason'], 'inspection_failed')

    def test_isolated_timeout_rewinds_caller_descriptor(self):
        def consume_snapshot_before_timeout(*probe_arguments, **probe_options):
            self.assertEqual(os.read(self.snapshot_file_descriptor, 4096), DISABLED_POLICY_BYTES)
            raise subprocess.TimeoutExpired(probe_arguments[0], probe_options['timeout'])

        os.lseek(self.snapshot_file_descriptor, 3, os.SEEK_SET)
        self.run_policy_probe.side_effect = consume_snapshot_before_timeout
        self.assertEqual(self._inspect_isolated_policy(), {'state': 'unconfirmed', 'reason': 'inspection_failed'})
        self.assertEqual(os.lseek(self.snapshot_file_descriptor, 0, os.SEEK_CUR), 0)
        self.run_policy_probe.assert_called_once()

    def test_direct_read_preserves_position_and_rejects_enabled_policy(self):
        os.lseek(self.snapshot_file_descriptor, 3, os.SEEK_SET)
        self.run_policy_probe.return_value.returncode = 10
        self.assertEqual(self._inspect_sealed_policy(self.snapshot_file_descriptor), {
            'state': 'enabled', 'reason': 'effective_auto_continue',
        })
        self.assertEqual(os.lseek(self.snapshot_file_descriptor, 0, os.SEEK_CUR), 3)
        self.assertEqual(self.run_policy_probe.call_args.kwargs['pass_fds'], (self.snapshot_file_descriptor,))

    def test_unsealed_snapshot_never_starts_probe(self):
        mutable_file_descriptor = os.memfd_create('fixture-config', os.MFD_ALLOW_SEALING)
        self.addCleanup(os.close, mutable_file_descriptor)
        os.write(mutable_file_descriptor, DISABLED_POLICY_BYTES)
        self.assertEqual(self._inspect_sealed_policy(mutable_file_descriptor), {
            'state': 'unconfirmed', 'reason': 'config_unsealed',
        })
        self.run_policy_probe.assert_not_called()


class IsolatedPolicyIntegrationTests(TestCase):
    def test_sealed_policy_in_bubblewrap(self):
        from workflow.domains.hermes_agent.independent_prepare import inspect_bubblewrap

        local_workspace_path = Path(__file__).resolve().parents[2] / '.local'
        runtime_source_path = local_workspace_path / 'hermes-agent-runtime'
        python_environment_path = local_workspace_path / 'hermes-independent/venv'
        if not runtime_source_path.is_dir() or not (python_environment_path / 'bin/python').is_file():
            self.skipTest('독립 Hermes 실행 환경이 없습니다.')
        if inspect_bubblewrap()['state'] != 'available':
            self.skipTest('현재 환경에서 bubblewrap을 사용할 수 없습니다.')
        temporary_config_home = Path(self.enterContext(TemporaryDirectory()))
        (temporary_config_home / 'config.yaml').write_bytes(DISABLED_POLICY_BYTES)
        snapshot_file_descriptor = open_sealed_config(temporary_config_home)
        self.addCleanup(os.close, snapshot_file_descriptor)
        self.assertEqual(effective_policy_module.inspect_isolated_snapshot_policy(
            snapshot_file_descriptor, runtime_source_path, python_environment_path
        ), {'state': 'observed_disabled'})
        self.assertEqual(os.read(snapshot_file_descriptor, 4096), DISABLED_POLICY_BYTES)
