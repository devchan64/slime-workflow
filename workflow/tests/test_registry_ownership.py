"""실제 프로세스 없이 기동 예약과 핸드오프의 소유권 경계를 확인한다."""
import os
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
