import json
from io import BytesIO
import socket
import os
from pathlib import Path
import tempfile
import subprocess
import unittest
from unittest.mock import Mock, call, patch

from workflow.domains.hermes_agent import worker as hermes_worker_module
from workflow.domains.hermes_agent import runtime_integrity as hermes_runtime_module


class ResidentJobEntryTests(unittest.TestCase):
    def setUp(self):
        from workflow.domains.hermes_agent import resident_queue

        self.worker_job_directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.worker_request_path = self.worker_job_directory / 'request.json'
        self.worker_request_path.write_text(json.dumps({
            'report_session_id': 'report', 'context': {'session_id': 'context'},
        }), encoding='utf-8')
        self.inspect_resident_state = self.enterContext(patch.object(resident_queue, 'inspect_resident'))
        self.hold_resident_lease = self.enterContext(patch.object(resident_queue, 'hold_verified_resident_lease'))
        self.wait_between_checks = self.enterContext(patch.object(hermes_worker_module.time, 'sleep'))

    def run_resident_job(self):
        return hermes_worker_module.execute_resident_hermes_job(self.worker_job_directory, 'resident', 'report')

    def test_report_session_waits_through_queue_and_startup(self):
        from workflow.common import model_prepare_process

        self.inspect_resident_state.side_effect = [{'state': 'queued'}, {'state': 'running'}, {'state': 'ready'}]
        with patch.object(model_prepare_process, 'hold_hermes_model_usage_guard'), \
                patch.object(hermes_worker_module, 'execute_hermes_gpu_job') as execute_worker_job:
            self.run_resident_job()
        self.assertEqual(self.wait_between_checks.call_args_list, [call(2), call(2)])
        self.hold_resident_lease.assert_called_once_with('resident', 'report')
        execute_worker_job.assert_called_once()

    def test_missing_state_stops_before_lease(self):
        self.inspect_resident_state.return_value = {}
        with self.assertRaisesRegex(ValueError, '대기 상태'):
            self.run_resident_job()
        self.wait_between_checks.assert_not_called()
        self.hold_resident_lease.assert_not_called()

    def test_oversize_request_is_rejected_before_parsing(self):
        self.worker_request_path.write_bytes(b' ' * (1024 * 1024 + 1))
        with self.assertRaisesRegex(ValueError, '요청 형식'):
            self.run_resident_job()
        self.inspect_resident_state.assert_not_called()

    def test_linked_request_is_rejected_before_polling(self):
        original_request_path = self.worker_request_path.rename(self.worker_job_directory / 'original')
        self.worker_request_path.symlink_to(original_request_path)
        with self.assertRaisesRegex(ValueError, '요청 형식'):
            self.run_resident_job()
        self.inspect_resident_state.assert_not_called()


class WorkerModelConflictTests(unittest.TestCase):
    def setUp(self):
        from workflow.common import model_prepare_process

        self.worker_job_directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.wait_for_reservation = self.enterContext(patch.object(hermes_worker_module, 'wait_hermes_gpu_reservation'))
        self.hold_model_guard = self.enterContext(patch.object(model_prepare_process, 'hold_hermes_model_usage_guard'))
        self.execute_worker_job = self.enterContext(patch.object(hermes_worker_module, 'execute_hermes_gpu_job'))
        self.write_worker_record = self.enterContext(patch.object(hermes_worker_module, 'write_record_atomically'))

    def test_reservation_failure_skips_model_guard_and_status_write(self):
        self.wait_for_reservation.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            hermes_worker_module.execute_guarded_hermes_gpu_job(self.worker_job_directory)
        self.hold_model_guard.assert_not_called()
        self.execute_worker_job.assert_not_called()
        self.write_worker_record.assert_not_called()

    def test_worker_failure_does_not_overwrite_job_status(self):
        self.execute_worker_job.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            hermes_worker_module.execute_guarded_hermes_gpu_job(self.worker_job_directory)
        self.write_worker_record.assert_not_called()

    def test_conflict_status_write_failure_preserves_original_exception_context(self):
        from workflow.common.model_prepare_process import HermesModelUsageBusy

        model_usage_conflict = HermesModelUsageBusy()
        self.hold_model_guard.return_value.__enter__.side_effect = model_usage_conflict
        self.write_worker_record.side_effect = PermissionError
        with self.assertRaises(PermissionError) as status_write_failure:
            hermes_worker_module.execute_guarded_hermes_gpu_job(self.worker_job_directory)
        self.assertIs(status_write_failure.exception.__context__, model_usage_conflict)
        self.execute_worker_job.assert_not_called()


class WorkerVerificationGuardTests(unittest.TestCase):
    def setUp(self):
        self.worker_job_directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.original_control_hashes = {'runner': 'before'}
        self.worker_verification_record = hermes_worker_module._initial_verification_record(['module'])
        self.read_control_hashes = self.enterContext(
            patch.object(hermes_worker_module, 'hash_hermes_verification_controls')
        )

    def check_verification_controls(self):
        hermes_worker_module._require_unchanged_verification_controls(
            self.worker_job_directory, self.original_control_hashes,
            self.worker_job_directory, self.worker_verification_record,
        )

    def test_matching_controls_leave_pending_result_and_log_untouched(self):
        self.read_control_hashes.return_value = self.original_control_hashes.copy()
        original_verification_result = self.worker_verification_record.copy()
        self.check_verification_controls()
        self.assertEqual(self.worker_verification_record, original_verification_result)
        self.assertEqual(list(self.worker_job_directory.iterdir()), [])

    def test_changed_controls_write_block_reason_before_raising(self):
        self.read_control_hashes.return_value = {'runner': 'after'}
        with self.assertRaisesRegex(RuntimeError, '실행기가 변경'):
            self.check_verification_controls()
        verification_log_path = self.worker_job_directory / hermes_worker_module.VERIFICATION_LOG_FILENAME
        self.assertIn('독립 검증을 실행하지 않았습니다', verification_log_path.read_text(encoding='utf-8'))
        self.assertEqual(self.worker_verification_record['status'], 'failed')

    def test_log_failure_preserves_block_reason_for_final_result(self):
        self.read_control_hashes.side_effect = FileNotFoundError
        with patch.object(Path, 'write_text', side_effect=PermissionError), self.assertRaises(PermissionError):
            self.check_verification_controls()
        self.assertEqual(self.worker_verification_record, {
            'status': 'failed', 'reason': '공용 회귀 실행기가 변경됐습니다.',
            'modules': ['module'], 'exit_code': None,
        })


class WorkerGitBridgeTests(unittest.TestCase):
    def setUp(self):
        self.worker_git_socket = Mock()
        self.worker_job_directory = Path('/jobs/job')
        self.source_workspace_path = Path('/workspace')
        self.git_thread_factory = self.enterContext(patch.object(hermes_worker_module.threading, 'Thread'))

    def start_git_bridge(self, worker_request_record, *, uses_multiple_repositories):
        hermes_worker_module._start_worker_git_bridge(
            self.worker_git_socket, self.worker_job_directory, self.source_workspace_path, worker_request_record,
            uses_multiple_repositories=uses_multiple_repositories,
        )

    def test_multi_repository_request_preserves_prompt_and_context(self):
        from workflow.domains.hermes_agent.git_workspace_bridge import serve_git_connections

        worker_request_context = {'session_id': 'session'}
        worker_request_prompt = 'README.md만 커밋'
        self.start_git_bridge(
            {'prompt': worker_request_prompt, 'context': worker_request_context}, uses_multiple_repositories=True,
        )
        self.assertEqual(self.worker_git_socket.method_calls, [call.bind('git-workspace.sock'), call.listen(4)])
        self.git_thread_factory.assert_called_once_with(
            target=serve_git_connections,
            args=(
                self.worker_git_socket, self.source_workspace_path, True,
                worker_request_prompt, self.worker_job_directory, worker_request_context,
            ),
            daemon=True,
        )
        self.git_thread_factory.return_value.start.assert_called_once_with()

    def test_single_repository_without_prompt_or_context(self):
        self.start_git_bridge({}, uses_multiple_repositories=False)
        self.assertEqual(self.git_thread_factory.call_args.kwargs['args'], (
            self.worker_git_socket, self.source_workspace_path, False, '', self.worker_job_directory, None,
        ))

    def test_bind_failure_prevents_git_thread_start(self):
        self.worker_git_socket.bind.side_effect = OSError
        with self.assertRaises(OSError):
            self.start_git_bridge({}, uses_multiple_repositories=False)
        self.worker_git_socket.listen.assert_not_called()
        self.git_thread_factory.assert_not_called()


class WorkerCommandBridgeTests(unittest.TestCase):
    def setUp(self):
        from workflow.common import management_gateway

        self.worker_form_socket = Mock()
        self.worker_writer_socket = Mock()
        self.worker_gateway_address = 'http://localhost:8888'
        self.enterContext(patch.dict(os.environ, {management_gateway.CLI_GATEWAY_ENVIRONMENT_KEY: self.worker_gateway_address}))
        self.execute_gateway_command = self.enterContext(patch.object(management_gateway, 'execute_management_command'))
        self.worker_thread_factory = self.enterContext(patch.object(hermes_worker_module.threading, 'Thread'))

    def start_command_bridges(self, worker_request_record):
        hermes_worker_module._start_worker_command_bridges(
            self.worker_form_socket, self.worker_writer_socket, Path('/jobs/job'), worker_request_record,
            uses_resident_model=True,
        )

    def test_bridges_share_gateway_with_distinct_session_sources(self):
        from workflow.domains.hermes_agent import minimax_form_bridge, writer_direct_bridge

        with patch.object(writer_direct_bridge, 'dispatch_session_writer') as dispatch_session_writer:
            self.start_command_bridges({
                'context': {'session_id': 'context'}, 'report_session_id': 'report', 'prompt': 'request',
            })
            form_thread_call, writer_thread_call = self.worker_thread_factory.call_args_list
            self.assertIs(form_thread_call.kwargs['target'], minimax_form_bridge.serve_form_connections)
            self.assertIs(writer_thread_call.kwargs['target'], writer_direct_bridge.serve_writer_connections)
            form_thread_args = form_thread_call.kwargs['args']
            writer_thread_args = writer_thread_call.kwargs['args']
            self.assertEqual(form_thread_args[:3], (self.worker_form_socket, 'context', 'request'))
            self.assertEqual(writer_thread_args[:3], (self.worker_writer_socket, 'request', 'job'))
            dispatch_form_command = form_thread_args[3]
            dispatch_form_command('form', {})
            self.execute_gateway_command.assert_called_once_with('hermes-agent', 'form', {}, self.worker_gateway_address)
            writer_thread_args[3]('write', {})
            dispatch_session_writer.assert_called_once_with('report', dispatch_form_command, 'write', {})

    def test_invalid_gateway_stops_before_binding(self):
        from workflow.common.management_gateway import CLI_GATEWAY_ENVIRONMENT_KEY

        with patch.dict(os.environ, {CLI_GATEWAY_ENVIRONMENT_KEY: 'invalid'}), self.assertRaises(ValueError):
            self.start_command_bridges({})
        self.worker_form_socket.bind.assert_not_called()
        self.worker_writer_socket.bind.assert_not_called()
        self.worker_thread_factory.assert_not_called()

    def test_missing_resident_session_stops_writer_after_form_start(self):
        with self.assertRaises(ValueError):
            self.start_command_bridges({})
        self.worker_thread_factory.assert_called_once()
        self.worker_thread_factory.return_value.start.assert_called_once_with()
        self.execute_gateway_command.assert_not_called()


class WorkerManagementObserverTests(unittest.TestCase):
    def test_profile_authorizes_image_context_for_original_prompt(self):
        worker_image_prompt = '풍경 이미지를 생성해 주세요'
        worker_request_record = {'prompt': worker_image_prompt, 'model_profile': 'openai-gpt-6.2-sol'}
        worker_image_context = hermes_worker_module._build_worker_image_context(
            Path('/job'), Path('/workspace'), worker_request_record,
        )
        self.assertEqual(worker_image_context, (
            Path('/job'), hermes_worker_module.WORKFLOW_ROOT_DIRECTORY / '.env', Path('/workspace'), worker_image_prompt,
        ))

    def test_missing_prompt_has_no_image_context(self):
        self.assertIsNone(hermes_worker_module._build_worker_image_context(Path('/job'), Path('/workspace'), {}))

    def test_image_refusal_keeps_status_observer_without_image_context(self):
        worker_observer_socket = Mock()
        worker_request_record = {
            'prompt': 'OpenAI 이미지 생성하지 마세요',
            'report_session_id': 'report',
            'context': {'session_id': 'context'},
        }
        with patch.object(hermes_worker_module.threading, 'Thread') as observer_thread_factory:
            hermes_worker_module._start_worker_management_observer(
                worker_observer_socket, Path('/job'), Path('/workspace'), worker_request_record,
            )
        self.assertEqual(worker_observer_socket.method_calls, [call.bind('management-status.sock'), call.listen(4)])
        observer_thread_factory.assert_called_once_with(
            target=hermes_worker_module.serve_hermes_observer_connections,
            args=(worker_observer_socket, 'report', None), daemon=True,
        )
        observer_thread_factory.return_value.start.assert_called_once_with()


class WorkerModelProxyTests(unittest.TestCase):
    def setUp(self):
        self.worker_listen_socket = Mock()
        self.worker_job_directory = Path('/job')
        self.proxy_thread_factory = Mock()
        self.enterContext(patch.object(hermes_worker_module.threading, 'Thread', self.proxy_thread_factory))

    def start_model_proxy(self, worker_model_profile, **model_connection_options):
        hermes_worker_module._start_worker_model_proxy(
            self.worker_listen_socket, self.worker_job_directory, worker_model_profile, **model_connection_options,
        )
        self.assertEqual(self.worker_listen_socket.method_calls, [call.bind('model-proxy.sock'), call.listen()])
        self.proxy_thread_factory.return_value.start.assert_called_once_with()

    def test_local_proxy_uses_selected_port(self):
        self.start_model_proxy(hermes_worker_module.LEGACY_MODEL, resident_directory=None, worker_server_port=8123)
        self.proxy_thread_factory.assert_called_once_with(
            target=hermes_worker_module.serve_worker_model_proxy, args=(self.worker_listen_socket, 8123), daemon=True,
        )

    def test_resident_proxy_tracks_job_connections(self):
        from workflow.domains.hermes_agent.resident_client import serve_resident_model_proxy

        self.start_model_proxy(hermes_worker_module.COMPLEX_MODEL, resident_directory=Path('/resident'), worker_server_port=None)
        model_request_observation = self.proxy_thread_factory.call_args.kwargs['args'][2]
        self.assertEqual(model_request_observation.path, Path('/job/model-observation.json'))
        self.proxy_thread_factory.assert_called_once_with(
            target=serve_resident_model_proxy,
            args=(self.worker_listen_socket, Path('/resident'), model_request_observation), daemon=True,
        )

    def test_openai_proxy_skips_resident_directory(self):
        from workflow.domains.hermes_agent import openai_bridge

        worker_model_profile = next(iter(hermes_worker_module.OPENAI_MODELS))
        with patch.object(openai_bridge, 'chat_key_path', return_value=Path('/key')), \
                patch.object(openai_bridge, 'read_api_key') as read_chat_key:
            self.start_model_proxy(worker_model_profile, resident_directory=Path('/resident'), worker_server_port=None)
        read_chat_key.assert_called_once_with(Path('/key'))
        model_request_observation = self.proxy_thread_factory.call_args.kwargs['args'][3]
        self.assertEqual(model_request_observation.path, Path('/job/model-observation.json'))
        self.proxy_thread_factory.assert_called_once_with(
            target=openai_bridge.serve_chat_proxy,
            args=(self.worker_listen_socket, None, Path('/key'), model_request_observation,
                  hermes_worker_module.OPENAI_MODELS[worker_model_profile]), daemon=True,
        )

    def test_missing_key_prevents_proxy_start(self):
        from workflow.domains.hermes_agent import openai_bridge

        with patch.object(openai_bridge, 'chat_key_path'), patch.object(openai_bridge, 'read_api_key', side_effect=FileNotFoundError):
            with self.assertRaises(FileNotFoundError):
                self.start_model_proxy(next(iter(hermes_worker_module.OPENAI_MODELS)), resident_directory=None, worker_server_port=None)
        self.proxy_thread_factory.assert_not_called()


