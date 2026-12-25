"""운영 프로세스 대신 임시 파일 디스크립터로 복구 시 소유권 인계를 확인한다."""
import os
from unittest import TestCase
from unittest.mock import patch

from workflow.domains.hermes_agent import independent_handoff_verify as handoff_identity_module


class SandboxIdentityRecoveryTests(TestCase):
    def setUp(self):
        self.saved_process_record = {'worker_pgid': 40}
        self.saved_identity_record = {
            'init_pid': 41, 'init_start': '123', 'server_pid': 42, 'server_start': '456',
            'namespace': 'pid:[1234]', 'binding': 'a' * 64,
        }
        self.temporary_process_descriptors = []
        self.open_owned_leader = self.enterContext(patch.object(
            handoff_identity_module, 'open_owned_hermes_process', side_effect=self._open_test_descriptor
        ))
        self.open_process_descriptor = self.enterContext(patch.object(
            handoff_identity_module.os, 'pidfd_open', side_effect=self._open_test_descriptor
        ))
        self.server_identity_proof = self.enterContext(patch.object(
            handoff_identity_module, 'SandboxServerIdentity'
        )).return_value
        self.server_identity_proof.recovery_record.return_value = self.saved_identity_record.copy()

    def _open_test_descriptor(self, _process_identity_argument):
        temporary_process_descriptor = os.open(os.devnull, os.O_RDONLY)
        self.temporary_process_descriptors.append(temporary_process_descriptor)
        return temporary_process_descriptor

    def _recover_server_identity(self):
        return handoff_identity_module.recover_sandbox_identity(self.saved_process_record, self.saved_identity_record)

    def _assert_descriptors_closed(self, expected_descriptor_count):
        self.assertEqual(len(self.temporary_process_descriptors), expected_descriptor_count)
        for temporary_process_descriptor in self.temporary_process_descriptors:
            with self.assertRaises(OSError):
                os.fstat(temporary_process_descriptor)

    def test_matching_identity_transfers_only_proof(self):
        self.assertIs(self._recover_server_identity(), self.server_identity_proof)
        self._assert_descriptors_closed(3)
        self.server_identity_proof.close.assert_not_called()

    def test_changed_start_time_releases_proof(self):
        self.saved_identity_record['server_start'] = '999'
        self.assertIsNone(self._recover_server_identity())
        self.server_identity_proof.close.assert_called_once_with()
        self._assert_descriptors_closed(3)

    def test_malformed_record_rejected_before_opening_leader(self):
        self.saved_identity_record['init_start'] = '１２３'
        self.assertIsNone(self._recover_server_identity())
        self.open_owned_leader.assert_not_called()

    def test_unrepresentable_pid_releases_leader(self):
        self.saved_identity_record['init_pid'] = 2 ** 80
        self.open_process_descriptor.side_effect = OverflowError()
        self.assertIsNone(self._recover_server_identity())
        self._assert_descriptors_closed(1)

    def test_peer_must_be_direct_child_in_leader_group(self):
        init_process_fields = ['S', '40', '40'] + ['0'] * 16 + ['123']
        for parent_process_id, process_group_id, expected_tree_match in (
            ('41', '40', True), ('40', '40', False), ('41', '99', False),
        ):
            with self.subTest(parent=parent_process_id, group=process_group_id):
                peer_process_fields = ['S', parent_process_id, process_group_id]
                self.assertEqual(handoff_identity_module._matches_sandbox_tree(
                    init_process_fields, peer_process_fields, 40, 41, '123'
                ), expected_tree_match)
