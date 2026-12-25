"""실행 없이 임시 소켓과 봉인 설정으로 마운트 순서와 노출 범위를 확인한다."""
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from workflow.domains.hermes_agent import independent_sandbox_command as sandbox_command_module
from workflow.domains.hermes_agent.independent_config_snapshot import _open_sealed_bytes

BASE_CONFIG_BYTES = b'desktop: {auto_continue: {enabled: false}}\n'
READONLY_CONFIG_BYTES = BASE_CONFIG_BYTES + b'''mcp_servers:
  slime-readonly:
    enabled: true
    command: /runtime/.venv/bin/python
    args: [/control/slime-readonly-server.py]
'''


class SandboxMountOptionsTests(TestCase):
    def setUp(self):
        temporary_runtime_root = Path(self.enterContext(TemporaryDirectory()))
        self.runtime_source_path = temporary_runtime_root / 'hermes-agent-runtime'
        self.runtime_source_path.mkdir()
        self.python_environment_path = temporary_runtime_root / 'hermes-independent/venv'
        (self.python_environment_path / 'bin').mkdir(parents=True)
        (self.python_environment_path / 'bin/python').touch()
        self.sandbox_home_path = temporary_runtime_root / 'home'
        self.sandbox_home_path.mkdir(mode=0o700)
        self.provision_socket_path = temporary_runtime_root / 'provision.sock'
        self.bridge_socket_path = temporary_runtime_root / 'readonly/slime-readonly.sock'
        self.bridge_socket_path.parent.mkdir(mode=0o700)
        for private_socket_path in (self.provision_socket_path, self.bridge_socket_path):
            private_socket_object = self.enterContext(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
            private_socket_object.bind(str(private_socket_path))
            private_socket_path.chmod(0o600)
        self.enterContext(patch.object(sandbox_command_module, 'verify_hermes_runtime_integrity'))
        self.enterContext(patch.object(sandbox_command_module.shutil, 'which', return_value='/usr/bin/bwrap'))

    def _build_test_command(self, sealed_config_bytes, readonly_bridge_path=None):
        self.config_file_descriptor = _open_sealed_bytes('fixture-config', sealed_config_bytes)
        self.addCleanup(os.close, self.config_file_descriptor)
        os.lseek(self.config_file_descriptor, 0, os.SEEK_END)
        return sandbox_command_module.build_sandbox_command(
            self.runtime_source_path, self.python_environment_path, self.sandbox_home_path,
            self.provision_socket_path, self.config_file_descriptor, 123, readonly_bridge=readonly_bridge_path,
        )

    def test_sealed_config_overlays_writable_home(self):
        sandbox_command_arguments = self._build_test_command(BASE_CONFIG_BYTES)
        home_mount_index = sandbox_command_arguments.index('--bind')
        self.assertEqual(sandbox_command_arguments[home_mount_index:home_mount_index + 6], [
            '--bind', str(self.sandbox_home_path), '/hermes',
            '--ro-bind-data', str(self.config_file_descriptor), '/hermes/config.yaml',
        ])
        self.assertNotIn('/control/readonly', sandbox_command_arguments)
        self.assertEqual(os.read(self.config_file_descriptor, 1), b'd')

    def test_bridge_mount_is_read_only(self):
        sandbox_command_arguments = self._build_test_command(READONLY_CONFIG_BYTES, self.bridge_socket_path)
        bridge_target_index = sandbox_command_arguments.index('/control/readonly')
        self.assertEqual(sandbox_command_arguments[bridge_target_index - 2:bridge_target_index], [
            '--ro-bind', str(self.bridge_socket_path.parent),
        ])
        self.assertEqual(sandbox_command_arguments[-6:], [
            '--info-fd', '123', '--', '/runtime/.venv/bin/python', '-B', '/control/entry.py',
        ])

    def test_extra_file_prevents_directory_mount(self):
        (self.bridge_socket_path.parent / 'unrelated').touch()
        with self.assertRaises(ValueError):
            self._build_test_command(READONLY_CONFIG_BYTES, self.bridge_socket_path)

    def test_numeric_enable_flag_does_not_authorize_bridge(self):
        numeric_flag_config = READONLY_CONFIG_BYTES.replace(b'enabled: true', b'enabled: 1')
        with self.assertRaises(ValueError):
            self._build_test_command(numeric_flag_config, self.bridge_socket_path)