class ContextSandboxCommandTests(unittest.TestCase):
    def test_only_workspace_mounts_change_in_context_command(self):
        original_sandbox_arguments = [
            'bwrap', '--bind', '/source', '/workspace',
            '--bind', '/nested', '/workspace/project',
            '--bind', '/other', '/workspace-backup',
            '--', 'client', '--bind', 'argument', '/workspace',
        ]
        worker_sandbox_arguments = original_sandbox_arguments.copy()
        context_sandbox_command = hermes_worker_module._build_context_command(
            Path('/job'), worker_sandbox_arguments,
        )
        self.assertEqual(worker_sandbox_arguments, original_sandbox_arguments)
        self.assertEqual(context_sandbox_command, [
            'bwrap', '--ro-bind', '/source', '/workspace',
            '--ro-bind', '/nested', '/workspace/project',
            '--bind', '/other', '/workspace-backup',
            '--ro-bind', '/job/control-scripts/context_runtime.py', '/control/context_runtime.py',
            '--bind', '/job/context-exchange', '/control/context',
            '--', 'client', '--bind', 'argument', '/workspace', '--context-only',
        ])

    def test_interrupted_preparation_waits_before_killing_stalled_process(self):
        context_sandbox_process = Mock()
        context_sandbox_process.wait.side_effect = [subprocess.TimeoutExpired('client', 3), -9]
        with tempfile.TemporaryDirectory() as worker_job_directory, patch.object(
            hermes_worker_module.subprocess, 'Popen', return_value=context_sandbox_process,
        ), patch.object(hermes_worker_module, 'wait_for_progress', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                hermes_worker_module._run_context_preparation(Path(worker_job_directory), ['bwrap', '--', 'client'], None)
        self.assertEqual(context_sandbox_process.method_calls, [
            call.terminate(), call.wait(timeout=3), call.kill(), call.wait(),
        ])

    def test_normal_shutdown_does_not_force_kill(self):
        worker_sandbox_process = Mock()
        hermes_worker_module._stop_sandbox_process(worker_sandbox_process)
        self.assertEqual(worker_sandbox_process.method_calls, [call.terminate(), call.wait(timeout=3)])

    def test_failed_context_process_does_not_read_results(self):
        with tempfile.TemporaryDirectory() as worker_job_directory, patch.object(
            hermes_worker_module.subprocess, 'Popen',
        ), patch.object(hermes_worker_module, 'wait_for_progress', return_value=1):
            with self.assertRaisesRegex(RuntimeError, '기존 대화는 유지'):
                hermes_worker_module._run_context_preparation(Path(worker_job_directory), ['bwrap', '--', 'client'], None)


class WorkerGpuReservationTests(unittest.TestCase):
    def setUp(self):
        self.worker_job_path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.worker_reservation_path = self.worker_job_path / 'reservation.json'
        self.worker_reservation_record = {
            'path': str(self.worker_job_path),
            'service': 'hermes-agent',
            'worker_pgid': os.getpgrp(),
            'worker_start_token': Path('/proc/self/stat').read_text().rpartition(') ')[2].split()[19],
            'worker_process_token': 'a' * 32,
        }
        self.enterContext(patch.dict(os.environ, {
            'SLIME_GPU_RESERVATION_PATH': str(self.worker_reservation_path),
            'SLIME_HERMES_PROCESS_TOKEN': self.worker_reservation_record['worker_process_token'],
        }))

    def test_incomplete_registration_is_rechecked_until_worker_matches(self):
        pending_reservation_values = iter(['{', '[]', '{}', json.dumps(self.worker_reservation_record)])

        def publish_next_record(poll_interval_seconds):
            self.worker_reservation_path.write_text(next(pending_reservation_values))

        with patch.object(hermes_worker_module.time, 'sleep', side_effect=publish_next_record) as wait_for_registration:
            hermes_worker_module.wait_hermes_gpu_reservation(self.worker_job_path)
        self.assertEqual(wait_for_registration.call_count, 4)

    def test_each_identity_mismatch_times_out_without_accepting_reservation(self):
        for reservation_field_name, mismatched_field_value in (
            ('path', 'other'), ('service', 'other'), ('worker_pgid', os.getpgrp() + 1),
            ('worker_pgid', float(os.getpgrp())), ('worker_start_token', 'stale'), ('worker_process_token', 'b' * 32),
        ):
            mismatched_reservation_record = {**self.worker_reservation_record, reservation_field_name: mismatched_field_value}
            self.worker_reservation_path.write_text(json.dumps(mismatched_reservation_record))
            with self.subTest(field=reservation_field_name, value=mismatched_field_value), patch.object(
                hermes_worker_module.time, 'monotonic', side_effect=[0, 1, 20],
            ), patch.object(hermes_worker_module.time, 'sleep') as wait_for_registration:
                with self.assertRaisesRegex(RuntimeError, '프로세스 그룹'):
                    hermes_worker_module.wait_hermes_gpu_reservation(self.worker_job_path)
                wait_for_registration.assert_called_once_with(0.1)

    def test_malformed_process_token_is_rejected_before_polling(self):
        with patch.dict(os.environ, {'SLIME_HERMES_PROCESS_TOKEN': 'x' * 32}), patch.object(
            hermes_worker_module.time, 'sleep',
        ) as wait_for_registration:
            with self.assertRaisesRegex(RuntimeError, '예약 없이'):
                hermes_worker_module.wait_hermes_gpu_reservation(self.worker_job_path)
            wait_for_registration.assert_not_called()


class WorkerModelRelayTests(unittest.TestCase):
    def setUp(self):
        client_test_socket, client_relay_socket = socket.socketpair()
        self.client_test_socket = self.enterContext(client_test_socket)
        self.client_relay_socket = self.enterContext(client_relay_socket)
        self.client_test_socket.settimeout(2)

    def test_bidirectional_relay_closes_both_sockets_on_server_eof(self):
        server_test_socket, server_relay_socket = socket.socketpair()
        with server_test_socket, server_relay_socket, patch.object(
            socket, 'create_connection', return_value=server_relay_socket,
        ) as connect_model_server:
            server_test_socket.settimeout(2)
            self.client_test_socket.sendall(b'request')
            server_test_socket.sendall(b'response')
            server_test_socket.shutdown(socket.SHUT_WR)
            hermes_worker_module.relay_worker_model_connection(self.client_relay_socket, 1234)
            connect_model_server.assert_called_once_with(('127.0.0.1', 1234), timeout=15)
            self.assertEqual(server_test_socket.recv(64), b'request')
            self.assertEqual(self.client_test_socket.recv(64), b'response')
            self.assertEqual(server_relay_socket.fileno(), -1)
            self.assertEqual(self.client_relay_socket.fileno(), -1)

    def test_failed_model_connection_closes_accepted_client(self):
        with patch.object(socket, 'create_connection', side_effect=ConnectionRefusedError):
            hermes_worker_module.relay_worker_model_connection(self.client_relay_socket, 1234)
        self.assertEqual(self.client_test_socket.recv(1), b'')

    def test_idle_timeout_closes_both_connections(self):
        server_test_socket, server_relay_socket = socket.socketpair()
        with server_test_socket, server_relay_socket, patch.object(
            socket, 'create_connection', return_value=server_relay_socket,
        ), patch.object(hermes_worker_module.select, 'select', return_value=([], [], [])) as wait_for_data:
            hermes_worker_module.relay_worker_model_connection(self.client_relay_socket, 1234)
            self.assertEqual(wait_for_data.call_args.args[-1], 3600)
            self.assertEqual(server_relay_socket.fileno(), -1)
            self.assertEqual(self.client_relay_socket.fileno(), -1)

    def test_thread_start_failure_releases_accepted_connection(self):
        worker_listen_socket = Mock()
        worker_listen_socket.accept.return_value = (self.client_relay_socket, None)
        with patch.object(hermes_worker_module.threading.Thread, 'start', side_effect=RuntimeError('thread limit')):
            with self.assertRaisesRegex(RuntimeError, 'thread limit'):
                hermes_worker_module.serve_worker_model_proxy(worker_listen_socket, 1234)
        self.assertEqual(self.client_test_socket.recv(1), b'')


class ModelServerLaunchTests(unittest.TestCase):
    def test_model_arguments_are_independent_for_each_launch(self):
        with patch.object(hermes_worker_module, 'RUNTIME_SERVER_PATH', Path('/runtime/server')), patch.object(
            hermes_worker_module, 'current_hermes_model_directory', return_value=Path('/models'),
        ):
            resident_server_arguments = hermes_worker_module.build_model_server_arguments(1234)
            resident_server_arguments.append('--resident-only')
            local_server_arguments = hermes_worker_module.build_model_server_arguments(5678)
        self.assertEqual(local_server_arguments, [
            '/runtime/server', '-m', str(Path('/models') / hermes_worker_module.HERMES_MODEL_FILENAME),
            '--alias', 'hermes-local', '--host', '127.0.0.1', '--port', '5678',
            '-ngl', 'all', '--fit', 'off', '-c', '64000', '-np', '1', '-b', '256', '-ub', '128',
            '--jinja', '--no-context-shift', '--verbosity', '4',
        ])

    def test_server_environment_retains_library_order_without_mutating_parent(self):
        with patch.dict(os.environ, {'LD_LIBRARY_PATH': 'original', 'TMPDIR': '/parent'}), patch.object(
            hermes_worker_module, 'RUNTIME_SERVER_PATH', Path('/runtime/server'),
        ):
            model_server_environment = hermes_worker_module.build_model_server_environment(
                ['/first', '/second'], Path('/job/tmp'),
            )
            self.assertEqual(model_server_environment['LD_LIBRARY_PATH'], '/runtime:/first:/second')
            self.assertEqual(model_server_environment['HIP_VISIBLE_DEVICES'], '0')
            self.assertEqual(model_server_environment['TMPDIR'], '/job/tmp')
            self.assertEqual(os.environ['LD_LIBRARY_PATH'], 'original')
            self.assertEqual(os.environ['TMPDIR'], '/parent')

    def test_changed_binary_rejects_manifest_library_paths(self):
        with tempfile.TemporaryDirectory() as temporary_runtime_directory, patch.object(
            hermes_worker_module, 'RUNTIME_INSTALL_ROOT', Path(temporary_runtime_directory),
        ), patch.object(hermes_worker_module, 'calculate_file_digest', return_value='changed'):
            runtime_manifest_path = Path(temporary_runtime_directory) / 'prepared.json'
            runtime_manifest_path.write_text(json.dumps({'server_binary_sha256': 'original', 'runtime_library_paths': []}))
            with self.assertRaisesRegex(RuntimeError, 'SHA-256'):
                hermes_worker_module.verified_model_library_paths()


class WorkerModelReadinessTests(unittest.TestCase):
    def setUp(self):
        self.worker_log_path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'server.log'
        self.worker_log_path.write_text('offloaded 32/32 layers to GPU')
        self.worker_server_process = Mock()
        self.worker_server_process.poll.return_value = None
        self.request_model_health = self.enterContext(patch.object(hermes_worker_module.urllib.request, 'urlopen'))
        self.wait_before_retry = self.enterContext(patch.object(hermes_worker_module.time, 'sleep'))

    def _wait_for_model(self):
        return hermes_worker_module.wait_worker_model_ready(self.worker_server_process, 1234, self.worker_log_path)

    def test_connection_timeout_and_loading_both_wait_before_retry(self):
        self.request_model_health.side_effect = [
            TimeoutError(), BytesIO(b'{"status":"loading"}'), BytesIO(b'{"status":"ok"}'),
        ]
        self.assertEqual(self._wait_for_model(), 'offloaded 32/32 layers to GPU')
        self.assertEqual(self.wait_before_retry.call_args_list, [call(1), call(1)])
        self.request_model_health.assert_called_with('http://127.0.0.1:1234/health', timeout=2)

    def test_non_object_response_does_not_confirm_readiness(self):
        self.request_model_health.side_effect = [BytesIO(b'[]'), BytesIO(b'{"status":"ok"}')]
        self.assertEqual(self._wait_for_model(), 'offloaded 32/32 layers to GPU')
        self.wait_before_retry.assert_called_once_with(1)

    def test_loading_stops_at_startup_deadline(self):
        self.request_model_health.return_value = BytesIO(b'{"status":"loading"}')
        with patch.object(hermes_worker_module.time, 'monotonic', side_effect=[0, 1, 240]):
            with self.assertRaisesRegex(TimeoutError, '준비 시간 초과'):
                self._wait_for_model()
        self.request_model_health.assert_called_once()

    def test_exited_process_reports_log_tail_without_health_request(self):
        self.worker_server_process.poll.return_value = 1
        self.worker_log_path.write_text('old log' + 'x' * 2000 + 'load failed')
        with self.assertRaisesRegex(RuntimeError, 'load failed') as startup_failure_result:
            self._wait_for_model()
        self.assertNotIn('old log', str(startup_failure_result.exception))
        self.request_model_health.assert_not_called()

    def test_healthy_server_still_requires_all_gpu_layers(self):
        for model_log_text in ('no offload report', 'offloaded 31/32 layers to GPU'):
            with self.subTest(log=model_log_text):
                self.worker_log_path.write_text(model_log_text)
                self.request_model_health.return_value = BytesIO(b'{"status":"ok"}')
                with self.assertRaisesRegex(RuntimeError, 'GPU 적재'):
                    self._wait_for_model()


class WorkerResultTests(unittest.TestCase):
    def setUp(self):
        self.worker_job_path = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_model_shutdown_waits_ten_seconds_before_kill(self):
        worker_model_process = Mock()
        worker_model_process.wait.side_effect = [subprocess.TimeoutExpired('model', 10), -9]
        hermes_worker_module.stop_hermes_model_process(worker_model_process)
        self.assertEqual(worker_model_process.method_calls, [
            call.terminate(), call.wait(timeout=10), call.kill(), call.wait(),
        ])

    def test_tool_count_skips_incomplete_events_and_linked_logs(self):
        worker_event_path = self.worker_job_path / 'events'
        worker_event_path.write_text('{"type":"tool_use"}\n[]\ninvalid\n{"type":"tool_use"}\n{')
        self.assertEqual(hermes_worker_module._count_recorded_tool_calls(worker_event_path), 2)
        linked_event_path = self.worker_job_path / 'linked'
        linked_event_path.symlink_to(worker_event_path)
        self.assertEqual(hermes_worker_module._count_recorded_tool_calls(linked_event_path), 0)

    def test_partial_result_distinguishes_skipped_and_unfinished_verification(self):
        for agent_exit_code, verification_status_value, expected_partial_flag in (
            (0, 'passed', False), (0, 'not_requested', False), (0, 'not_run', True),
            (0, 'failed', True), (0, 'timed_out', True), (1, 'passed', True), (None, 'not_requested', True),
        ):
            with self.subTest(exit_code=agent_exit_code, verification=verification_status_value):
                hermes_worker_module._save_direct_job_result(
                    self.worker_job_path, b'diff', {'status': verification_status_value}, agent_exit_code, None, {},
                )
                worker_result_record = json.loads((self.worker_job_path / 'result.json').read_text())
                self.assertIs(worker_result_record['partial'], expected_partial_flag)
                self.assertEqual(worker_result_record['evidence']['scope'], 'direct_workspace')
                self.assertEqual(worker_result_record['diff_bytes'], 4)

    def test_diff_survives_result_write_failure(self):
        with patch.object(hermes_worker_module, 'write_record_atomically', side_effect=OSError('full')):
            with self.assertRaises(OSError):
                hermes_worker_module._save_direct_job_result(
                    self.worker_job_path, b'partial diff', {'status': 'not_run'}, None, None, {},
                )
        self.assertEqual((self.worker_job_path / 'change.diff').read_bytes(), b'partial diff')
        self.assertFalse((self.worker_job_path / 'result.json').exists())


class IndependentVerificationCommandTests(unittest.TestCase):
    def setUp(self):
        self.worker_job_path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.worker_workspace_path = self.worker_job_path / 'workspace'
        self.worker_environment_path = self.worker_job_path / 'venv'

    def test_unreadable_verification_controls_block_execution(self):
        for control_read_failure in (FileNotFoundError(), PermissionError(), ValueError()):
            with self.subTest(error=type(control_read_failure).__name__), patch.object(
                hermes_worker_module, 'hash_hermes_verification_controls', side_effect=control_read_failure,
            ):
                self.assertFalse(hermes_worker_module._verification_controls_match(self.worker_workspace_path, {}))

    def test_initial_result_distinguishes_pending_from_unrequested_verification(self):
        requested_module_names = ['workflow.tests.test_hermes_service']
        self.assertEqual(hermes_worker_module._initial_verification_record(requested_module_names), {
            'status': 'not_run', 'modules': requested_module_names, 'exit_code': None,
        })
        self.assertEqual(hermes_worker_module._initial_verification_record([]), {
            'status': 'not_requested', 'modules': [], 'exit_code': None,
        })

    def test_repository_mounts_precede_readonly_project_environment(self):
        for uses_multiple_repositories in (False, True):
            for uses_direct_workspace in (False, True):
                with self.subTest(multi=uses_multiple_repositories, direct=uses_direct_workspace):
                    expected_working_directory = '/workspace/slime-workflow' if uses_multiple_repositories else '/workspace'
                    repository_mount_arguments = ['--bind', '/source', expected_working_directory]
                    with patch.object(hermes_worker_module, 'direct_mounts', return_value=repository_mount_arguments):
                        verification_command_arguments = hermes_worker_module._build_verification_command(
                            self.worker_workspace_path, self.worker_environment_path, ['workflow.tests.test_hermes_service'],
                            multi_workspace=uses_multiple_repositories,
                            direct_repositories=[] if uses_direct_workspace else None,
                        )
                    working_directory_index = verification_command_arguments.index('--chdir') + 1
                    self.assertEqual(verification_command_arguments[working_directory_index], expected_working_directory)
                    environment_mount_target = expected_working_directory + '/.venv'
                    if uses_direct_workspace:
                        source_mount_index = verification_command_arguments.index('/source')
                        self.assertEqual(verification_command_arguments[source_mount_index + 2:source_mount_index + 5],
                                         ['--ro-bind', str(self.worker_environment_path), environment_mount_target])
                    else:
                        self.assertNotIn('/source', verification_command_arguments)
                        self.assertIn(environment_mount_target, verification_command_arguments)
                    self.assertEqual(verification_command_arguments[-5:], [
                        '--', '/workspace/.venv/bin/python', 'workflow/tests/run_management_audit.py',
                        '--module', 'workflow.tests.test_hermes_service',
                    ])

    def test_unregistered_module_preserves_existing_verification_log(self):
        verification_log_path = self.worker_job_path / 'verification.log'
        verification_log_path.write_text('previous result')
        with patch.object(hermes_worker_module.subprocess, 'run') as run_verification_command:
            with self.assertRaises(ValueError):
                hermes_worker_module.execute_hermes_independent_verification(
                    self.worker_job_path, self.worker_workspace_path, self.worker_environment_path, ['unregistered'],
                )
            run_verification_command.assert_not_called()
        self.assertEqual(verification_log_path.read_text(), 'previous result')


class WorkerRequestRoutingTests(unittest.TestCase):
    registered_example_prompt = (
        'Kimodo 바닥 휴식 예제(male_floor_rest_cycle)를 최신 설정 그대로 사용하여 서기 64프레임, '
        '휴식 64프레임, 일어서기 64프레임의 총 192프레임 순차 생성 작업을 접수해 주세요. '
        '예제의 나머지 설정과 참조 이미지도 그대로 사용해 주세요.'
    )

    def test_registered_example_records_proposal_without_starting_model(self):
        with tempfile.TemporaryDirectory() as temporary_job_directory:
            worker_job_path = Path(temporary_job_directory)
            (worker_job_path / 'request.json').write_text(json.dumps({'prompt': self.registered_example_prompt}))
            with patch.object(hermes_worker_module, 'wait_hermes_gpu_reservation'), patch.object(
                hermes_worker_module, 'verify_hermes_model_integrity',
            ) as verify_model_integrity, patch.object(hermes_worker_module.subprocess, 'Popen') as launch_worker_process:
                hermes_worker_module.execute_hermes_gpu_job(worker_job_path)
            verify_model_integrity.assert_not_called()
            launch_worker_process.assert_not_called()
            worker_result_event = json.loads((worker_job_path / 'hermes-events.jsonl').read_text())
            self.assertEqual(worker_result_event['type'], 'result')
            self.assertIn('male_floor_rest_cycle', worker_result_event['text'])
            self.assertEqual(worker_result_event['source'], 'registered-kimodo-example')
            self.assertEqual(json.loads((worker_job_path / 'result.json').read_text()), {
                'agent_exit_code': 0, 'source': 'registered-kimodo-example', 'partial': False,
                'verification': {'status': 'not_requested', 'modules': [], 'exit_code': None},
            })

    def test_verification_context_cleanup_and_changed_prompt_skip_example_response(self):
        for worker_request_record, verification_module_names in (
            ({'prompt': self.registered_example_prompt}, ['workflow.tests.test_hermes_service']),
            ({'prompt': self.registered_example_prompt, 'context': {'only': True}}, []),
            ({'prompt': self.registered_example_prompt + ' 설정을 변경해 주세요.'}, []),
        ):
            with self.subTest(request=worker_request_record):
                self.assertIsNone(hermes_worker_module._resolve_registered_example(
                    worker_request_record, verification_module_names,
                ))

    def test_model_route_rejects_mismatches_and_retired_requests(self):
        for worker_request_record, uses_resident_model, uses_openai_model in (
            ({'model_profile': 'qwen3.5-4b'}, False, False),
            ({'model_profile': 'qwen3.5-4b'}, True, False),
            ({'model_profile': 'openai-gpt-6.2-sol'}, False, False),
            ({'model_profile': 'openai-gpt-6.2-sol', 'context': {'only': True}}, False, True),
            ({}, False, True),
        ):
            with self.subTest(request=worker_request_record, resident=uses_resident_model), self.assertRaises(ValueError):
                hermes_worker_module._validate_worker_model_route(
                    worker_request_record, uses_resident_model=uses_resident_model, openai_mode=uses_openai_model,
                )

    def test_saved_openai_profile_is_preserved_for_recovery(self):
        self.assertEqual(hermes_worker_module._validate_worker_model_route(
            {'model_profile': 'openai-gpt-4o-mini'}, uses_resident_model=False, openai_mode=True,
        ), 'openai-gpt-4o-mini')


class WorkerSandboxCommandTests(unittest.TestCase):
    def test_multi_workspace_rejects_missing_or_linked_rules_before_mounting(self):
        with tempfile.TemporaryDirectory() as temporary_job_directory:
            source_workspace_path = Path(temporary_job_directory)
            worker_workspace_path = source_workspace_path / 'workspace'
            worker_workspace_path.mkdir()
            workspace_rules_path = source_workspace_path / 'AGENTS.md'
            for use_linked_rules in (False, True):
                if use_linked_rules:
                    original_rules_path = source_workspace_path / 'original.md'
                    original_rules_path.touch()
                    workspace_rules_path.symlink_to(original_rules_path)
                with self.subTest(linked=use_linked_rules), self.assertRaisesRegex(ValueError, '작업 공간 지침'):
                    hermes_worker_module._worker_repository_mounts(
                        source_workspace_path, worker_workspace_path, source_workspace_path / '.venv', [], True,
                    )
                self.assertFalse((worker_workspace_path / 'AGENTS.md').exists())

    def test_direct_repository_mounts_precede_rules_and_python_environment(self):
        with tempfile.TemporaryDirectory() as temporary_job_directory:
            source_workspace_path = Path(temporary_job_directory)
            worker_workspace_path = source_workspace_path / 'workspace'
            worker_workspace_path.mkdir()
            workspace_rules_path = source_workspace_path / 'AGENTS.md'
            workspace_rules_path.touch()
            with patch.object(hermes_worker_module, 'direct_mounts', return_value=['--bind', '/source', '/workspace/project']):
                repository_mount_arguments = hermes_worker_module._worker_repository_mounts(
                    source_workspace_path, worker_workspace_path, Path('/venv'), [], True,
                )
            self.assertEqual(repository_mount_arguments, [
                '--bind', '/source', '/workspace/project',
                '--ro-bind', str(workspace_rules_path), '/workspace/AGENTS.md',
                '--ro-bind', '/venv', '/workspace/slime-workflow/.venv',
            ])

    def test_client_options_respect_model_context_and_verification(self):
        for worker_model_profile, worker_request_record, verification_module_names, expected_client_options in (
            ('qwen3.8-27b', {}, [], ['--operational']),
            ('qwen3.8-27b', {'context': {'context_mode': 'coding'}}, [], []),
            ('openai-gpt-4o-mini', {}, ['test'], ['--openai']),
            ('openai-gpt-6.2-sol', {}, [], ['--openai', '--sol-responses', '--operational']),
        ):
            with self.subTest(model=worker_model_profile, request=worker_request_record):
                self.assertEqual(hermes_worker_module._worker_client_options(
                    worker_request_record, worker_model_profile, verification_module_names,
                    openai_mode=worker_model_profile.startswith('openai-'),
                ), expected_client_options)


class WorkerSessionTests(unittest.TestCase):
    def setUp(self):
        self.worker_job_directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.control_script_directory = self.worker_job_directory / 'control-scripts'
        self.worker_sandbox_arguments = ['bwrap', '--clearenv', '--', 'client', '--operational']

    def _run_worker_session(self, *, context_only_request=False, openai_mode=False):
        return hermes_worker_module._run_worker_session(
            self.worker_job_directory, {'context': {'only': context_only_request}},
            self.worker_sandbox_arguments, self.control_script_directory, openai_mode=openai_mode,
        )

    def test_context_only_reports_result_without_starting_live_worker(self):
        for context_result_state, expected_result_text in (
            ('compressed', '대화 정리 완료'), ('not_needed', '정리할 대화가 없습니다.'),
        ):
            with self.subTest(state=context_result_state), patch.object(
                hermes_worker_module, 'prepare_worker_context', return_value=context_result_state,
            ), patch.object(hermes_worker_module, '_run_live_worker') as run_live_worker:
                self.assertEqual(self._run_worker_session(context_only_request=True), 0)
                run_live_worker.assert_not_called()
                worker_event_path = self.worker_job_directory / 'hermes-events.jsonl'
                self.assertEqual(json.loads(worker_event_path.read_text()), {'type': 'result', 'text': expected_result_text})
                self.assertFalse((self.worker_job_directory / 'live-control').exists())

    def test_external_model_skips_local_context_and_returns_worker_exit_code(self):
        with patch.object(hermes_worker_module, 'prepare_worker_context') as prepare_local_context, patch.object(
            hermes_worker_module, '_run_live_worker', return_value=7,
        ):
            self.assertEqual(self._run_worker_session(openai_mode=True), 7)
            prepare_local_context.assert_not_called()

    def test_live_command_preserves_context_command_and_client_options(self):
        original_sandbox_arguments = self.worker_sandbox_arguments.copy()
        live_worker_command = hermes_worker_module._build_live_worker_command(
            self.worker_sandbox_arguments, Path('/scripts'), Path('/live'),
        )
        self.assertEqual(self.worker_sandbox_arguments, original_sandbox_arguments)
        self.assertEqual(live_worker_command, [
            'bwrap', '--clearenv', '--bind', '/live', '/control/live',
            '--ro-bind', '/scripts/live_instruction_launcher.py', '/control/live_instruction_launcher.py',
            '--ro-bind', '/scripts/live_instruction_runtime.py', '/control/live_instruction_runtime.py',
            '--ro-bind', '/scripts/live_instruction_sitecustomize.py', '/control/sitecustomize.py',
            '--ro-bind', '/scripts/live_instruction_worker_adapter.py', '/control/live_instruction_worker_adapter.py',
            '--', 'client', '--operational',
        ])

    def test_interrupted_live_worker_closes_event_stream_and_stops_process(self):
        with patch.object(hermes_worker_module, 'prepare_worker_context', return_value='unchanged'), patch.object(
            hermes_worker_module.subprocess, 'Popen',
        ) as launch_worker_process, patch.object(hermes_worker_module, 'wait_for_progress', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self._run_worker_session()
        launch_worker_process.return_value.terminate.assert_called_once()
        launch_worker_process.return_value.wait.assert_called_once_with(timeout=3)
        self.assertTrue(launch_worker_process.call_args.kwargs['stdout'].closed)


class HermesWorkerTests(unittest.TestCase):
    def test_field_eagle_eye_guidance_uses_openai_and_retires_flux(self):
        with tempfile.TemporaryDirectory() as temporary:
            job=Path(temporary)
            workspace=Path(__file__).resolve().parents[2]
            hermes_worker_module.prepare_task_guidance(job, workspace, {'prompt':'갈대 여울 필드 이글아이뷰를 그려줘', 'image_selection_version':1, 'minimax_preferred':True})
            self.assertIn('/control/task-guides/openai_image.txt', (job/'query.txt').read_text())
            self.assertIn('openai-image', (job/'task-guides/openai_image.txt').read_text())
            image_guide=(job/'task-guides/image.txt').read_text()
            self.assertNotIn('FLUX', image_guide)
            self.assertNotIn('flux-character', image_guide)

    def test_document_bridge_preserves_actionable_missing_root_error(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        for name in ('design-references', 'story-scene', 'relation-list'):
            with self.subTest(name=name):
                client, server = socket.socketpair()
                with client, patch('workflow.common.management_gateway.execute_management_command', side_effect=ValueError('설정된 문서 폴더가 없거나 접근할 수 없습니다. 작업 공간 설정을 확인하세요.')):
                    thread=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(server,))
                    thread.start()
                    client.sendall((name+' {}\n').encode())
                    result=json.loads(client.makefile('rb').readline())
                    thread.join(timeout=3)
                self.assertEqual(result, {'error':'작가 문서 폴더에 접근할 수 없습니다. 작업 공간 설정을 확인하세요.'})

    def test_control_scripts_remain_fixed_when_source_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            names = ('HERMES_SANDBOX_CLIENT', 'HERMES_CONTEXT_RUNTIME', 'HERMES_OBSERVER_CLIENT',
                     'HERMES_LIVE_LAUNCHER', 'HERMES_LIVE_RUNTIME', 'HERMES_LIVE_SITECUSTOMIZE', 'HERMES_LIVE_WORKER_ADAPTER')
            source = root / 'source'; source.mkdir()
            files = {name: source / (name.lower() + '.py') for name in names}
            for path in files.values():
                path.write_text('original')
            with patch.multiple(hermes_worker_module, **files):
                snapshot = hermes_worker_module.snapshot_control_scripts(root)
            files['HERMES_SANDBOX_CLIENT'].write_text('changed')
            self.assertEqual((snapshot / files['HERMES_SANDBOX_CLIENT'].name).read_text(), 'original')

    def test_control_script_link_is_rejected_before_reading_missing_target(self):
        worker_job_directory = hermes_worker_module.WORKFLOW_ROOT_DIRECTORY
        linked_script_path = worker_job_directory / 'linked.py'
        linked_script_path.symlink_to('missing.py')
        with patch.object(hermes_worker_module, 'HERMES_SANDBOX_CLIENT', linked_script_path):
            with self.assertRaisesRegex(RuntimeError, '제어 스크립트'):
                hermes_worker_module.snapshot_control_scripts(worker_job_directory)
        self.assertFalse((worker_job_directory / 'control-scripts').exists())

    def test_control_script_change_stops_before_creating_directory(self):
        worker_job_directory = hermes_worker_module.WORKFLOW_ROOT_DIRECTORY
        source_script_path = worker_job_directory / 'source.py'
        source_script_path.write_text('original')
        original_script_reader = hermes_worker_module._read_control_script

        def read_then_modify(control_script_path):
            original_script_bytes = original_script_reader(control_script_path)
            if control_script_path == source_script_path:
                source_script_path.write_text('changed')
            return original_script_bytes

        with patch.object(hermes_worker_module, 'HERMES_SANDBOX_CLIENT', source_script_path), \
             patch.object(hermes_worker_module, '_read_control_script', side_effect=read_then_modify):
            with self.assertRaisesRegex(RuntimeError, '제어 스크립트'):
                hermes_worker_module.snapshot_control_scripts(worker_job_directory)
        self.assertFalse((worker_job_directory / 'control-scripts').exists())

    def test_control_script_snapshot_preserves_existing_directory(self):
        worker_job_directory = hermes_worker_module.WORKFLOW_ROOT_DIRECTORY
        control_script_directory = hermes_worker_module.snapshot_control_scripts(worker_job_directory)
        saved_script_path = control_script_directory / hermes_worker_module.HERMES_SANDBOX_CLIENT.name
        saved_script_path.write_text('existing')
        with self.assertRaises(FileExistsError):
            hermes_worker_module.snapshot_control_scripts(worker_job_directory)
        self.assertEqual(saved_script_path.read_text(), 'existing')

    def setUp(self):
        current_trial_directory = tempfile.TemporaryDirectory()
        self.addCleanup(current_trial_directory.cleanup)
        current_trial_root = Path(current_trial_directory.name)
        current_python_path = current_trial_root / '.venv/bin/python'
        current_python_path.parent.mkdir(parents=True)
        current_python_path.touch()
        current_root_patch = patch.object(hermes_worker_module, 'WORKFLOW_ROOT_DIRECTORY', current_trial_root)
        current_root_patch.start()
        self.addCleanup(current_root_patch.stop)

    def test_execution_evidence_distinguishes_claims_from_recorded_actions(self):
        with tempfile.TemporaryDirectory() as directory:
            events = Path(directory) / 'events.jsonl'
            events.write_text('\n'.join([json.dumps({'type': 'result', 'text': '수정과 검증 완료'}), 'bad json']), encoding='utf-8')
            evidence = hermes_worker_module.summarize_execution_evidence(events, b'', {'status': 'not_requested'})
            self.assertEqual(evidence, {'tool_calls': 0, 'workspace_changed': False,
                                        'independent_verification': 'not_requested', 'scope': 'isolated_workspace'})
            events.write_text(json.dumps({'type': 'tool_use', 'name': 'terminal'}) + '\n', encoding='utf-8')
            evidence = hermes_worker_module.summarize_execution_evidence(events, b'diff', {'status': 'passed'})
            self.assertEqual(evidence['tool_calls'], 1)
            self.assertTrue(evidence['workspace_changed'])
            self.assertEqual(evidence['independent_verification'], 'passed')

    def test_model_use_guard_distinguishes_running_worker_from_preparation(self):
        from workflow.common.model_prepare_process import inspect_registered_preparation, start_registered_preparation, hold_hermes_model_usage_guard
        current_working_root = hermes_worker_module.WORKFLOW_ROOT_DIRECTORY
        current_job_path = current_working_root / 'job'
        current_job_path.mkdir()
        def check_running_model_guard(current_job_value):
            self.assertEqual(current_job_value, current_job_path)
            self.assertEqual(inspect_registered_preparation(current_working_root, 'hermes-model'), 'idle')
            with patch('workflow.common.model_prepare_process.subprocess.Popen') as current_spawn_mock:
                with self.assertRaisesRegex(ValueError, '모델이 준비 또는 실행 중'):
                    start_registered_preparation(current_working_root, 'hermes-model')
                current_spawn_mock.assert_not_called()
            raise RuntimeError('모의 작업 종료')
        with patch.object(hermes_worker_module, 'wait_hermes_gpu_reservation'), patch.object(hermes_worker_module, 'execute_hermes_gpu_job', side_effect=check_running_model_guard) as current_worker_mock:
            with self.assertRaisesRegex(RuntimeError, '모의 작업 종료'):
                hermes_worker_module.execute_guarded_hermes_gpu_job(current_job_path)
            with hold_hermes_model_usage_guard(current_working_root):
                with self.assertRaisesRegex(ValueError, '모델이 준비 또는 실행 중'):
                    hermes_worker_module.execute_guarded_hermes_gpu_job(current_job_path)
            current_worker_mock.assert_called_once()
        with hold_hermes_model_usage_guard(current_working_root):
            pass

    def test_model_use_conflict_records_actionable_job_failure(self):
        from workflow.common.model_prepare_process import hold_hermes_model_usage_guard
        current_working_root = hermes_worker_module.WORKFLOW_ROOT_DIRECTORY
        current_job_path = current_working_root / 'job-conflict'
        current_job_path.mkdir()
        (current_job_path / 'status.json').write_text(json.dumps({'status':'running'}))
        with hold_hermes_model_usage_guard(current_working_root), patch.object(hermes_worker_module, 'wait_hermes_gpu_reservation') as current_reservation_mock, patch.object(hermes_worker_module, 'execute_hermes_gpu_job') as current_execution_mock:
            with self.assertRaisesRegex(ValueError, '모델이 준비 또는 실행 중'):
                hermes_worker_module.execute_guarded_hermes_gpu_job(current_job_path)
            current_execution_mock.assert_not_called()
            current_reservation_mock.assert_called_once_with(current_job_path.resolve())
        current_status_record = json.loads((current_job_path / 'status.json').read_text())
        self.assertEqual(current_status_record['status'], 'failed')
        self.assertIn('준비 또는 사용 중', current_status_record['error'])
        self.assertIn('새 요청', current_status_record['error'])

    def test_inference_guards_share_but_block_model_preparation(self):
        from workflow.common.model_prepare_process import hold_hermes_model_usage_guard, HermesModelUsageBusy
        root = hermes_worker_module.WORKFLOW_ROOT_DIRECTORY
        with hold_hermes_model_usage_guard(root, inference=True):
            with hold_hermes_model_usage_guard(root, inference=True):
                with self.assertRaises(HermesModelUsageBusy):
                    with hold_hermes_model_usage_guard(root):
                        pass
        with hold_hermes_model_usage_guard(root):
            with self.assertRaises(HermesModelUsageBusy):
                with hold_hermes_model_usage_guard(root, inference=True):
                    pass

    def test_model_use_guard_stays_with_detached_preparation_process(self):
        import sys
        from workflow.common.model_prepare_process import hold_hermes_model_usage_guard, start_detached_preparation, start_registered_preparation, inspect_registered_preparation
        current_working_root = hermes_worker_module.WORKFLOW_ROOT_DIRECTORY
        current_state_root = current_working_root / '.local/model-preparation/hermes-model'
        current_script_path = current_working_root / 'fake_prepare.py'
        current_script_path.write_text('import time\ntime.sleep(0.8)\n')
        current_process_handle = start_detached_preparation(current_state_root, [sys.executable, str(current_script_path)], current_working_root, return_process_value=True, current_usage_guard=hold_hermes_model_usage_guard(current_working_root))
        try:
            self.assertEqual(inspect_registered_preparation(current_working_root, 'hermes-model'), 'running')
            with patch('workflow.common.model_prepare_process.subprocess.Popen') as current_duplicate_spawn:
                self.assertEqual(start_registered_preparation(current_working_root, 'hermes-model'), {'preparation_status': 'running'})
                current_duplicate_spawn.assert_not_called()
            with self.assertRaisesRegex(ValueError, '모델이 준비 또는 실행 중'):
                with hold_hermes_model_usage_guard(current_working_root):
                    pass
            self.assertEqual(current_process_handle.wait(timeout=5), 0)
            with hold_hermes_model_usage_guard(current_working_root):
                pass
        finally:
            if current_process_handle.poll() is None:
                current_process_handle.terminate()
                current_process_handle.wait(timeout=5)

    def test_real_isolated_network_cannot_reach_host_loopback(self):
        import shutil
        import socket
        import sys
        current_bwrap_path = shutil.which('bwrap')
        if current_bwrap_path is None:
            self.skipTest('bubblewrap이 없습니다.')
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as current_listener_socket:
            current_listener_socket.bind(('127.0.0.1', 0))
            current_listener_socket.listen(2)
            current_listener_port = current_listener_socket.getsockname()[1]
            with socket.create_connection(('127.0.0.1', current_listener_port), timeout=2):
                pass
            current_sandbox_code = "import json,os,socket,sys; s=socket.socket(); s.settimeout(2); result=s.connect_ex(('127.0.0.1',int(sys.argv[1]))); print(json.dumps({'connect_result':result,'test_env':os.environ.get('HERMES_BOUNDARY_TEST_VALUE'),'host_home_visible':os.path.exists('/home')}))"
            current_sandbox_arguments = [current_bwrap_path, '--die-with-parent', '--unshare-all', '--clearenv', '--ro-bind', '/usr', '/usr', '--ro-bind', '/lib', '/lib', '--ro-bind', '/lib64', '/lib64', '--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev', '--', '/usr/bin/python3', '-c', current_sandbox_code, str(current_listener_port)]
            current_sandbox_environment = dict(os.environ, HERMES_BOUNDARY_TEST_VALUE='not-for-sandbox')
            current_sandbox_result = subprocess.run(current_sandbox_arguments, env=current_sandbox_environment, capture_output=True, text=True, timeout=10)
            if current_sandbox_result.returncode and ('Operation not permitted' in current_sandbox_result.stderr or 'Creating new namespace failed' in current_sandbox_result.stderr or any(message in current_sandbox_result.stderr for message in ('No permissions to create new namespace', 'No permissions to create a new namespace'))):
                self.skipTest('이 환경은 격리 네임스페이스 실행을 허용하지 않습니다.')
            self.assertEqual(current_sandbox_result.returncode, 0, current_sandbox_result.stderr)
            current_sandbox_record = json.loads(current_sandbox_result.stdout)
            self.assertNotEqual(current_sandbox_record['connect_result'], 0)
            self.assertIsNone(current_sandbox_record['test_env'])
            self.assertFalse(current_sandbox_record['host_home_visible'])

    def test_audio_source_status_fixed_bridge_validates_input(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge,audio_operations
        current_job_identifier='2026-11-18_00-00-00-12345678'
        for current_payload_value,current_expected_key in (({'service':'music-minimax','job_id':current_job_identifier},'job'),({'service':'music-minimax','job_id':current_job_identifier,'extra':1},'error')):
            with self.subTest(payload=current_payload_value):
                current_client_socket,current_server_socket=socket.socketpair()
                with current_client_socket,patch.object(audio_operations,'read_hermes_audio_source_job',return_value={'status':'queued'}) as current_reader_mock:
                    current_thread_value=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                    current_thread_value.start()
                    current_client_socket.sendall(b'audio-source-status '+json.dumps(current_payload_value).encode()+b'\n')
                    current_response_value=json.loads(current_client_socket.makefile('rb').readline())
                    current_thread_value.join(timeout=3)
                    self.assertIn(current_expected_key,current_response_value)
                    self.assertEqual(current_reader_mock.call_count,1 if current_expected_key=='job' else 0)

    def test_observer_bridge_accepts_only_fixed_read_request(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        for current_request_bytes, current_expected_key in ((b'gpu-queue\n', 'gpu'), (b'gpu-queue\nother\n', 'error'), (b'run shell\n', 'error')):
            with self.subTest(request=current_request_bytes):
                current_client_socket, current_server_socket = socket.socketpair()
                self.addCleanup(current_client_socket.close)
                self.addCleanup(current_server_socket.close)
                with patch.object(management_bridge, 'read_hermes_management_snapshot', return_value={'gpu': {'status':'idle'}}) as current_snapshot_mock:
                    current_thread_handle = threading.Thread(target=management_bridge.handle_hermes_observer_connection, args=(current_server_socket,))
                    current_thread_handle.start()
                    current_client_socket.sendall(current_request_bytes)
                    current_response_record = json.loads(current_client_socket.makefile('rb').readline())
                    current_thread_handle.join(timeout=3)
                    self.assertFalse(current_thread_handle.is_alive())
                    self.assertIn(current_expected_key, current_response_record)
                    self.assertEqual(current_snapshot_mock.call_count, 1 if current_expected_key == 'gpu' else 0)

    def test_content_database_bridge_only_accepts_fixed_request(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        for current_request_bytes, current_allowed_value in ((b'content-database-status\n',True),(b'content-database-status extra\n',False)):
            with self.subTest(request=current_request_bytes):
                current_client_socket, current_server_socket = socket.socketpair()
                self.addCleanup(current_client_socket.close)
                with patch.object(management_bridge, 'read_hermes_content_database_status', return_value={'status':'unavailable'}) as current_status_mock:
                    current_thread_handle = threading.Thread(target=management_bridge.handle_hermes_observer_connection, args=(current_server_socket,))
                    current_thread_handle.start()
                    current_client_socket.sendall(current_request_bytes)
                    current_response_value = json.loads(current_client_socket.makefile('rb').readline())
                    current_thread_handle.join(timeout=3)
                    if current_allowed_value:
                        self.assertEqual(current_response_value['status'],'unavailable')
                        current_status_mock.assert_called_once()
                    else:
                        self.assertIn('error',current_response_value)
                        current_status_mock.assert_not_called()

    def test_kimodo_resume_bridge_only_allows_valid_preview_identifier(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        current_valid_identifier='2026-11-20_00-00-00-12345678'
        current_cases=((('kimodo-resume-preview '+current_valid_identifier+'\n').encode(),True),(b'kimodo-resume-preview ../invalid\n',False),(('kimodo-resume-preview '+current_valid_identifier+'\nresume\n').encode(),False))
        for current_request_bytes,current_allowed_value in current_cases:
            with self.subTest(current_request_bytes=current_request_bytes):
                current_client_socket,current_server_socket=socket.socketpair()
                self.addCleanup(current_client_socket.close)
                with patch('workflow.domains.hermes_agent.kimodo_resume_operations.preview_hermes_kimodo_resume',return_value={'service':'kimodo','job_id':current_valid_identifier}) as current_preview_mock,patch('workflow.domains.hermes_agent.kimodo_resume_operations.submit_hermes_kimodo_resume_once') as current_submit_mock:
                    current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                    current_thread_handle.start()
                    current_client_socket.sendall(current_request_bytes)
                    current_response_record=json.loads(current_client_socket.makefile('rb').readline())
                    current_thread_handle.join(timeout=3)
                    self.assertFalse(current_thread_handle.is_alive())
                    if current_allowed_value:
                        self.assertEqual(current_response_record['job_id'],current_valid_identifier)
                        current_preview_mock.assert_called_once_with(current_valid_identifier)
                    else:
                        self.assertIn('error',current_response_record)
                        current_preview_mock.assert_not_called()
                    current_submit_mock.assert_not_called()

    def test_sandbox_rejects_retired_flux_preview_before_connecting(self):
        from workflow.domains.hermes_agent.management_status_client import read_sandbox_management_status
        with patch('workflow.domains.hermes_agent.management_status_client.socket.socket') as factory:
            with self.assertRaises(ValueError):
                read_sandbox_management_status('flux-resume-preview', '{}')
            for kind in ('flux-source-status', 'character-source-status'):
                with self.assertRaises(ValueError):
                    read_sandbox_management_status(kind, '{}')
            factory.assert_not_called()

    def test_sandbox_kimodo_resume_preview_validates_job_id(self):
        from workflow.domains.hermes_agent.management_status_client import read_sandbox_management_status
        current_job_identifier='2026-11-20_00-00-00-12345678'
        with patch('workflow.domains.hermes_agent.management_status_client.socket.socket') as current_socket_factory:
            current_socket_value=current_socket_factory.return_value.__enter__.return_value
            current_socket_value.recv.return_value=b'{"service":"kimodo"}\n'
            self.assertEqual(read_sandbox_management_status('kimodo-resume-preview',current_job_identifier),{'service':'kimodo'})
            current_socket_value.sendall.assert_called_once_with(('kimodo-resume-preview '+current_job_identifier+'\n').encode())
        with self.assertRaises(ValueError):read_sandbox_management_status('kimodo-resume-preview','../invalid')

    def test_city_map_bridge_reads_only_valid_city_identifier(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        for current_request_bytes,current_allowed in ((b'city-map stonewarm\n',True),(b'city-map ../secret\n',False),(b'city-map stonewarm\nother\n',False)):
            with self.subTest(request=current_request_bytes):
                current_client_socket,current_server_socket=socket.socketpair()
                self.addCleanup(current_client_socket.close)
                with patch('workflow.domains.hermes_agent.city_map_operations.load_hermes_city_map',return_value={'map':'stonewarm','generation':1,'revision':2,'document':{}}) as current_reader_mock:
                    current_thread=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                    current_thread.start()
                    current_client_socket.sendall(current_request_bytes)
                    current_response=json.loads(current_client_socket.makefile('rb').readline())
                    current_thread.join(timeout=3)
                    self.assertFalse(current_thread.is_alive())
                    if current_allowed:
                        self.assertEqual(current_response['map'],'stonewarm')
                        current_reader_mock.assert_called_once_with('stonewarm')
                    else:
                        self.assertIn('error',current_response)
                        current_reader_mock.assert_not_called()

    def test_city_map_bridge_rejects_oversize_response_without_partial_document(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        current_client_socket,current_server_socket=socket.socketpair()
        self.addCleanup(current_client_socket.close)
        with patch('workflow.domains.hermes_agent.city_map_operations.load_hermes_city_map',return_value={'map':'stonewarm','document':'x'*262144}):
            current_thread=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
            current_thread.start()
            current_client_socket.sendall(b'city-map stonewarm\n')
            current_response=json.loads(current_client_socket.makefile('rb').readline())
            current_thread.join(timeout=3)
            self.assertIn('크기 제한 초과',current_response['error'])
            self.assertNotIn('document',current_response)

    def test_expression_catalog_bridge_validates_fixed_request(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        for current_request_bytes,current_allowed in ((b'expression-catalog {"query":"joy"}\n',True),(b'expression-catalog {"query":"joy","query":"bad"}\n',False),(b'expression-catalog {"path":"/tmp"}\n',False)):
            with self.subTest(request=current_request_bytes):
                current_client_socket,current_server_socket=socket.socketpair()
                self.addCleanup(current_client_socket.close)
                current_thread=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                current_thread.start()
                current_client_socket.sendall(current_request_bytes)
                current_response=json.loads(current_client_socket.makefile('rb').readline())
                current_thread.join(timeout=3)
                self.assertIn('records' if current_allowed else 'error',current_response)
                if current_allowed:self.assertIn({'id':'joy','label':'기쁨'},current_response['records'])

    def test_source_history_bridge_rejects_invalid_or_extra_input(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge,audio_operations
        for current_request_bytes,current_allowed_value in ((b'source-history {"service":"minimax-h3-image","limit":1}\n',True),(b'source-history {"service":"minimax-h3-image","query":"12345678"}\n',True),(b'source-history {"service":"minimax-h3-image","service":"kimodo"}\n',False),(b'source-history {"service":"minimax-h3-image","path":"/tmp"}\n',False)):
            with self.subTest(request=current_request_bytes):
                current_client_socket,current_server_socket=socket.socketpair()
                self.addCleanup(current_client_socket.close)
                with patch.object(audio_operations,'read_hermes_generator_source_history',return_value={'records':[]}) as current_history_mock:
                    current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                    current_thread_handle.start()
                    current_client_socket.sendall(current_request_bytes)
                    current_response_value=json.loads(current_client_socket.makefile('rb').readline())
                    current_thread_handle.join(timeout=3)
                    self.assertEqual(current_history_mock.call_count,int(current_allowed_value))
                    self.assertIn('records' if current_allowed_value else 'error',current_response_value)

    def test_sandbox_client_preserves_fixed_resume_and_cleanup_errors(self):
        import re
        from workflow.domains.hermes_agent.management_status_client import read_sandbox_management_status
        current_error_cases=(('video-resume-preview','{}','영상 재개 검토 실패: 작업과 원 서비스 상태를 확인하세요.'),('cleanup-preview','kimodo','정리 미리보기를 확인할 수 없습니다. 원 서비스 상태를 확인하세요.'),('cleanup-preview','kimodo','/private/path'))
        for current_request_kind,current_request_input,current_error_text in current_error_cases:
            with self.subTest(request=current_request_kind,error=current_error_text),patch('workflow.domains.hermes_agent.management_status_client.socket.socket') as current_socket_factory:
                current_socket_value=current_socket_factory.return_value.__enter__.return_value
                current_socket_value.recv.return_value=(json.dumps({'error':current_error_text},ensure_ascii=False)+'\n').encode()
                current_expected_text='관리 상태 조회가 거절됐습니다.' if current_error_text=='/private/path' else current_error_text
                with self.assertRaisesRegex(ValueError,re.escape(current_expected_text)):
                    read_sandbox_management_status(current_request_kind,current_request_input)

    def test_map_database_receipt_sandbox_client_sends_fixed_request(self):
        from workflow.domains.hermes_agent.management_status_client import read_sandbox_management_status
        current_request_text=json.dumps({'database_request_id':'test','request_sha256':'a'*64})
        with patch('workflow.domains.hermes_agent.management_status_client.socket.socket') as current_socket_factory:
            current_socket_value=current_socket_factory.return_value.__enter__.return_value
            current_socket_value.recv.return_value=b'{"state":"not_found"}\n'
            self.assertEqual(read_sandbox_management_status('map-database-receipt',current_request_text),{'state':'not_found'})
            current_socket_value.sendall.assert_called_once_with(('map-database-receipt '+current_request_text+'\n').encode())
        current_long_request=json.dumps({'database_request_id':'😀'*180,'request_sha256':'a'*64})
        with patch('workflow.domains.hermes_agent.management_status_client.socket.socket') as current_socket_factory:
            current_socket_value=current_socket_factory.return_value.__enter__.return_value
            current_socket_value.recv.return_value=b'{"state":"not_found"}\n'
            self.assertEqual(read_sandbox_management_status('map-database-receipt',current_long_request),{'state':'not_found'})
        with self.assertRaises(ValueError):read_sandbox_management_status('map-database-receipt','x'*4001)
        with self.assertRaises(ValueError):read_sandbox_management_status('map-database-receipt','{}\nrun shell')

    def test_map_database_receipt_bridge_rejects_extra_and_invalid_inputs(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        current_valid_hash='a'*64
        current_request_values=[({'database_request_id':'😀'*180,'request_sha256':current_valid_hash},True),({'database_request_id':'😀'*181,'request_sha256':current_valid_hash},False),({'database_request_id':'db-1','request_sha256':current_valid_hash},True),({'database_request_id':'db-1','request_sha256':'bad'},False),({'database_request_id':'db-1','request_sha256':current_valid_hash,'action':'save'},False)]
        for current_payload_value,current_allowed_value in current_request_values:
            with self.subTest(payload=current_payload_value):
                current_client_socket,current_server_socket=socket.socketpair()
                self.addCleanup(current_client_socket.close)
                with patch('workflow.domains.map_assets.database_client.execute_content_api_request',return_value={'state':'matched'}) as current_http_mock:
                    current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                    current_thread_handle.start()
                    current_client_socket.sendall(('map-database-receipt '+json.dumps(current_payload_value)+'\n').encode())
                    current_response_value=json.loads(current_client_socket.makefile('rb').readline())
                    current_thread_handle.join(timeout=3)
                    self.assertFalse(current_thread_handle.is_alive())
                    self.assertEqual(current_http_mock.call_count,int(current_allowed_value))
                    self.assertIn('state' if current_allowed_value else 'error',current_response_value)
                    if current_allowed_value:self.assertEqual(current_http_mock.call_args.args[0],'GET')
        current_client_socket,current_server_socket=socket.socketpair()
        self.addCleanup(current_client_socket.close)
        current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
        current_thread_handle.start()
        current_client_socket.sendall(('map-database-receipt {"database_request_id":"x","database_request_id":"y","request_sha256":"'+current_valid_hash+'"}\n').encode())
        self.assertIn('error',json.loads(current_client_socket.makefile('rb').readline()))
        current_thread_handle.join(timeout=3)

    def test_map_database_receipt_bridge_bounds_do_not_extend_other_requests(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        current_json_bytes=json.dumps({'database_request_id':'db-1','request_sha256':'a'*64}).encode()
        current_map_prefix=b'map-database-receipt '
        current_valid_bytes=current_map_prefix+current_json_bytes+b' '*(4095-len(current_map_prefix)-len(current_json_bytes))+b'\n'
        current_oversized_bytes=current_valid_bytes[:-1]+b' '+b'\n'
        current_other_bytes=b'capture-map-check '+b' '*1050+b'{}\n'
        for current_request_bytes,current_expected_calls in ((current_valid_bytes,1),(current_oversized_bytes,0),(current_other_bytes,0)):
            with self.subTest(size=len(current_request_bytes),prefix=current_request_bytes[:20]):
                current_client_socket,current_server_socket=socket.socketpair()
                self.addCleanup(current_client_socket.close)
                with patch('workflow.domains.map_assets.database_client.execute_content_api_request',return_value={'state':'matched'}) as current_http_mock:
                    current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                    current_thread_handle.start()
                    current_client_socket.sendall(current_request_bytes)
                    current_response_value=json.loads(current_client_socket.makefile('rb').readline())
                    current_thread_handle.join(timeout=3)
                    self.assertFalse(current_thread_handle.is_alive())
                    self.assertEqual(current_http_mock.call_count,current_expected_calls)
                    self.assertIn('state' if current_expected_calls else 'error',current_response_value)

    def test_reservation_inspection_bridge_is_fixed_and_read_only(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge,reservation_observer
        current_requests=((b'reservation-inspect {"service":"kimodo","job_id":"job-1"}\n',True),(b'reservation-inspect {"service":"kimodo","job_id":"job-1","action":"recover"}\n',False),(b'reservation-inspect {"service":"kimodo","service":"bad","job_id":"job-1"}\n',False),(b'reservation-recover {}\n',False))
        for current_request_bytes,current_allowed_value in current_requests:
            with self.subTest(request=current_request_bytes):
                current_client_socket,current_server_socket=socket.socketpair()
                self.addCleanup(current_client_socket.close)
                with patch.object(reservation_observer,'inspect_generator_reservation_identity',return_value={'executor':'unverified'}) as current_inspect_mock:
                    current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                    current_thread_handle.start()
                    current_client_socket.sendall(current_request_bytes)
                    current_response_record=json.loads(current_client_socket.makefile('rb').readline())
                    current_thread_handle.join(timeout=3)
                    self.assertEqual(current_inspect_mock.call_count,int(current_allowed_value))
                    self.assertIn('executor' if current_allowed_value else 'error',current_response_record)

    def test_passive_kimodo_build_bridge_rejects_extra_commands(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        for current_request_bytes,current_allowed_value in ((b'kimodo-build-status\n',True),(b'kimodo-build-status extra\n',False)):
            with self.subTest(request=current_request_bytes):
                current_client_socket,current_server_socket=socket.socketpair()
                self.addCleanup(current_client_socket.close)
                with patch.object(management_bridge,'read_hermes_kimodo_build_status',return_value={'status':'completed','cache_status':'unverified'}) as current_status_mock:
                    current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                    current_thread_handle.start()
                    current_client_socket.sendall(current_request_bytes)
                    current_response_value=json.loads(current_client_socket.makefile('rb').readline())
                    current_thread_handle.join(timeout=3)
                    self.assertEqual(current_status_mock.call_count,int(current_allowed_value))
                    self.assertIn('status' if current_allowed_value else 'error',current_response_value)

    def test_model_inventory_bridge_only_accepts_fixed_request(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        current_client_socket, current_server_socket = socket.socketpair()
        self.addCleanup(current_client_socket.close)
        with patch.object(management_bridge, 'read_hermes_model_inventory', return_value={'models': []}) as current_inventory_mock:
            current_thread_handle = threading.Thread(target=management_bridge.handle_hermes_observer_connection, args=(current_server_socket,))
            current_thread_handle.start()
            current_client_socket.sendall(b'model-inventory\n')
            current_response_record = json.loads(current_client_socket.makefile('rb').readline())
            current_thread_handle.join(timeout=3)
            self.assertEqual(current_response_record, {'models': []})
            current_inventory_mock.assert_called_once_with()

    def test_service_registration_bridge_rejects_extra_commands(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        for current_request_bytes, current_allowed_value in ((b'service-registration\n', True), (b'service-registration\nrun shell\n', False)):
            with self.subTest(request=current_request_bytes):
                current_client_socket, current_server_socket = socket.socketpair()
                self.addCleanup(current_client_socket.close)
                with patch.object(management_bridge, 'list_management_service_registration', return_value={'services': []}) as current_catalog_mock:
                    current_thread_handle = threading.Thread(target=management_bridge.handle_hermes_observer_connection, args=(current_server_socket,))
                    current_thread_handle.start()
                    current_client_socket.sendall(current_request_bytes)
                    current_response_record = json.loads(current_client_socket.makefile('rb').readline())
                    current_thread_handle.join(timeout=3)
                    self.assertIn('services' if current_allowed_value else 'error', current_response_record)
                    self.assertEqual(current_catalog_mock.call_count, int(current_allowed_value))

    def test_tool_result_capability_includes_call_id_schema(self):
        from workflow.domains.hermes_agent.capabilities import list_hermes_capability_catalog
        catalog = list_hermes_capability_catalog()
        record = next(item for item in catalog['records'] if item['command'] == 'hermes-tool-result')
        self.assertIn('call_id', record['payload_schema']['required'])
        self.assertEqual(record['payload_schema']['properties']['call_id']['pattern'], '^[A-Za-z0-9_-]{1,80}$')

    def test_capability_bridge_returns_same_catalog_and_rejects_extra_commands(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        from workflow.domains.hermes_agent.capabilities import list_hermes_capability_catalog
        current_catalog_value=list_hermes_capability_catalog()
        for current_request_bytes,current_allowed_value in ((b'capabilities\n',True),(b'capabilities\nrun shell\n',False),(b'capabilities extra\n',False)):
            with self.subTest(request=current_request_bytes):
                current_client_socket,current_server_socket=socket.socketpair()
                self.addCleanup(current_client_socket.close)
                current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                current_thread_handle.start()
                current_client_socket.sendall(current_request_bytes)
                current_response_value=json.loads(current_client_socket.makefile('rb').readline())
                current_thread_handle.join(timeout=3)
                self.assertFalse(current_thread_handle.is_alive())
                if current_allowed_value:self.assertEqual(current_response_value,current_catalog_value)
                else:self.assertIn('error',current_response_value)

    def test_translation_evidence_bridge_passes_bounded_data_and_rejects_wrong_fields(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge, translation_operations
        current_source_text='나무'*1800
        current_response_record={'candidates':[{'path':'world/tree.md','heading':'나무','text':'문서 근거','matched_terms':['나무']}],'note':'문서 근거'}
        with patch.object(translation_operations,'search_hermes_translation_evidence',return_value=current_response_record) as current_search_mock:
            for current_request_value,current_expected_success in (({'text':current_source_text},True),({'text':'나무','action':'run'},False)):
                current_client_socket,current_server_socket=socket.socketpair()
                current_thread_value=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                current_thread_value.start()
                with current_client_socket:
                    current_client_socket.sendall(('translation-evidence '+json.dumps(current_request_value,ensure_ascii=False)+'\n').encode('utf-8'))
                    current_actual_value=json.loads(current_client_socket.makefile('rb').readline())
                current_thread_value.join(timeout=5)
                self.assertFalse(current_thread_value.is_alive())
                if current_expected_success:self.assertEqual(current_actual_value,current_response_record)
                else:self.assertIn('error',current_actual_value)
            current_search_mock.assert_called_once_with(current_source_text)

    def test_model_download_status_crosses_observer_socket(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge, management_observer
        current_status_record={'records':[{'model':'org/model','status':'running','bytes':4,'total_bytes':10}],'truncated':False}
        with patch.object(management_observer,'read_hermes_model_download_status',return_value=current_status_record) as current_status_mock:
            current_client_socket,current_server_socket=socket.socketpair()
            current_thread_value=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
            current_thread_value.start()
            with current_client_socket:
                current_client_socket.sendall(b'model-download-status\n')
                current_response_value=json.loads(current_client_socket.makefile('rb').readline())
            current_thread_value.join(timeout=5)
            self.assertEqual(current_response_value,current_status_record)
            current_status_mock.assert_called_once_with()

    def test_writer_index_status_crosses_observer_socket(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge, writer_operations
        current_status_record={'status':'stale','note':'조회 시점'}
        with patch.object(writer_operations,'read_hermes_writer_index_status',return_value=current_status_record) as current_status_mock:
            current_client_socket,current_server_socket=socket.socketpair()
            current_thread_value=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
            current_thread_value.start()
            with current_client_socket:
                current_client_socket.sendall(b'writer-index-status\n')
                current_response_value=json.loads(current_client_socket.makefile('rb').readline())
            current_thread_value.join(timeout=5)
            self.assertEqual(current_response_value,current_status_record)
            current_status_mock.assert_called_once_with()

    def test_translation_evidence_bridge_enforces_request_limit(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge, translation_operations
        current_request_bytes=b'translation-evidence '+b'x'*(management_bridge.HERMES_OBSERVER_MAX_REQUEST-19)+b'\n'
        self.assertGreater(len(current_request_bytes),management_bridge.HERMES_OBSERVER_MAX_REQUEST)
        with patch.object(translation_operations,'search_hermes_translation_evidence') as current_search_mock:
            current_client_socket,current_server_socket=socket.socketpair()
            current_thread_value=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
            current_thread_value.start()
            with current_client_socket:
                current_client_socket.sendall(current_request_bytes)
                current_response_value=json.loads(current_client_socket.makefile('rb').readline())
            current_thread_value.join(timeout=5)
            self.assertIn('error',current_response_value)
            current_search_mock.assert_not_called()

    def test_translation_evidence_bridge_reports_stale_index_without_leaking_errors(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge, translation_operations
        current_error_cases=(('관리 API 오류: 문서 추가·수정·삭제 이후 색인이 오래되었습니다. 학습 갱신이 필요합니다.','작가 색인이 오래되어'),('unexpected private /path','검색 원문과 작가 색인'))
        for current_error_text,current_expected_text in current_error_cases:
            with self.subTest(current_error_text=current_error_text), patch.object(translation_operations,'search_hermes_translation_evidence',side_effect=ValueError(current_error_text)):
                current_client_socket,current_server_socket=socket.socketpair()
                current_thread_value=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                current_thread_value.start()
                with current_client_socket:
                    current_client_socket.sendall(b'translation-evidence {"text":"tree"}\n')
                    current_response_value=json.loads(current_client_socket.makefile('rb').readline())
                current_thread_value.join(timeout=5)
                self.assertIn(current_expected_text,current_response_value['error'])
                self.assertNotIn('/path',current_response_value['error'])

    def test_audio_source_status_from_real_isolated_client(self):
        from workflow.domains.hermes_agent import audio_operations

        job_id = '2026-11-18_00-00-00-12345678'
        with patch.object(audio_operations, 'call_hermes_audio_service',
                          return_value={'id': job_id, 'status': 'queued'}) as service:
            self.check_isolated_source('audio-source-status', 'music-minimax', job_id)
            service.assert_called_once_with('music-minimax', 'status', {'id': job_id})

    def test_video_source_status_from_real_isolated_client(self):
        self.check_isolated_media('video', 'minimax-h3-i2v')

    def test_kimodo_source_status_from_real_isolated_client(self):
        self.check_isolated_media('video', 'kimodo')

    def test_image_source_status_from_real_isolated_client(self):
        self.check_isolated_media('image', 'minimax-h3-image')

    def check_isolated_media(self, kind, service):
        from workflow.domains.hermes_agent import image_source_operations, video_operations

        module, reader = {
            'video': (video_operations, 'read_hermes_video_source_job'),
            'image': (image_source_operations, 'read_hermes_image_source_job'),
        }[kind]
        job_id = '2026-11-18_00-00-00-12345678'
        with patch.object(module, reader, return_value={'status': 'queued', 'result_status': 'not_ready'}) as read:
            self.check_isolated_source(f'{kind}-source-status', service, job_id)
            read.assert_called_once_with(service, job_id)

    def check_isolated_source(self, command, service, job_id):
        import shutil
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge, management_status_client

        bwrap = shutil.which('bwrap')
        if bwrap is None:
            self.skipTest('bubblewrap이 없습니다.')
        with tempfile.TemporaryDirectory() as directory, socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            path = Path(directory) / 'observer.sock'
            listener.bind(str(path))
            listener.listen(1)
            listener.settimeout(10)

            def serve_one():
                try:
                    client, _ = listener.accept()
                except TimeoutError:
                    return
                management_bridge.handle_hermes_observer_connection(client)

            args = [
                bwrap, '--die-with-parent', '--unshare-all', '--clearenv',
                '--ro-bind', '/usr', '/usr', '--ro-bind', '/lib', '/lib', '--ro-bind', '/lib64', '/lib64',
                '--dir', '/control', '--ro-bind', str(path), '/control/management-status.sock',
                '--ro-bind', str(Path(management_status_client.__file__)), '/control/management-status.py',
                '--proc', '/proc', '--dev', '/dev', '--', '/usr/bin/python3', '/control/management-status.py',
                command, json.dumps({'service': service, 'job_id': job_id}),
            ]
            thread = threading.Thread(target=serve_one, daemon=True)
            thread.start()
            try:
                result = subprocess.run(args, capture_output=True, text=True, timeout=15)
            finally:
                thread.join(timeout=11)
            if result.returncode and any(message in result.stderr for message in (
                'No permissions to create new namespace', 'No permissions to create a new namespace'
            )):
                self.skipTest('이 환경은 격리 네임스페이스 실행을 허용하지 않습니다.')
            self.assertFalse(thread.is_alive())
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)['job']['status'], 'queued')

    def test_capability_search_from_real_isolated_client(self):
        import shutil
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge, management_status_client
        current_bwrap_path=shutil.which('bwrap')
        if current_bwrap_path is None:self.skipTest('bubblewrap이 없습니다.')
        with tempfile.TemporaryDirectory() as current_socket_directory, socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as current_listener_socket:
            current_socket_path=Path(current_socket_directory)/'observer.sock'
            current_listener_socket.bind(str(current_socket_path))
            current_listener_socket.listen(1)
            current_listener_socket.settimeout(10)
            def serve_one_connection():
                try:
                    current_client_socket,_=current_listener_socket.accept()
                    management_bridge.handle_hermes_observer_connection(current_client_socket)
                except TimeoutError:
                    pass
            current_server_thread=threading.Thread(target=serve_one_connection,daemon=True)
            current_server_thread.start()
            current_sandbox_arguments=[current_bwrap_path,'--die-with-parent','--unshare-all','--clearenv','--ro-bind','/usr','/usr','--ro-bind','/lib','/lib','--ro-bind','/lib64','/lib64','--dir','/control','--ro-bind',str(current_socket_path),'/control/management-status.sock','--ro-bind',str(Path(management_status_client.__file__)),'/control/management-status.py','--proc','/proc','--dev','/dev','--','/usr/bin/python3','/control/management-status.py','capabilities','{"query":"KIMODO","limit":2}']
            current_sandbox_result=subprocess.run(current_sandbox_arguments,capture_output=True,text=True,timeout=12)
            if current_sandbox_result.returncode and ('Operation not permitted' in current_sandbox_result.stderr or 'Creating new namespace failed' in current_sandbox_result.stderr or any(message in current_sandbox_result.stderr for message in ('No permissions to create new namespace', 'No permissions to create a new namespace'))):self.skipTest('이 환경은 격리 네임스페이스 실행을 허용하지 않습니다.')
            self.assertEqual(current_sandbox_result.returncode,0,current_sandbox_result.stderr)
            current_sandbox_record=json.loads(current_sandbox_result.stdout)
            self.assertEqual(len(current_sandbox_record['records']),2)
            self.assertEqual(current_sandbox_record['next_offset'],2)
            self.assertTrue(all('kimodo' in str(current_record).lower() for current_record in current_sandbox_record['records']))
            current_server_thread.join(timeout=2)
            self.assertFalse(current_server_thread.is_alive())
            current_server_thread=threading.Thread(target=serve_one_connection,daemon=True)
            current_server_thread.start()
            current_sandbox_arguments[-2:]=['capabilities',json.dumps({'query':'animation_version','limit':20})]
            current_sandbox_result=subprocess.run(current_sandbox_arguments,capture_output=True,text=True,timeout=12)
            self.assertEqual(current_sandbox_result.returncode,0,current_sandbox_result.stderr)
            current_sandbox_record=json.loads(current_sandbox_result.stdout)
            self.assertIn('hermes-anchor-history-observe',[current_record['command'] for current_record in current_sandbox_record['records']])
            current_server_thread.join(timeout=2)
            self.assertFalse(current_server_thread.is_alive())
            with patch('workflow.domains.map_assets.database_client.execute_content_api_request',return_value={'state':'matched'}) as current_content_mock:
                current_server_thread=threading.Thread(target=serve_one_connection,daemon=True)
                current_server_thread.start()
                current_sandbox_arguments[-2:]=['map-database-receipt',json.dumps({'database_request_id':'fixture-id','request_sha256':'a'*64})]
                current_sandbox_result=subprocess.run(current_sandbox_arguments,capture_output=True,text=True,timeout=12)
                self.assertEqual(current_sandbox_result.returncode,0,current_sandbox_result.stderr)
                self.assertEqual(json.loads(current_sandbox_result.stdout)['state'],'matched')
                self.assertEqual(current_content_mock.call_args.args[0],'GET')
                current_server_thread.join(timeout=2)
                self.assertFalse(current_server_thread.is_alive())
            with patch('workflow.common.map_asset_sources.load_review_map_menu',return_value=[{'id':'test-map'}]):
                current_server_thread=threading.Thread(target=serve_one_connection,daemon=True)
                current_server_thread.start()
                current_sandbox_arguments[-2:]=['capture-map-check','{"map":"test-map"}']
                current_sandbox_result=subprocess.run(current_sandbox_arguments,capture_output=True,text=True,timeout=12)
                self.assertEqual(current_sandbox_result.returncode,0,current_sandbox_result.stderr)
                self.assertEqual(json.loads(current_sandbox_result.stdout),{'status':'registered','map':'test-map'})
                current_server_thread.join(timeout=2)
                self.assertFalse(current_server_thread.is_alive())
            current_server_thread=threading.Thread(target=serve_one_connection,daemon=True)
            current_server_thread.start()
            current_sandbox_arguments[-2:]=['capture-map-check','{"map":"stonewarm"}']
            current_sandbox_result=subprocess.run(current_sandbox_arguments,capture_output=True,text=True,timeout=15)
            self.assertEqual(current_sandbox_result.returncode,0,current_sandbox_result.stderr)
            self.assertEqual(json.loads(current_sandbox_result.stdout),{'status':'registered','map':'stonewarm'})
            current_server_thread.join(timeout=3)
            self.assertFalse(current_server_thread.is_alive())
            current_server_thread=threading.Thread(target=serve_one_connection,daemon=True)
            current_server_thread.start()
            current_sandbox_arguments[-2:]=['service-registration','{"query":"music","limit":1}']
            current_sandbox_result=subprocess.run(current_sandbox_arguments,capture_output=True,text=True,timeout=12)
            self.assertEqual(current_sandbox_result.returncode,0,current_sandbox_result.stderr)
            current_sandbox_record=json.loads(current_sandbox_result.stdout)
            self.assertEqual(len(current_sandbox_record['services']),1)
            self.assertIsNone(current_sandbox_record['next_offset'])
            self.assertEqual(current_sandbox_record['services'][0]['service'], 'music-minimax')
            current_server_thread.join(timeout=2)
            self.assertFalse(current_server_thread.is_alive())
            from workflow.domains.hermes_agent import reservation_observer
            with patch.object(reservation_observer,'inspect_generator_reservation_identity',return_value={'service':'kimodo','job_id':'job-1','executor':'unverified'}) as current_inspect_mock:
                current_server_thread=threading.Thread(target=serve_one_connection,daemon=True)
                current_server_thread.start()
                current_sandbox_arguments[-2:]=['reservation-inspect','{"service":"kimodo","job_id":"job-1"}']
                current_sandbox_result=subprocess.run(current_sandbox_arguments,capture_output=True,text=True,timeout=12)
                self.assertEqual(current_sandbox_result.returncode,0,current_sandbox_result.stderr)
                self.assertEqual(json.loads(current_sandbox_result.stdout)['executor'],'unverified')
                current_server_thread.join(timeout=2)
                self.assertFalse(current_server_thread.is_alive())
                current_inspect_mock.assert_called_once_with('kimodo','job-1')
            with patch('workflow.domains.hermes_agent.capture_status.read_capture_delegation_status',return_value={'receipt':{'state':'not_found','request_id':'request_123','service':'map-review'},'job':None}) as current_capture_mock:
                current_server_thread=threading.Thread(target=serve_one_connection,daemon=True)
                current_server_thread.start()
                current_sandbox_arguments[-2:]=['capture-status','{"service":"map-review","request_id":"request_123"}']
                current_sandbox_result=subprocess.run(current_sandbox_arguments,capture_output=True,text=True,timeout=12)
                self.assertEqual(current_sandbox_result.returncode,0,current_sandbox_result.stderr)
                self.assertEqual(json.loads(current_sandbox_result.stdout)['receipt']['state'],'not_found')
                current_server_thread.join(timeout=2)
                self.assertFalse(current_server_thread.is_alive())
                self.assertEqual(current_capture_mock.call_count,1)
            with patch('workflow.domains.hermes_agent.writer_operations.read_hermes_writer_search_paths',return_value={'paths':['world/town.md'],'truncated':False}) as current_writer_paths_mock:
                current_server_thread=threading.Thread(target=serve_one_connection,daemon=True)
                current_server_thread.start()
                current_sandbox_arguments[-2:]=['writer-search-paths','{\"request_id\":\"request_123\"}']
                current_sandbox_result=subprocess.run(current_sandbox_arguments,capture_output=True,text=True,timeout=12)
                self.assertEqual(current_sandbox_result.returncode,0,current_sandbox_result.stderr)
                self.assertEqual(json.loads(current_sandbox_result.stdout),{'paths':['world/town.md'],'truncated':False})
                current_server_thread.join(timeout=2)
                self.assertFalse(current_server_thread.is_alive())
                current_writer_paths_mock.assert_called_once_with('request_123')

    def test_custom_writer_queue_crosses_isolated_observer_socket(self):
        import socket
        import threading
        import yaml
        from workflow.common import gpu_job_queue
        from workflow.domains.hermes_agent import management_bridge,management_observer
        with tempfile.TemporaryDirectory() as current_temporary_directory:
            current_root_path=Path(current_temporary_directory)
            current_workflow_root=current_root_path/'workflow'
            current_queue_path=current_workflow_root/'.tmp'/'gpu-queue'
            current_queue_path.mkdir(parents=True)
            current_state_path=current_root_path/'writer-state'
            current_job_path=current_state_path/'jobs'/'20261121-120000-12345678'
            current_job_path.mkdir(parents=True)
            (current_job_path/'status.json').write_text(json.dumps({'status':'queued'}))
            (current_job_path/'gpu-command.json').write_text(json.dumps({'service':'writer-agent'}))
            current_ticket_path=current_queue_path/'ticket.json'
            current_ticket_path.write_text(json.dumps({'pid':os.getpid(),'path':str(current_job_path)}))
            current_config_path=current_root_path/'writer-custom.yaml'
            current_config_path.write_text(yaml.safe_dump({'schema_version':1,'document_root':str(current_root_path/'docs'),'state_root':str(current_state_path),'write_roots':['ideas'],'excluded_roots':[],'protected_paths':[],'catalog_path':None}))
            current_client_socket,current_server_socket=socket.socketpair()
            current_client_socket.settimeout(3)
            try:
                with patch.dict(os.environ,{'SLIME_WRITER_WORKSPACE_CONFIG':str(current_config_path)}),patch.object(gpu_job_queue,'WORKFLOW_ROOT_DIRECTORY',current_workflow_root),patch.object(gpu_job_queue,'GPU_QUEUE_DIRECTORY',current_queue_path),patch('workflow.common.gpu_status.read_gpu_status',return_value={'status':'unavailable'}),patch.object(management_observer,'inspect_hermes_model_status',return_value={}),patch.object(management_observer,'read_hermes_generator_snapshot',return_value={}),patch.object(management_observer,'read_hermes_gpu_reservation_snapshot',return_value={}),patch.object(management_observer,'read_hermes_recent_job_snapshot',return_value={}):
                    current_thread_value=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                    current_thread_value.start()
                    current_client_socket.sendall(b'gpu-queue\n')
                    with current_client_socket.makefile('rb') as current_response_stream:current_result_value=json.loads(current_response_stream.readline())
                    current_thread_value.join(timeout=3)
                self.assertFalse(current_thread_value.is_alive())
                self.assertEqual(current_result_value['queue']['status'],'available')
                self.assertEqual(current_result_value['queue']['jobs'][0]['id'],current_job_path.name)
                self.assertNotIn(str(current_job_path),str(current_result_value))
                self.assertTrue(current_ticket_path.is_file())
            finally:
                current_client_socket.close()

    def test_service_registration_search_pages_and_rejects_bad_input(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        from workflow.domains.hermes_agent.capabilities import search_management_service_registration
        # 음악은 MiniMax 한 건으로 끝난다. 여러 서비스가 있는 이미지 검색으로 페이지 이동을 검사한다.
        music = search_management_service_registration({'query': 'music', 'limit': 1})
        self.assertEqual([entry['service'] for entry in music['services']], ['music-minimax'])
        self.assertIsNone(music['next_offset'])
        current_first_page = search_management_service_registration({'query': 'image', 'limit': 1})
        self.assertEqual(len(current_first_page['services']), 1)
        self.assertEqual(current_first_page['next_offset'], 1)
        current_next_page = search_management_service_registration({
            'query': 'IMAGE', 'limit': 1, 'offset': current_first_page['next_offset'],
        })
        self.assertEqual(len(current_next_page['services']), 1)
        self.assertNotEqual(current_first_page['services'][0]['service'],current_next_page['services'][0]['service'])
        for current_request_bytes,current_expected_key in ((b'service-registration {"query":"music","limit":1}\n','services'),(b'service-registration {"limit":11}\n','error'),(b'service-registration {"query":"a","query":"b"}\n','error')):
            with self.subTest(request=current_request_bytes):
                current_client_socket,current_server_socket=socket.socketpair()
                self.addCleanup(current_client_socket.close)
                current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                current_thread_handle.start()
                current_client_socket.sendall(current_request_bytes)
                current_response_value=json.loads(current_client_socket.makefile('rb').readline())
                current_thread_handle.join(timeout=3)
                self.assertIn(current_expected_key,current_response_value)
                if current_expected_key == 'services':
                    self.assertEqual(current_response_value, music)

    def test_service_registration_all_pages_fit_observer_protocol(self):
        import socket
        import threading
        from workflow.common.management_gateway import MANAGEMENT_SERVICE_COMMANDS
        from workflow.domains.hermes_agent import management_bridge
        current_service_names=[]
        current_page_offset=0
        while current_page_offset is not None:
            current_client_socket,current_server_socket=socket.socketpair()
            current_client_socket.settimeout(3)
            current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
            current_thread_handle.start()
            current_request_bytes=('service-registration '+json.dumps({'limit':10,'offset':current_page_offset})+'\n').encode()
            current_client_socket.sendall(current_request_bytes)
            with current_client_socket.makefile('rb') as current_response_stream:
                current_response_bytes=current_response_stream.readline()
            current_client_socket.close()
            current_thread_handle.join(timeout=3)
            self.assertFalse(current_thread_handle.is_alive())
            self.assertLessEqual(len(current_response_bytes),management_bridge.HERMES_OBSERVER_MAX_RESPONSE+1)
            current_response_record=json.loads(current_response_bytes)
            self.assertNotIn('error',current_response_record)
            self.assertEqual(current_response_record['offset'],current_page_offset)
            current_service_names.extend(record['service'] for record in current_response_record['services'])
            current_next_offset=current_response_record['next_offset']
            if current_next_offset is not None:
                self.assertGreater(current_next_offset,current_page_offset)
            current_page_offset=current_next_offset
        self.assertEqual(len(current_service_names),len(set(current_service_names)))
        self.assertEqual(set(current_service_names), set(MANAGEMENT_SERVICE_COMMANDS))

    def test_service_search_finds_korean_capability_labels(self):
        from workflow.domains.hermes_agent.capabilities import search_management_service_registration
        current_audio_page=search_management_service_registration({'query':'음악','limit':10})
        self.assertTrue({'music-minimax','sfx-dasheng-audiogen'} <= {current_record['service'] for current_record in current_audio_page['services']})
        current_effect_page=search_management_service_registration({'query':'이펙트 신규 등록','limit':10})
        self.assertIn('map-assets',{current_record['service'] for current_record in current_effect_page['services']})
        current_limit_page=search_management_service_registration({'query':'건물 신규 등록','limit':10})
        current_asset_record=next(current_record for current_record in current_limit_page['services'] if current_record['service']=='map-assets')
        self.assertTrue(any(current_item['command']=='building-register' for current_item in current_asset_record['conditional_limitations']))
        current_build_page=search_management_service_registration({'query':'캐시 유효성 확인','limit':10})
        self.assertTrue(any(current_record['service']=='kimodo' for current_record in current_build_page['services']))
        current_unknown_page=search_management_service_registration({'query':'존재하지않는기능','limit':10})
        self.assertEqual(current_unknown_page['services'],[])

    def test_service_search_finds_hermes_links_through_bridge(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        current_client_socket,current_server_socket=socket.socketpair()
        self.addCleanup(current_client_socket.close)
        current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
        current_thread_handle.start()
        current_client_socket.sendall(b'service-registration {\"query\":\"hermes-city-save\",\"limit\":10}\n')
        current_response_record=json.loads(current_client_socket.makefile('rb').readline())
        current_thread_handle.join(timeout=3)
        self.assertFalse(current_thread_handle.is_alive())
        current_records_by_service={record['service']:record for record in current_response_record['services']}
        self.assertIn('hermes-city-save',current_records_by_service['map-assets']['hermes_links'])
        self.assertIn('hermes-city-save',current_records_by_service['hermes-agent']['commands'])
        self.assertIsNone(current_response_record['next_offset'])

    def test_capability_search_pages_and_rejects_invalid_requests(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        from workflow.domains.hermes_agent.capabilities import search_hermes_capability_catalog
        current_first_page=search_hermes_capability_catalog({'query':'KIMODO','limit':2})
        self.assertEqual(len(current_first_page['records']),2)
        self.assertEqual(current_first_page['next_offset'],2)
        current_second_page=search_hermes_capability_catalog({'query':'kimodo','offset':2,'limit':2})
        self.assertFalse({current_record['command'] for current_record in current_first_page['records']} & {current_record['command'] for current_record in current_second_page['records']})
        for current_request_bytes,current_expected_key in ((b'capabilities {"query":"KIMODO","limit":2}\n','records'),(b'capabilities {"limit":21}\n','error'),(b'capabilities {"query":"x","query":"y"}\n','error')):
            with self.subTest(request=current_request_bytes):
                current_client_socket,current_server_socket=socket.socketpair()
                self.addCleanup(current_client_socket.close)
                current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                current_thread_handle.start()
                current_client_socket.sendall(current_request_bytes)
                current_response_value=json.loads(current_client_socket.makefile('rb').readline())
                current_thread_handle.join(timeout=3)
                self.assertIn(current_expected_key,current_response_value)
                if current_expected_key=='records':self.assertEqual(current_response_value,current_first_page)

    def test_model_readiness_bridge_rejects_extra_lines(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        for current_request_bytes, current_allowed_value in ((b'model-readiness minimax-h3-image\n',True),(b'model-readiness minimax-h3-image\nrun shell\n',False)):
            with self.subTest(request=current_request_bytes):
                current_client_socket,current_server_socket = socket.socketpair()
                self.addCleanup(current_client_socket.close)
                with patch.object(management_bridge,'read_hermes_model_readiness',return_value={'ready':True}) as current_readiness_mock:
                    current_thread_handle = threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                    current_thread_handle.start()
                    current_client_socket.sendall(current_request_bytes)
                    current_response_record = json.loads(current_client_socket.makefile('rb').readline())
                    current_thread_handle.join(timeout=3)
                    self.assertIn('ready' if current_allowed_value else 'error',current_response_record)
                    self.assertEqual(current_readiness_mock.call_count,int(current_allowed_value))

    def test_model_readiness_bridge_preserves_partial_download_status(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        current_client_socket,current_server_socket=socket.socketpair()
        self.addCleanup(current_client_socket.close)
        with patch('workflow.common.management_gateway.execute_management_command',side_effect=[{'ready':False,'preparation_status':'running'},OSError('private path')]):
            current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
            current_thread_handle.start()
            current_client_socket.sendall(b'model-readiness sfx-dasheng-audiogen\n')
            current_response_record=json.loads(current_client_socket.makefile('rb').readline())
            current_thread_handle.join(timeout=3)
        self.assertFalse(current_thread_handle.is_alive())
        self.assertEqual(current_response_record['status'],'unavailable')
        self.assertEqual(current_response_record['download'],{'ready':False,'preparation_status':'running'})
        self.assertNotIn('private',str(current_response_record))

    def test_sandbox_capability_client_uses_fixed_request(self):
        from workflow.domains.hermes_agent.management_status_client import read_sandbox_management_status
        with patch('workflow.domains.hermes_agent.management_status_client.socket.socket') as current_socket_factory:
            current_socket_value=current_socket_factory.return_value.__enter__.return_value
            current_socket_value.recv.return_value=b'{"records":[],"unlisted_commands":[]}\n'
            self.assertEqual(read_sandbox_management_status('capabilities')['unlisted_commands'],[])
            current_socket_value.sendall.assert_called_once_with(b'capabilities\n')
        with self.assertRaises(ValueError):read_sandbox_management_status('capabilities','{}\nrun shell')

    def test_sandbox_catalog_client_encodes_korean_search_as_utf8(self):
        from workflow.domains.hermes_agent.management_status_client import read_sandbox_management_status
        with patch('workflow.domains.hermes_agent.management_status_client.socket.socket') as current_socket_factory:
            current_socket_value=current_socket_factory.return_value.__enter__.return_value
            current_socket_value.recv.return_value=b'{"items":[]}\n'
            self.assertEqual(read_sandbox_management_status('billboard-catalog','{"query":"나무"}'),{'items':[]})
            current_socket_value.sendall.assert_called_once_with('billboard-catalog {"query":"나무"}\n'.encode('utf-8'))

    def test_billboard_bridge_rejects_extra_messages_and_duplicate_keys(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        current_test_cases = ((b'billboard-catalog {"query":"tree"}\n',True),(b'billboard-catalog {"query":"a","query":"b"}\n',False),(b'billboard-catalog {}\nrun shell\n',False))
        for current_request_bytes,current_allowed_value in current_test_cases:
            with self.subTest(request=current_request_bytes):
                current_client_socket,current_server_socket=socket.socketpair()
                self.addCleanup(current_client_socket.close)
                with patch.object(management_bridge,'read_hermes_billboard_catalog',return_value={'items':[]}) as current_catalog_mock:
                    current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                    current_thread_handle.start()
                    current_client_socket.sendall(current_request_bytes)
                    current_response_record=json.loads(current_client_socket.makefile('rb').readline())
                    current_thread_handle.join(timeout=3)
                    self.assertIn('items' if current_allowed_value else 'error',current_response_record)
                    self.assertEqual(current_catalog_mock.call_count,int(current_allowed_value))

    def test_effect_bridge_accepts_fixed_queries_only(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge, effect_observer
        current_test_cases=((b'effect-catalog {"query":"fog"}\n','catalog'),(b'effect-detail fog-v1\n','detail'),(b'effect-detail fog-v1\nrun shell\n','error'),(b'effect-catalog {"query":"a","query":"b"}\n','error'))
        for current_request_bytes,current_expected_kind in current_test_cases:
            with self.subTest(request=current_request_bytes):
                current_client_socket,current_server_socket=socket.socketpair()
                self.addCleanup(current_client_socket.close)
                with patch.object(effect_observer,'list_hermes_effect_catalog',return_value={'catalog':True}) as current_catalog_mock, patch.object(effect_observer,'read_hermes_effect_detail',return_value={'detail':True}) as current_detail_mock:
                    current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                    current_thread_handle.start()
                    current_client_socket.sendall(current_request_bytes)
                    current_response_record=json.loads(current_client_socket.makefile('rb').readline())
                    current_thread_handle.join(timeout=3)
                    self.assertIn(current_expected_kind,current_response_record)
                    self.assertEqual(current_catalog_mock.call_count,int(current_expected_kind=='catalog'))
                    self.assertEqual(current_detail_mock.call_count,int(current_expected_kind=='detail'))

    def test_world_map_bridge_only_accepts_fixed_request(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        for current_request_bytes,current_allowed_value in ((b'world-map\n',True),(b'world-map\nrun shell\n',False)):
            with self.subTest(request=current_request_bytes):
                current_client_socket,current_server_socket=socket.socketpair()
                self.addCleanup(current_client_socket.close)
                with patch.object(management_bridge,'read_hermes_world_map_catalog',return_value={'maps':[]}) as current_catalog_mock:
                    current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                    current_thread_handle.start()
                    current_client_socket.sendall(current_request_bytes)
                    current_response_record=json.loads(current_client_socket.makefile('rb').readline())
                    current_thread_handle.join(timeout=3)
                    self.assertIn('maps' if current_allowed_value else 'error',current_response_record)
                    self.assertEqual(current_catalog_mock.call_count,int(current_allowed_value))

    def test_sandbox_world_map_client_sends_selected_map(self):
        from workflow.domains.hermes_agent.management_status_client import read_sandbox_management_status
        with patch('workflow.domains.hermes_agent.management_status_client.socket.socket') as current_socket_factory:
            current_socket_value=current_socket_factory.return_value.__enter__.return_value
            current_socket_value.recv.return_value=b'{"maps":[]}\n'
            self.assertEqual(read_sandbox_management_status('world-map','iseulon'),{'maps':[]})
            current_socket_value.sendall.assert_called_once_with(b'world-map iseulon\n')
        with self.assertRaises(ValueError):
            read_sandbox_management_status('world-map','../outside')

    def test_sandbox_city_map_client_checks_identifier_and_exposes_size_limit(self):
        from workflow.domains.hermes_agent.management_status_client import read_sandbox_management_status
        with patch('workflow.domains.hermes_agent.management_status_client.socket.socket') as current_socket_factory:
            current_socket_value=current_socket_factory.return_value.__enter__.return_value
            current_socket_value.recv.return_value=b'{"map":"stonewarm"}\n'
            self.assertEqual(read_sandbox_management_status('city-map','stonewarm'),{'map':'stonewarm'})
            current_socket_value.sendall.assert_called_once_with(b'city-map stonewarm\n')
            current_socket_value.recv.return_value=(json.dumps({'error':'조회 응답 크기 제한 초과: 원 도구에서 확인하세요.'},ensure_ascii=False)+'\n').encode()
            with self.assertRaisesRegex(ValueError,'크기 제한 초과'):read_sandbox_management_status('city-map','stonewarm')
        with self.assertRaises(ValueError):read_sandbox_management_status('city-map','../outside')

    def test_building_bridge_rejects_duplicate_keys_and_extra_lines(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        for current_request_bytes,current_allowed_value in ((b'building-catalog {"query":"town"}\n',True),(b'building-catalog {"query":"a","query":"b"}\n',False),(b'building-catalog {}\nrun shell\n',False)):
            with self.subTest(request=current_request_bytes):
                current_client_socket,current_server_socket=socket.socketpair()
                self.addCleanup(current_client_socket.close)
                with patch.object(management_bridge,'read_hermes_building_catalog',return_value={'items':[]}) as current_catalog_mock:
                    current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                    current_thread_handle.start()
                    current_client_socket.sendall(current_request_bytes)
                    current_response_record=json.loads(current_client_socket.makefile('rb').readline())
                    current_thread_handle.join(timeout=3)
                    self.assertIn('items' if current_allowed_value else 'error',current_response_record)
                    self.assertEqual(current_catalog_mock.call_count,int(current_allowed_value))

    def test_field_region_bridge_accepts_only_fixed_json(self):
        import socket
        import threading
        from workflow.domains.hermes_agent import management_bridge
        for current_request_bytes,current_allowed_value in ((b'field-region {"map":"sample"}\n',True),(b'field-region {"map":"a","map":"b"}\n',False),(b'field-region {}\nrun shell\n',False)):
            with self.subTest(request=current_request_bytes):
                current_client_socket,current_server_socket=socket.socketpair()
                self.addCleanup(current_client_socket.close)
                with patch('workflow.domains.hermes_agent.field_map_operations.read_hermes_field_region',return_value={'cells':[]}) as current_region_mock:
                    current_thread_handle=threading.Thread(target=management_bridge.handle_hermes_observer_connection,args=(current_server_socket,))
                    current_thread_handle.start()
                    current_client_socket.sendall(current_request_bytes)
                    current_response_value=json.loads(current_client_socket.makefile('rb').readline())
                    current_thread_handle.join(timeout=3)
                    self.assertIn('cells' if current_allowed_value else 'error',current_response_value)
                    self.assertEqual(current_region_mock.call_count,int(current_allowed_value))

    def test_sandbox_field_region_client_uses_fixed_command(self):
        from workflow.domains.hermes_agent.management_status_client import read_sandbox_management_status
        with patch('workflow.domains.hermes_agent.management_status_client.socket.socket') as current_socket_factory:
            current_socket_value=current_socket_factory.return_value.__enter__.return_value
            current_socket_value.recv.return_value=b'{"cells":[]}\n'
            self.assertEqual(read_sandbox_management_status('field-region','{"map":"sample"}'),{'cells':[]})
            current_socket_value.sendall.assert_called_once_with(b'field-region {"map":"sample"}\n')
        with self.assertRaises(ValueError):
            read_sandbox_management_status('field-region','{}\nrun shell')

    def test_sandbox_client_preserves_only_known_error_message(self):
        from workflow.domains.hermes_agent.management_status_client import read_sandbox_management_status
        for current_error_text,current_expected_text in (('건물 목록 조회 실패: 콘텐츠 서비스 연결을 확인하세요.','콘텐츠 서비스 연결'),('/private/path','거절')):
            current_reply_bytes=(json.dumps({'error':current_error_text},ensure_ascii=False)+'\n').encode('utf-8')
            with self.subTest(reply=current_error_text),patch('workflow.domains.hermes_agent.management_status_client.socket.socket') as current_factory:
                current_factory.return_value.__enter__.return_value.recv.return_value=current_reply_bytes
                with self.assertRaisesRegex(ValueError,current_expected_text):
                    read_sandbox_management_status('world-map')

    def test_changed_audit_runner_blocks_independent_verification(self):
        with tempfile.TemporaryDirectory() as hermes_temporary_root:
            hermes_job_path = Path(hermes_temporary_root) / 'job'
            hermes_job_path.mkdir()
            (hermes_job_path / 'request.json').write_text(json.dumps({'prompt':'test', 'verification_modules':['workflow.tests.test_hermes_service']}))
            hermes_runtime_path = Path(hermes_temporary_root) / 'runtime'
            hermes_runtime_path.mkdir()
            (hermes_runtime_path / 'prepared.json').write_text(json.dumps({'server_binary_sha256':'digest', 'runtime_library_paths':[]}))
            hermes_server_mock = Mock()
            hermes_agent_mock = Mock()
            hermes_agent_mock.wait.return_value = 0
            hermes_agent_mock.poll.return_value = 0
            def create_mock_workspace(source_repository_path, snapshot_workspace_path):
                import shutil
                skill = Path('workflow/domains/hermes_agent/skills')
                shutil.copytree(Path(__file__).resolve().parents[2] / skill, snapshot_workspace_path / skill)
                shutil.copytree(Path(__file__).resolve().parents[2] / skill, source_repository_path / skill, dirs_exist_ok=True)
                return {'baseline_commit':'a' * 40}
            hermes_previous_directory = os.getcwd()
            try:
                with patch.object(hermes_worker_module, 'RUNTIME_INSTALL_ROOT', hermes_runtime_path), patch.object(hermes_worker_module, 'wait_hermes_gpu_reservation'), patch.object(hermes_worker_module, 'verify_hermes_model_integrity'), patch.object(hermes_worker_module, 'chat_runtime_mounts'), patch.object(hermes_worker_module, 'calculate_file_digest', return_value='digest'), patch.object(hermes_worker_module, 'resolve_workspace', return_value=hermes_worker_module.WORKFLOW_ROOT_DIRECTORY), patch.object(hermes_worker_module, 'prepare_direct_workspace', side_effect=lambda source, destination, multi: (create_mock_workspace(source, destination), [])), patch.object(hermes_worker_module, 'direct_mounts', return_value=[]), patch.object(hermes_worker_module, 'hash_hermes_verification_controls', side_effect=[{'runner':'before'}, {'runner':'after'}]), patch.object(hermes_worker_module, 'collect_direct_diff', return_value=b'diff'), patch.object(hermes_worker_module.subprocess, 'Popen', side_effect=[hermes_server_mock, hermes_agent_mock]), patch.object(hermes_worker_module, 'wait_worker_model_ready', return_value='offloaded 1/1 layers to GPU'), patch.object(hermes_worker_module.threading.Thread, 'start'), patch.object(hermes_worker_module, 'execute_hermes_independent_verification') as hermes_verify_mock:
                    with self.assertRaisesRegex(RuntimeError, '실행기가 변경'):
                        hermes_worker_module.execute_hermes_gpu_job(hermes_job_path)
                    hermes_verify_mock.assert_not_called()
            finally:
                os.chdir(hermes_previous_directory)
            hermes_server_mock.terminate.assert_called_once()
            hermes_server_mock.wait.assert_called_once_with(timeout=10)
            hermes_result_record = json.loads((hermes_job_path / 'result.json').read_text())
            self.assertEqual(hermes_result_record['verification']['status'], 'failed')
            self.assertIn('실행기가 변경', hermes_result_record['verification']['reason'])
            self.assertIsNone(hermes_result_record['verification']['exit_code'])
            self.assertTrue(hermes_result_record['partial'])
            current_query_text=(hermes_job_path / 'query.txt').read_text(encoding='utf-8')
            self.assertIn('/control/task-guides/',current_query_text)
            self.assertIn('/workspace/workflow/domains/hermes_agent/skills/generator-development/SKILL.md',current_query_text)
            self.assertIn('생성기는 직접 실행하지 말고',current_query_text)

    def test_verification_control_hashes_detect_changes_and_symlinks(self):
        with tempfile.TemporaryDirectory() as hermes_temporary_root:
            hermes_workspace_path = Path(hermes_temporary_root)
            hermes_control_path = hermes_workspace_path / 'workflow/tests'
            hermes_control_path.mkdir(parents=True)
            (hermes_control_path / 'run_management_audit.py').write_text('original')
            (hermes_control_path / 'run_music_regression.py').write_text('original')
            hermes_original_hashes = hermes_worker_module.hash_hermes_verification_controls(hermes_workspace_path)
            (hermes_control_path / 'run_music_regression.py').write_text('changed')
            self.assertNotEqual(hermes_original_hashes, hermes_worker_module.hash_hermes_verification_controls(hermes_workspace_path))
            (hermes_control_path / 'run_music_regression.py').unlink()
            (hermes_control_path / 'run_music_regression.py').symlink_to('/etc/passwd')
            with self.assertRaisesRegex(ValueError, '심볼릭 링크'):
                hermes_worker_module.hash_hermes_verification_controls(hermes_workspace_path)

    def test_verification_failure_marks_agent_output_partial(self):
        with tempfile.TemporaryDirectory() as hermes_temporary_root:
            hermes_job_path = Path(hermes_temporary_root) / 'job'
            hermes_job_path.mkdir()
            hermes_module_values = ['workflow.tests.test_hermes_service']
            (hermes_job_path / 'request.json').write_text(json.dumps({'prompt':'test', 'verification_modules':hermes_module_values}))
            hermes_runtime_path = Path(hermes_temporary_root) / 'runtime'
            hermes_runtime_path.mkdir()
            (hermes_runtime_path / 'prepared.json').write_text(json.dumps({'server_binary_sha256':'digest', 'runtime_library_paths':[]}))
            hermes_server_mock = Mock()
            hermes_agent_mock = Mock()
            hermes_agent_mock.wait.return_value = 0
            hermes_agent_mock.poll.return_value = 0
            hermes_baseline_record = {'baseline_commit':'a' * 40}
            def create_mock_workspace(source_repository_path, snapshot_workspace_path):
                import shutil
                skill = Path('workflow/domains/hermes_agent/skills')
                shutil.copytree(Path(__file__).resolve().parents[2] / skill, snapshot_workspace_path / skill)
                shutil.copytree(Path(__file__).resolve().parents[2] / skill, source_repository_path / skill, dirs_exist_ok=True)
                return hermes_baseline_record
            def fail_mock_verification(*verification_argument_values, **verification_keyword_values):
                hermes_server_mock.terminate.assert_called_once()
                return {'status':'failed', 'modules':hermes_module_values, 'exit_code':1}
            hermes_previous_directory = os.getcwd()
            try:
                with patch.dict(os.environ, {'HERMES_PRIVATE_TEST_VALUE':'must-not-inherit', 'SLIME_HERMES_PROCESS_TOKEN':'a' * 32}), patch.object(hermes_worker_module, 'RUNTIME_INSTALL_ROOT', hermes_runtime_path), patch.object(hermes_worker_module, 'wait_hermes_gpu_reservation'), patch.object(hermes_worker_module, 'verify_hermes_model_integrity'), patch.object(hermes_worker_module, 'chat_runtime_mounts'), patch.object(hermes_worker_module, 'calculate_file_digest', return_value='digest'), patch.object(hermes_worker_module, 'resolve_workspace', return_value=hermes_worker_module.WORKFLOW_ROOT_DIRECTORY), patch.object(hermes_worker_module, 'prepare_direct_workspace', side_effect=lambda source, destination, multi: (create_mock_workspace(source, destination), [])), patch.object(hermes_worker_module, 'direct_mounts', return_value=[]), patch.object(hermes_worker_module, 'hash_hermes_verification_controls', return_value={'runner':'hash'}), patch.object(hermes_worker_module, 'collect_direct_diff', return_value=b'diff'), patch.object(hermes_worker_module.subprocess, 'Popen', side_effect=[hermes_server_mock, hermes_agent_mock]) as hermes_launch_mock, patch.object(hermes_worker_module, 'wait_worker_model_ready', return_value='offloaded 1/1 layers to GPU'), patch.object(hermes_worker_module.threading.Thread, 'start'), patch.object(hermes_worker_module, 'execute_hermes_independent_verification', side_effect=fail_mock_verification):
                    with self.assertRaisesRegex(RuntimeError, '독립 회귀 검증'):
                        hermes_worker_module.execute_hermes_gpu_job(hermes_job_path)
                    self.assertNotIn('HERMES_PRIVATE_TEST_VALUE', hermes_launch_mock.call_args_list[1].kwargs['env'])
                    self.assertNotIn('SLIME_HERMES_PROCESS_TOKEN', hermes_launch_mock.call_args_list[1].kwargs['env'])
            finally:
                os.chdir(hermes_previous_directory)
            hermes_server_mock.terminate.assert_called_once()
            hermes_server_mock.wait.assert_called_once_with(timeout=10)
            hermes_result_record = json.loads((hermes_job_path / 'result.json').read_text())
            self.assertTrue(hermes_result_record['partial'])
            self.assertEqual(hermes_result_record['verification']['status'], 'failed')
            self.assertEqual((hermes_job_path / 'change.diff').read_bytes(), b'diff')

    def test_independent_verifier_reports_failure_and_timeout(self):
        with tempfile.TemporaryDirectory() as hermes_temporary_root:
            hermes_job_path = Path(hermes_temporary_root)
            hermes_module_values = ['workflow.tests.test_hermes_service']
            with patch.dict(os.environ, {'HERMES_PRIVATE_TEST_VALUE':'must-not-inherit'}), patch.object(hermes_worker_module.subprocess, 'run', return_value=Mock(returncode=1)) as hermes_run_mock:
                hermes_result_record = hermes_worker_module.execute_hermes_independent_verification(hermes_job_path, hermes_job_path, hermes_job_path, hermes_module_values)
                self.assertEqual(hermes_result_record['status'], 'failed')
                self.assertEqual(hermes_run_mock.call_args.args[0][-2:], ['--module', hermes_module_values[0]])
                self.assertNotIn('HERMES_PRIVATE_TEST_VALUE', hermes_run_mock.call_args.kwargs['env'])
            with patch.object(hermes_worker_module.subprocess, 'run', side_effect=subprocess.TimeoutExpired('audit', 300)):
                hermes_timeout_record = hermes_worker_module.execute_hermes_independent_verification(hermes_job_path, hermes_job_path, hermes_job_path, hermes_module_values)
                self.assertEqual(hermes_timeout_record['status'], 'timed_out')
                self.assertIn('시간 초과', (hermes_job_path / 'verification.log').read_text())

    def test_worker_requires_matching_gpu_reservation(self):
        with tempfile.TemporaryDirectory() as hermes_temporary_root:
            hermes_job_path = Path(hermes_temporary_root) / 'job'
            hermes_job_path.mkdir()
            hermes_reservation_path = Path(hermes_temporary_root) / 'reservation.json'
            hermes_start_token = Path('/proc/self/stat').read_text().rpartition(') ')[2].split()[19]
            hermes_process_token = 'a' * 32
            hermes_reservation_path.write_text(json.dumps({'path':str(hermes_job_path), 'service':'hermes-agent', 'worker_pgid':os.getpgrp(), 'worker_start_token':hermes_start_token, 'worker_process_token':hermes_process_token}))
            with patch.dict('os.environ', {'SLIME_GPU_RESERVATION_PATH':str(hermes_reservation_path), 'SLIME_HERMES_PROCESS_TOKEN':hermes_process_token}):
                hermes_worker_module.wait_hermes_gpu_reservation(hermes_job_path)
            with patch.dict('os.environ', {}, clear=True), self.assertRaisesRegex(RuntimeError, '예약 없이'):
                hermes_worker_module.wait_hermes_gpu_reservation(hermes_job_path)

    def test_runtime_rejects_modified_or_untracked_source(self):
        with tempfile.TemporaryDirectory() as hermes_temporary_root:
            hermes_runtime_path = Path(hermes_temporary_root)
            subprocess.run(['git', 'init', '-q', str(hermes_runtime_path)], check=True)
            subprocess.run(['git', '-C', str(hermes_runtime_path), 'config', 'user.email', 'test@localhost'], check=True)
            subprocess.run(['git', '-C', str(hermes_runtime_path), 'config', 'user.name', 'Test'], check=True)
            (hermes_runtime_path / 'agent.py').write_text('original')
            (hermes_runtime_path / '.gitignore').write_text('.venv/\n')
            subprocess.run(['git', '-C', str(hermes_runtime_path), 'add', 'agent.py', '.gitignore'], check=True)
            subprocess.run(['git', '-C', str(hermes_runtime_path), 'commit', '-qm', 'initial'], check=True)
            hermes_revision_value = subprocess.check_output(['git', '-C', str(hermes_runtime_path), 'rev-parse', 'HEAD'], text=True).strip()
            (hermes_runtime_path / '.venv/bin').mkdir(parents=True)
            (hermes_runtime_path / '.venv/bin/python').write_text('')
            (hermes_runtime_path / 'prepared-local.json').write_text(json.dumps({'revision':hermes_revision_value, 'release':hermes_runtime_module.HERMES_RUNTIME_RELEASE, 'source':hermes_runtime_module.HERMES_RUNTIME_SOURCE}))
            with patch.object(hermes_runtime_module, 'HERMES_RUNTIME_REVISION', hermes_revision_value):
                hermes_runtime_module.verify_hermes_runtime_integrity(hermes_runtime_path)
                (hermes_runtime_path / 'agent.py').write_text('changed')
                with self.assertRaisesRegex(ValueError, '소스에 수정'):
                    hermes_runtime_module.verify_hermes_runtime_integrity(hermes_runtime_path)
                (hermes_runtime_path / 'agent.py').write_text('original')
                (hermes_runtime_path / 'extra.py').write_text('new')
                with self.assertRaisesRegex(ValueError, '소스에 수정'):
                    hermes_runtime_module.verify_hermes_runtime_integrity(hermes_runtime_path)

    def test_interrupted_model_start_preserves_partial_diff(self):
        with tempfile.TemporaryDirectory() as hermes_temporary_root:
            hermes_job_path = Path(hermes_temporary_root) / 'job'
            hermes_job_path.mkdir()
            (hermes_job_path / 'request.json').write_text('{"prompt":"test"}')
            hermes_runtime_path = Path(hermes_temporary_root) / 'runtime'
            hermes_runtime_path.mkdir()
            (hermes_runtime_path / 'prepared.json').write_text(json.dumps({'server_binary_sha256':'digest', 'runtime_library_paths':[]}))
            hermes_agent_path = Path(hermes_temporary_root) / 'agent'
            (hermes_agent_path / '.venv/bin').mkdir(parents=True)
            (hermes_agent_path / '.venv/bin/python').write_text('')
            hermes_baseline_record = {'baseline_commit':'a' * 40}
            hermes_server_mock = Mock()
            def create_mock_workspace(source_repository_path, snapshot_workspace_path):
                import shutil
                skill = Path('workflow/domains/hermes_agent/skills')
                shutil.copytree(Path(__file__).resolve().parents[2] / skill, snapshot_workspace_path / skill)
                shutil.copytree(Path(__file__).resolve().parents[2] / skill, source_repository_path / skill, dirs_exist_ok=True)
                return hermes_baseline_record
            with patch.object(hermes_worker_module, 'RUNTIME_INSTALL_ROOT', hermes_runtime_path), patch.object(hermes_worker_module, 'wait_hermes_gpu_reservation'), patch.object(hermes_worker_module, 'verify_hermes_model_integrity'), patch.object(hermes_worker_module, 'chat_runtime_mounts'), patch.object(hermes_worker_module, 'calculate_file_digest', return_value='digest'), patch.object(hermes_worker_module, 'resolve_workspace', return_value=hermes_worker_module.WORKFLOW_ROOT_DIRECTORY), patch.object(hermes_worker_module, 'prepare_direct_workspace', side_effect=lambda source, destination, multi: (create_mock_workspace(source, destination), [])), patch.object(hermes_worker_module, 'direct_mounts', return_value=[]), patch.object(hermes_worker_module, 'collect_direct_diff', return_value=b'partial diff'), patch.object(hermes_worker_module.subprocess, 'Popen', return_value=hermes_server_mock), patch.object(hermes_worker_module, 'wait_worker_model_ready', side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    hermes_worker_module.execute_hermes_gpu_job(hermes_job_path)
            self.assertEqual((hermes_job_path / 'change.diff').read_bytes(), b'partial diff')
            hermes_result_record = json.loads((hermes_job_path / 'result.json').read_text())
            self.assertTrue(hermes_result_record['partial'])
            self.assertIsNone(hermes_result_record['agent_exit_code'])
            hermes_server_mock.terminate.assert_called_once()
            hermes_server_mock.wait.assert_called_once()


if __name__ == '__main__':
    unittest.main()
