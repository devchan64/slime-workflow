"""상주 대화 실행기의 프로세스와 취소 계약을 GPU 없이 검증한다."""
import fcntl
import json
import multiprocessing
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock, patch

from workflow.domains.hermes_agent import resident_chat_executor
from workflow.domains.hermes_agent.resident_chat_executor import execute_resident_chat, observe_resident_chat_status


def run_executor(workspace, job):
    with patch('workflow.domains.hermes_agent.resident_chat_executor.ROOT', Path(workspace)):
        execute_resident_chat(job, 'resident_123', 'a'*32)


class ResidentChatLaunchTests(unittest.TestCase):
    def setUp(self):
        from workflow.domains.hermes_agent import resident_chat_executor

        self.chat_executor_module = resident_chat_executor
        self.worker_job_directory = Path(self.enterContext(TemporaryDirectory()))
        self.worker_log_stream = self.enterContext((self.worker_job_directory / 'worker.log').open('a'))
        self.start_chat_process = self.enterContext(patch.object(resident_chat_executor.subprocess, 'Popen'))

    def launch_chat_process(self, chat_resident_id):
        return self.chat_executor_module.launch_resident_chat(
            self.worker_job_directory, chat_resident_id, 'session', log=self.worker_log_stream,
        )

    def read_job_record(self, record_file_name):
        return json.loads((self.worker_job_directory / record_file_name).read_text(encoding='utf-8'))

    def test_command_and_queue_status_are_visible_before_launch(self):
        def check_launch_records(executor_command_arguments, **process_launch_options):
            self.assertEqual(self.read_job_record('gpu-command.json'), {
                'command': executor_command_arguments, 'service': 'hermes-agent',
            })
            self.assertEqual(executor_command_arguments[-3:], [str(self.worker_job_directory), 'openai', 'session'])
            self.assertEqual(self.read_job_record('status.json'), {'status': 'queued', 'message': 'OpenAI 대화 실행 준비'})
            self.assertIs(process_launch_options['stdout'], self.worker_log_stream)
            self.assertTrue(process_launch_options['start_new_session'])
            return self.start_chat_process.return_value

        self.start_chat_process.side_effect = check_launch_records
        self.assertIs(self.launch_chat_process('openai'), self.start_chat_process.return_value)

    def test_process_failure_replaces_queue_status_and_preserves_command(self):
        self.start_chat_process.side_effect = OSError('launch failed')
        with self.assertRaisesRegex(OSError, 'launch failed'):
            self.launch_chat_process('resident')
        self.assertEqual(self.read_job_record('status.json'), {'status': 'failed', 'error': 'launch failed'})
        self.assertEqual(self.read_job_record('gpu-command.json')['command'][-2:], ['resident', 'session'])

    def test_queue_record_failure_prevents_process_launch(self):
        (self.worker_job_directory / 'status.json').mkdir()
        with self.assertRaises(OSError):
            self.launch_chat_process('resident')
        self.start_chat_process.assert_not_called()
        self.assertEqual(self.read_job_record('gpu-command.json')['service'], 'hermes-agent')


class ResidentChatChildTests(unittest.TestCase):
    def setUp(self):
        from workflow.domains.hermes_agent import resident_chat_child

        self.run_chat_child = resident_chat_child.main
        self.enterContext(patch.object(resident_chat_child.signal, 'signal'))
        self.parent_exit_watch = self.enterContext(patch.object(resident_chat_child.ctypes, 'CDLL')).return_value.prctl
        self.parent_exit_watch.return_value = 0
        self.read_parent_pid = self.enterContext(patch.object(resident_chat_child.os, 'getppid', return_value=42))
        self.execute_resident_job = self.enterContext(patch.object(resident_chat_child, 'execute_resident_hermes_job'))

    def run_with_gate(self, parent_gate_message):
        gate_read_descriptor, gate_write_descriptor = os.pipe()
        with os.fdopen(gate_write_descriptor, 'wb') as parent_gate_stream:
            parent_gate_stream.write(parent_gate_message)
        self.run_chat_child('job', 'resident', 'session', 42, gate_read_descriptor)

    def test_valid_signal_checks_parent_twice_before_execution(self):
        self.run_with_gate(b'1')
        self.assertEqual(self.read_parent_pid.call_count, 2)
        self.execute_resident_job.assert_called_once_with('job', 'resident', 'session')

    def test_parent_change_after_signal_blocks_execution(self):
        self.read_parent_pid.side_effect = [42, 43]
        with self.assertRaises(RuntimeError):
            self.run_with_gate(b'1')
        self.execute_resident_job.assert_not_called()

    def test_closed_or_invalid_gate_blocks_execution(self):
        for parent_gate_message in (b'', b'0'):
            with self.subTest(message=parent_gate_message), self.assertRaises(RuntimeError):
                self.run_with_gate(parent_gate_message)
        self.execute_resident_job.assert_not_called()

    def test_watch_failure_stops_before_parent_check(self):
        self.parent_exit_watch.return_value = -1
        with self.assertRaises(OSError):
            self.run_chat_child('job', 'resident', 'session', 42, -1)
        self.read_parent_pid.assert_not_called()
        self.execute_resident_job.assert_not_called()


