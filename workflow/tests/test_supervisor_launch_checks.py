"""임시 Unix 소켓만 열고 실제 실행 없이 기동 실패 시 정리 범위를 확인한다."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from workflow.domains.hermes_agent import independent_supervisor as supervisor_runtime_module
from workflow.domains.hermes_agent.independent_sandbox_launch import SandboxLaunchAttempt


class SupervisorLaunchChecks(TestCase):
    def setUp(self):
        temporary_runtime_root = Path(self.enterContext(TemporaryDirectory()))
        self.control_socket_directory = temporary_runtime_root / 'sockets'
        self.current_runtime_supervisor = supervisor_runtime_module.IndependentRuntimeSupervisor(
            temporary_runtime_root / 'runtime', temporary_runtime_root, None, 8771
        )
        self.addCleanup(self.current_runtime_supervisor.close_observation)
        self.enterContext(patch.multiple(
            supervisor_runtime_module,
            inspect_bubblewrap=lambda: {'state': 'available'},
            inspect_independent_lock=lambda _: {'state': 'metadata_matched'},
            _runtime_binding=lambda *_: {},
            open_launch_config=lambda _: (os.open(os.devnull, os.O_RDONLY), None),
            open_sealed_server_secret=lambda _: os.open(os.devnull, os.O_RDONLY),
        ))
        registry_context_factory = self.enterContext(
            patch.object(supervisor_runtime_module, 'open_private_process_registry')
        )
        self.process_registry_mock = registry_context_factory.return_value.__enter__.return_value
        self.process_registry_mock.status.return_value = {'state': 'not_reserved'}
        self.build_sandbox_command = self.enterContext(patch.object(supervisor_runtime_module, 'build_sandbox_command'))
        self.launch_reserved_sandbox = self.enterContext(patch.object(supervisor_runtime_module, 'launch_reserved_sandbox'))

    def test_command_failure_removes_created_sockets(self):
        self.build_sandbox_command.side_effect = ValueError()
        with self.assertRaises(ValueError):
            self.current_runtime_supervisor.start('a' * 32)
        self.launch_reserved_sandbox.assert_not_called()
        self.assertEqual(list(self.control_socket_directory.iterdir()), [])

    def test_uncertain_launch_preserves_both_sockets(self):
        self.launch_reserved_sandbox.side_effect = OSError()
        with self.assertRaises(OSError):
            self.current_runtime_supervisor.start('a' * 32)
        self.assertTrue((self.control_socket_directory / 'rpc.sock').is_socket())
        self.assertTrue((self.control_socket_directory / 'provision.sock').is_socket())

    def test_endpoint_failure_blocks_retry_and_preserves_sockets(self):
        def simulate_prepared_launch(*launch_call_arguments, **launch_call_options):
            # 실제 기동 함수가 인수한 파이프 쓰기 끝을 닫는 계약을 따른다.
            os.close(launch_call_arguments[4])
            prepared_launch_attempt = SandboxLaunchAttempt()
            prepared_launch_attempt.state = 'prepared'
            return prepared_launch_attempt

        self.launch_reserved_sandbox.side_effect = simulate_prepared_launch
        self.process_registry_mock.record_endpoint.side_effect = OSError()
        self.assertEqual(self.current_runtime_supervisor.start('a' * 32), {
            'state': 'unconfirmed', 'reason': 'endpoint_record_unconfirmed',
            'integration': 'not_connected', 'restart_safe': False,
        })
        self.assertTrue((self.control_socket_directory / 'rpc.sock').is_socket())
        with self.assertRaises(ValueError):
            self.current_runtime_supervisor.start('b' * 32)
        self.launch_reserved_sandbox.assert_called_once()
