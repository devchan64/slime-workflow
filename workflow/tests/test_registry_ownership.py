"""실제 프로세스 없이 기동 예약과 핸드오프의 소유권 경계를 확인한다."""
import json
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import sqlite3
from unittest import TestCase
from unittest.mock import Mock, patch

from workflow.domains.hermes_agent import independent_process_registry as process_registry_module


class RegistryOwnershipTests(TestCase):
    def setUp(self):
        registry_database_connection = sqlite3.connect(':memory:')
        self.addCleanup(registry_database_connection.close)
        self.current_process_registry = process_registry_module.IndependentProcessRegistry(registry_database_connection)
        self.current_launch_id = 'a' * 32
        self.leader_process_record = {
            'worker_pgid': 42, 'worker_start_token': '123', 'worker_process_token': 'b' * 32,
            'boot_id': process_registry_module.SYSTEM_BOOT_ID_PATH.read_text().strip(),
            'pid_namespace': os.readlink(process_registry_module.CURRENT_PID_NAMESPACE_PATH),
        }
        self.current_process_registry.reserve(self.current_launch_id, process_token='b' * 32)
        self.opened_test_descriptors = []
        self.enterContext(patch.object(
            process_registry_module, 'open_owned_hermes_process', side_effect=self._open_test_descriptor
        ))
        self.server_identity_proof = Mock(spec=process_registry_module.SandboxServerIdentity)
        self.server_identity_proof.open_server_pidfd.side_effect = self._open_test_descriptor
        self.server_identity_proof.recovery_record.return_value = {'binding': 'c' * 64}

    def _open_test_descriptor(self, _process_identity_argument):
        test_file_descriptor = os.open(os.devnull, os.O_RDONLY)
        self.opened_test_descriptors.append(test_file_descriptor)
        return test_file_descriptor

    def _register_current_server(self):
        return self.current_process_registry.register(
            self.current_launch_id, self.leader_process_record, self.server_identity_proof
        )

    def test_token_mismatch_leaves_reservation_available_for_correct_leader(self):
        different_leader_record = dict(self.leader_process_record, worker_process_token='d' * 32)
        with self.assertRaises(process_registry_module.ProcessRegistryConflict):
            self.current_process_registry.record_spawn(self.current_launch_id, different_leader_record)
        self.assertEqual(self.current_process_registry.record_spawn(self.current_launch_id, self.leader_process_record),
                         {'state': 'starting', 'leader_recorded': True})

    def test_unrecorded_leader_blocks_registration_and_releases_descriptors(self):
        with self.assertRaises(process_registry_module.ProcessRegistryConflict):
            self._register_current_server()
        self.assertEqual(self.current_process_registry.status()['state'], 'starting')
        self.assertEqual(len(self.opened_test_descriptors), 2)
        for test_file_descriptor in self.opened_test_descriptors:
            with self.assertRaises(OSError):
                os.fstat(test_file_descriptor)

    def test_same_leader_can_retry_with_different_key_order(self):
        self.current_process_registry.record_spawn(self.current_launch_id, self.leader_process_record)
        reordered_leader_record = dict(reversed(self.leader_process_record.items()))
        self.current_process_registry.record_spawn(self.current_launch_id, reordered_leader_record)
        self.assertEqual(self._register_current_server(), {'state': 'owned', 'duplicate': False})
        self.assertEqual(self._register_current_server(), {'state': 'owned', 'duplicate': True})

    def test_conflicting_server_cannot_replace_owner(self):
        self.current_process_registry.record_spawn(self.current_launch_id, self.leader_process_record)
        self._register_current_server()
        self.server_identity_proof.recovery_record.return_value = {'binding': 'd' * 64}
        with self.assertRaises(process_registry_module.ProcessRegistryConflict):
            self._register_current_server()
        self.server_identity_proof.recovery_record.return_value = {'binding': 'c' * 64}
        self.assertEqual(self._register_current_server(), {'state': 'owned', 'duplicate': True})

    def _bind_private_socket(self, private_socket_path):
        private_unix_socket = self.enterContext(socket.socket(socket.AF_UNIX, socket.SOCK_STREAM))
        private_unix_socket.bind(str(private_socket_path))
        private_socket_path.chmod(0o600)

    def _prepare_endpoint_owner(self):
        self.current_process_registry.record_spawn(self.current_launch_id, self.leader_process_record)
        self._register_current_server()
        self.server_identity_proof.binding.return_value = 'c' * 64
        temporary_socket_directory = Path(self.enterContext(TemporaryDirectory()))
        self.rpc_socket_path = temporary_socket_directory / 'rpc.sock'
        self._bind_private_socket(self.rpc_socket_path)
        self.recover_process_identity = self.enterContext(patch.object(
            process_registry_module, 'recover_sandbox_identity', return_value=self.server_identity_proof
        ))

    def test_repeated_record_rejects_replaced_rpc_socket(self):
        self._prepare_endpoint_owner()
        for _record_attempt_number in range(2):
            self.assertEqual(self.current_process_registry.record_endpoint(
                self.current_launch_id, self.rpc_socket_path, self.server_identity_proof, readonly_mcp=False
            ), {'state': 'recorded'})
        original_socket_inode = self.rpc_socket_path.stat().st_ino
        self.rpc_socket_path.rename(self.rpc_socket_path.with_suffix('.old'))
        self._bind_private_socket(self.rpc_socket_path)
        with self.assertRaises(process_registry_module.ProcessRegistryConflict):
            self.current_process_registry.record_endpoint(
                self.current_launch_id, self.rpc_socket_path, self.server_identity_proof, readonly_mcp=False
            )
        saved_endpoint_data = self.current_process_registry.recover_with_endpoint()[-1]
        self.assertEqual(saved_endpoint_data['inode'], original_socket_inode)
        self.assertIsNone(saved_endpoint_data['bridge_directory'])

    def test_bridge_replacement_rejects_stale_endpoint(self):
        self._prepare_endpoint_owner()
        readonly_bridge_directory = self.rpc_socket_path.parent / 'readonly'
        readonly_bridge_directory.mkdir(mode=0o700)
        bridge_socket_path = readonly_bridge_directory / process_registry_module.READONLY_BRIDGE_SOCKET_NAME
        self._bind_private_socket(bridge_socket_path)
        self.current_process_registry.record_endpoint(
            self.current_launch_id, self.rpc_socket_path, self.server_identity_proof,
            readonly_mcp=True, bridge_directory=readonly_bridge_directory,
        )
        original_endpoint_data = self.current_process_registry.recover_with_endpoint()[-1]
        bridge_socket_path.rename(bridge_socket_path.with_suffix('.old'))
        self._bind_private_socket(bridge_socket_path)
        self.current_process_registry.update_bridge_socket(
            self.current_launch_id, original_endpoint_data, bridge_socket_path, self.server_identity_proof
        )
        with self.assertRaises(process_registry_module.ProcessRegistryConflict):
            self.current_process_registry.update_bridge_socket(
                self.current_launch_id, original_endpoint_data, bridge_socket_path, self.server_identity_proof
            )
        updated_endpoint_data = self.current_process_registry.recover_with_endpoint()[-1]
        self.assertEqual(updated_endpoint_data['bridge_directory']['socket_inode'], bridge_socket_path.stat().st_ino)
        self.assertEqual(updated_endpoint_data['inode'], original_endpoint_data['inode'])

    def test_invalid_endpoint_skips_identity_recovery(self):
        self._prepare_endpoint_owner()
        valid_endpoint_data = {'device': 0, 'inode': 1, 'readonly_mcp': False, 'bridge_directory': None}
        invalid_bridge_data = {'device': 0, 'inode': 2, 'socket_device': 0, 'socket_inode': False}
        for invalid_endpoint_data in (
            dict(valid_endpoint_data, device=True),
            dict(valid_endpoint_data, inode=0),
            dict(valid_endpoint_data, readonly_mcp=0),
            dict(valid_endpoint_data, bridge_directory={}),
            dict(valid_endpoint_data, readonly_mcp=True, bridge_directory=invalid_bridge_data),
        ):
            with self.subTest(endpoint=invalid_endpoint_data):
                self.current_process_registry.db.execute(
                    'UPDATE independent_process_registry SET endpoint_json=?', (json.dumps(invalid_endpoint_data),)
                )
                self.assertIsNone(self.current_process_registry.recover_with_endpoint())
                self.recover_process_identity.assert_not_called()

    def test_changed_process_binding_rolls_back_endpoint_write(self):
        self._prepare_endpoint_owner()
        self.server_identity_proof.binding.side_effect = ['c' * 64, 'd' * 64]
        with self.assertRaises(process_registry_module.ProcessRegistryConflict):
            self.current_process_registry.record_endpoint(
                self.current_launch_id, self.rpc_socket_path, self.server_identity_proof, readonly_mcp=False
            )
        self.assertIsNone(self.current_process_registry.recover_with_endpoint())
        self.recover_process_identity.assert_not_called()

    def _prepare_leader_scan(self, *candidate_process_ids):
        temporary_process_root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(process_registry_module, 'PROCESS_DIRECTORY_ROOT', temporary_process_root))
        for candidate_process_id in candidate_process_ids:
            candidate_process_directory = temporary_process_root / str(candidate_process_id)
            candidate_process_directory.mkdir()
            # 이름 안의 닫는 괄호와 실제 필드 경계를 구분해야 한다.
            process_stat_prefix = f'{candidate_process_id} (worker) test) S 1 {candidate_process_id} {candidate_process_id} '
            (candidate_process_directory / 'stat').write_text(process_stat_prefix + '0 ' * 15 + '123')
            (candidate_process_directory / 'environ').write_bytes(b'SLIME_HERMES_PROCESS_TOKEN=' + b'b' * 32 + b'\0')
        return temporary_process_root

    def test_multiple_candidates_release_all_descriptors(self):
        self._prepare_leader_scan(42, 43)
        self.assertIsNone(self.current_process_registry.find_unrecorded_leader())
        self.assertEqual(len(self.opened_test_descriptors), 2)
        for candidate_process_descriptor in self.opened_test_descriptors:
            with self.assertRaises(OSError):
                os.fstat(candidate_process_descriptor)

    def test_exit_during_scan_releases_descriptor(self):
        self._prepare_leader_scan(42)
        # /dev/null은 즉시 읽을 수 있어 종료된 pidfd와 같은 select 결과를 낸다.
        self.assertIsNone(self.current_process_registry.find_unrecorded_leader())
        self.assertEqual(len(self.opened_test_descriptors), 1)
        with self.assertRaises(OSError):
            os.fstat(self.opened_test_descriptors[0])

    def test_scan_error_releases_previously_verified_leader(self):
        self._prepare_leader_scan(42, 43)
        with patch.object(process_registry_module, '_read_leader_start_token', side_effect=['123', PermissionError()]):
            self.assertIsNone(self.current_process_registry.find_unrecorded_leader())
        self.assertEqual(len(self.opened_test_descriptors), 1)
        with self.assertRaises(OSError):
            os.fstat(self.opened_test_descriptors[0])

    def test_recorded_leader_uses_saved_identity_without_scanning(self):
        self.current_process_registry.record_spawn(self.current_launch_id, self.leader_process_record)
        with patch.object(process_registry_module, '_find_unique_leader') as scan_visible_processes:
            self.assertIsNone(self.current_process_registry.find_unrecorded_leader())
            scan_visible_processes.assert_not_called()
        recovered_process_record, leader_process_descriptor = self.current_process_registry.recover_starting_leader()
        try:
            self.assertEqual(recovered_process_record, self.leader_process_record)
            os.fstat(leader_process_descriptor)
        finally:
            os.close(leader_process_descriptor)