class ResidentChildStartupTests(unittest.TestCase):
    def setUp(self):
        self.worker_job_directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(resident_chat_executor.signal, 'signal'))
        self.spawn_chat_child = self.enterContext(patch.object(resident_chat_executor.subprocess, 'Popen'))
        self.open_process_descriptor = self.enterContext(patch.object(os, 'pidfd_open'))
        self.stop_child_group = self.enterContext(patch.object(resident_chat_executor, 'stop_hermes_worker_process_group'))
        self.send_process_signal = self.enterContext(patch.object(resident_chat_executor.signal, 'pidfd_send_signal'))
        self.chat_child_process = self.spawn_chat_child.return_value
        self.chat_child_process.poll.return_value = None

    def test_descriptor_failure_kills_unreleased_child_and_records_failure(self):
        self.open_process_descriptor.side_effect = OSError('pidfd unavailable')
        with self.assertRaisesRegex(OSError, 'pidfd unavailable'):
            execute_resident_chat(self.worker_job_directory, 'resident', 'session')
        self.chat_child_process.kill.assert_called_once_with()
        self.chat_child_process.wait.assert_called_once_with()
        self.stop_child_group.assert_not_called()
        worker_status_path = self.worker_job_directory / 'status.json'
        self.assertEqual(json.loads(worker_status_path.read_text()), {'status': 'failed', 'error': 'pidfd unavailable'})

    def test_group_cleanup_failure_still_closes_process_descriptor(self):
        child_process_descriptor = os.open(os.devnull, os.O_RDONLY)
        self.stop_child_group.side_effect = PermissionError
        with self.assertRaises(PermissionError):
            resident_chat_executor._release_chat_child(self.chat_child_process, child_process_descriptor)
        with self.assertRaises(OSError):
            os.fstat(child_process_descriptor)

    def test_group_check_failure_closes_gate_without_start_signal(self):
        self.open_process_descriptor.return_value = os.open(os.devnull, os.O_RDONLY)
        self.send_process_signal.side_effect = PermissionError
        with patch.object(os, 'write') as write_start_signal, self.assertRaises(PermissionError):
            execute_resident_chat(self.worker_job_directory, 'resident', 'session')
        write_start_signal.assert_not_called()
        self.stop_child_group.assert_called_once_with(self.chat_child_process.pid, self.open_process_descriptor.return_value)
        self.chat_child_process.wait.assert_called_once_with()
        with self.assertRaises(OSError):
            os.fstat(self.open_process_descriptor.return_value)


class ResidentChatCompletionTests(unittest.TestCase):
    def setUp(self):
        self.worker_job_directory = Path(self.enterContext(TemporaryDirectory()))
        self.cancel_request_path = self.worker_job_directory / 'cancel.request'
        self.chat_child_process = Mock()
        self.chat_child_process.poll.return_value = None
        self.send_child_signal = self.enterContext(patch.object(resident_chat_executor.signal, 'pidfd_send_signal'))

    def test_cancel_timeout_returns_control_for_group_cleanup(self):
        self.cancel_request_path.touch()
        self.chat_child_process.wait.side_effect = resident_chat_executor.subprocess.TimeoutExpired('child', 30)
        self.assertTrue(resident_chat_executor._wait_for_chat_child(self.chat_child_process, 42, self.cancel_request_path))
        self.send_child_signal.assert_called_once_with(
            42, resident_chat_executor.signal.SIGTERM, None, resident_chat_executor.HERMES_PIDFD_GROUP_FLAG,
        )
        self.chat_child_process.wait.assert_called_once_with(timeout=30)

    def test_child_exit_before_signal_preserves_cancellation(self):
        self.cancel_request_path.touch()
        self.send_child_signal.side_effect = ProcessLookupError
        self.assertTrue(resident_chat_executor._wait_for_chat_child(self.chat_child_process, 42, self.cancel_request_path))
        self.chat_child_process.wait.assert_called_once_with(timeout=30)

    def test_cancellation_overrides_success_and_failure_has_no_completion_time(self):
        for child_exit_code, cancellation_requested, expected_status_value in (
            (0, True, 'cancelled'), (7, False, 'failed'),
        ):
            with self.subTest(status=expected_status_value):
                executor_exit_code = resident_chat_executor._record_chat_completion(
                    self.worker_job_directory, child_exit_code, cancellation_requested=cancellation_requested,
                )
                self.assertEqual(executor_exit_code, 1)
                worker_status_path = self.worker_job_directory / 'status.json'
                self.assertEqual(json.loads(worker_status_path.read_text()), {
                    'status': expected_status_value, 'exit_code': child_exit_code,
                })


