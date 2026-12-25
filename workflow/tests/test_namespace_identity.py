"""임시 파이프의 읽기 가능 상태로 pidfd 종료 관측을 재현한다."""
import os
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from workflow.domains.hermes_agent import independent_handoff_verify as handoff_identity_module


class NamespaceIdentityTests(TestCase):
    def test_nested_namespace_returns_innermost_server_pid(self):
        with patch.object(Path, 'read_text', side_effect=['NSpid: 41 11 1', 'NSpid: 42 12 7']):
            self.assertEqual(handoff_identity_module._resolve_inner_server_pid(41, 42), 7)

    def test_invalid_namespace_mapping_is_rejected(self):
        for init_status_text, server_status_text in (
            ('NSpid: 41 1', 'NSpid: 42 7\nNSpid: 42 8'),
            ('NSpid: 41 1', 'NSpid: 42 12 7'),
            ('NSpid: 41 2', 'NSpid: 42 7'),
            ('NSpid: 41 1', 'NSpid: 43 7'),
            ('NSpid: 41 1', 'NSpid: 42 1'),
            ('NSpid: 41 1', 'NSpid: 42 ７'),
            ('NSpid: 41 1', 'Name: server'),
        ):
            with self.subTest(init=init_status_text, server=server_status_text):
                with patch.object(Path, 'read_text', side_effect=[init_status_text, server_status_text]):
                    with self.assertRaises(ValueError):
                        handoff_identity_module._resolve_inner_server_pid(41, 42)

    def _create_process_identity(self):
        process_descriptor_pairs = [os.pipe() for _ in range(3)]
        for read_pipe_descriptor, write_pipe_descriptor in process_descriptor_pairs:
            self.addCleanup(os.close, read_pipe_descriptor)
            self.addCleanup(os.close, write_pipe_descriptor)
        self.process_exit_signals = [pair[1] for pair in process_descriptor_pairs]
        with (
            patch.object(os, 'readlink', return_value='pid:[42]'),
            patch.object(handoff_identity_module, '_read_process_fields', return_value=['123'] * 20),
            patch.object(Path, 'read_text', side_effect=['NSpid: 41 1', 'NSpid: 42 7']),
            patch.object(handoff_identity_module.SandboxServerIdentity, 'alive', return_value=True),
        ):
            server_identity_proof = handoff_identity_module.SandboxServerIdentity(
                *(pair[0] for pair in process_descriptor_pairs), peer_pid=42, init_pid=41, leader_pid=40
            )
        self.addCleanup(server_identity_proof.close)
        return server_identity_proof

    def test_partial_exit_cannot_prove_full_exit(self):
        server_identity_proof = self._create_process_identity()
        leader_exit_signal, init_exit_signal, server_exit_signal = self.process_exit_signals
        os.write(server_exit_signal, b'x')
        self.assertEqual(server_identity_proof.observe_exit(), {
            'leader': 'running', 'namespace_init': 'running', 'server': 'exited', 'external_cleanup_verified': False,
        })
        os.write(init_exit_signal, b'x')
        with self.assertRaises(ValueError):
            server_identity_proof.exited_binding()
        os.write(leader_exit_signal, b'x')
        self.assertEqual(server_identity_proof.observe_exit(), {
            'leader': 'exited', 'namespace_init': 'exited', 'server': 'exited', 'external_cleanup_verified': False,
        })
        self.assertEqual(len(server_identity_proof.exited_binding()), 64)

    def test_closed_identity_cannot_prove_exit(self):
        server_identity_proof = self._create_process_identity()
        server_identity_proof.close()
        self.assertEqual(server_identity_proof.observe_exit(), {
            'leader': 'unconfirmed', 'namespace_init': 'unconfirmed', 'server': 'unconfirmed',
            'external_cleanup_verified': False,
        })
        with self.assertRaises(ValueError):
            server_identity_proof.exited_binding()