class ResidentExecutorLockTests(unittest.TestCase):
    def setUp(self):
        self.worker_job_directory = Path(self.enterContext(TemporaryDirectory()))
        self.executor_lock_path = self.worker_job_directory / 'execution.lock'
        self.executor_identity_path = self.worker_job_directory / 'resident-executor.json'
        self.launch_chat_child = self.enterContext(patch('workflow.domains.hermes_agent.resident_chat_executor.subprocess.Popen'))

    def test_competing_executor_preserves_owner_record(self):
        self.executor_identity_path.write_bytes(b'owner')
        with self.executor_lock_path.open('a') as executor_lock_stream:
            fcntl.flock(executor_lock_stream, fcntl.LOCK_EX)
            with self.assertRaises(BlockingIOError):
                execute_resident_chat(self.worker_job_directory, 'resident', 'session')
        self.assertEqual(self.executor_identity_path.read_bytes(), b'owner')
        self.launch_chat_child.assert_not_called()

    def test_linked_lock_rejected_before_identity_write(self):
        self.executor_lock_path.symlink_to(self.worker_job_directory / 'other')
        with self.assertRaisesRegex(ValueError, '잠금 경로'):
            execute_resident_chat(self.worker_job_directory, 'resident', 'session')
        self.assertFalse(self.executor_identity_path.exists())
        self.launch_chat_child.assert_not_called()

    def test_cancelled_job_records_verifiable_identity_and_releases_lock(self):
        (self.worker_job_directory / 'cancel.request').touch()
        with patch('workflow.domains.hermes_agent.resident_chat_executor.signal.signal'):
            execute_resident_chat(self.worker_job_directory, 'resident', 'session')
        with self.executor_lock_path.open('a') as executor_lock_stream:
            fcntl.flock(executor_lock_stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        running_job_status = {'status': 'running'}
        self.assertEqual(observe_resident_chat_status(self.worker_job_directory, running_job_status), running_job_status)
        self.launch_chat_child.assert_not_called()


class ResidentChatStatusTests(unittest.TestCase):
    def setUp(self):
        self.worker_job_directory = Path(self.enterContext(TemporaryDirectory()))
        self.executor_identity_path = self.worker_job_directory / 'resident-executor.json'

    def test_missing_or_invalid_identity_does_not_change_saved_status(self):
        for identity_file_contents in (None, '{', '{}'):
            with self.subTest(contents=identity_file_contents):
                if identity_file_contents is not None:
                    self.executor_identity_path.write_text(identity_file_contents, encoding='utf-8')
                saved_worker_status = {'status': 'queued', 'message': 'waiting'}
                observed_worker_status = observe_resident_chat_status(self.worker_job_directory, saved_worker_status)
                self.assertEqual(observed_worker_status['status'], 'unknown')
                self.assertIn('자동으로 재접수하지 않습니다', observed_worker_status['message'])
                self.assertEqual(saved_worker_status, {'status': 'queued', 'message': 'waiting'})
                self.assertFalse((self.worker_job_directory / 'status.json').exists())

    def test_pid_without_start_time_does_not_confirm_running_state(self):
        self.executor_identity_path.write_text(json.dumps({'pid': os.getpid()}), encoding='utf-8')
        observed_worker_status = observe_resident_chat_status(self.worker_job_directory, {'status': 'running'})
        self.assertEqual(observed_worker_status['status'], 'unknown')

    def test_inactive_status_skips_identity_lookup(self):
        with patch('workflow.domains.hermes_agent.delegation_store.read_bounded_delegation_record') as read_executor_record:
            for saved_worker_status in (None, {}, {'status': 'cancelled'}, {'status': 'failed'}, {'status': 'completed'}):
                self.assertIs(observe_resident_chat_status(self.worker_job_directory, saved_worker_status), saved_worker_status)
            read_executor_record.assert_not_called()


class ResidentChatExecutorTests(unittest.TestCase):
    def test_real_child_is_gated_and_completion_is_recorded(self):
        with TemporaryDirectory() as root:
            workspace = Path(root)
            child = workspace / 'workflow/domains/hermes_agent/resident_chat_child.py'
            child.parent.mkdir(parents=True)
            child.write_text('import os,sys\nassert os.read(int(sys.argv[5]),1)==b"1"\n')
            job = workspace / 'job'; job.mkdir()
            with patch('workflow.domains.hermes_agent.resident_chat_executor.ROOT', workspace):
                self.assertEqual(execute_resident_chat(job, 'resident_123', 'a'*32), 0)
            current_job_status = json.loads((job / 'status.json').read_text())
            self.assertEqual(current_job_status['status'], 'completed')
            self.assertTrue(current_job_status['completed_at'].endswith('+00:00'))

    def test_preexisting_cancel_never_starts_child(self):
        with TemporaryDirectory() as root:
            job = Path(root)
            (job / 'cancel.request').touch()
            with patch('workflow.domains.hermes_agent.resident_chat_executor.subprocess.Popen') as launch:
                self.assertEqual(execute_resident_chat(job, 'resident_123', 'a'*32), 0)
                launch.assert_not_called()
            self.assertEqual(json.loads((job / 'status.json').read_text())['status'], 'cancelled')

    def test_cancel_stops_real_child_before_marking_cancelled(self):
        with TemporaryDirectory() as root:
            workspace = Path(root)
            child = workspace / 'workflow/domains/hermes_agent/resident_chat_child.py'
            child.parent.mkdir(parents=True)
            child.write_text('import os,sys,time\nassert os.read(int(sys.argv[5]),1)==b"1"\nopen(os.path.join(sys.argv[1],"started"),"w").close()\ntime.sleep(60)\n')
            job = workspace / 'job'; job.mkdir()
            process = multiprocessing.Process(target=run_executor, args=(root, str(job)))
            process.start()
            try:
                deadline = time.monotonic() + 5
                while not (job / 'started').exists() and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue((job / 'started').exists())
                (job / 'cancel.request').touch()
                process.join(5)
                self.assertEqual(process.exitcode, 0)
                self.assertEqual(json.loads((job / 'status.json').read_text())['status'], 'cancelled')
            finally:
                if process.is_alive():
                    process.terminate(); process.join(5)

    def test_service_reuses_same_session_resident_without_new_gpu_job(self):
        from workflow.domains.hermes_agent.service import HermesServiceManager
        with TemporaryDirectory() as root:
            manager = HermesServiceManager(root)
            context = {'session_id':'a'*32}
            with patch('workflow.domains.hermes_agent.service.validate_hermes_runtime_ready'), \
                 patch('workflow.domains.hermes_agent.resident_queue.find_session_resident', return_value='resident_123'), \
                 patch('workflow.domains.hermes_agent.resident_chat_executor.launch_resident_chat') as resident_launch, \
                 patch('workflow.domains.hermes_agent.service.launch_gpu_process') as gpu_launch:
                result = manager.submit_hermes_job_locked({'request_id':'request_123','prompt':'코드 수정'}, context=context, model_profile='qwen3.8-27b')
                job = Path(root) / result['id']
                self.assertEqual(json.loads((job / 'request.json').read_text())['resident_id'], 'resident_123')
                resident_launch.assert_called_once()
                gpu_launch.assert_not_called()
                with self.assertRaisesRegex(ValueError, '상주 모델'):
                    manager.submit_hermes_job_locked({'request_id':'request_456','prompt':'안녕'}, context=context, model_profile='qwen3.5-4b')

    def test_stale_executor_is_reported_unknown_without_resubmitting(self):
        from workflow.common.generation_records import write_record_atomically
        with TemporaryDirectory() as root:
            path = Path(root) / 'resident-executor.json'
            stat_fields = Path('/proc/self/stat').read_text().rpartition(') ')[2].split()
            identity = {'pid':os.getpid(),'pid_start_token':stat_fields[19],
                        'boot_id':Path('/proc/sys/kernel/random/boot_id').read_text().strip()}
            write_record_atomically(path, identity)
            self.assertEqual(observe_resident_chat_status(root, {'status':'running'})['status'], 'running')
            identity['pid_start_token'] = '0'
            write_record_atomically(path, identity)
            self.assertEqual(observe_resident_chat_status(root, {'status':'running'})['status'], 'unknown')
            self.assertEqual(observe_resident_chat_status(root, {'status':'completed'})['status'], 'completed')


if __name__ == '__main__':
    unittest.main()
