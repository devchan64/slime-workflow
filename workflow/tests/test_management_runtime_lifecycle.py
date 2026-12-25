"""백그라운드 작업을 시작하지 않고 런타임의 초기화 실패와 종료 순서를 검증한다."""
import unittest
from unittest.mock import Mock, patch

from workflow.common import management_runtime as runtime
from workflow.common.management_gateway import MANAGEMENT_SERVICE_ROUTES


class RuntimeLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.cleanup_event_log = []
        self.mock_document_service = Mock()
        self.mock_document_service.close_writer_worker.side_effect = lambda: self.cleanup_event_log.append('writer')
        self.mock_hermes_service = Mock()
        self.mock_dispatcher_stop = self.mock_hermes_service.start_chat_queue_dispatcher.return_value
        self.mock_dispatcher_stop.set.side_effect = lambda: self.cleanup_event_log.append('stop')
        self.mock_hermes_service.chat_queue_wakeup.set.side_effect = lambda: self.cleanup_event_log.append('wake')
        self.enterContext(patch(
            'workflow.domains.hermes_agent.documents.management.HermesDocumentManager',
            return_value=self.mock_document_service,
        ))
        self.enterContext(patch(
            'workflow.domains.hermes_agent.service.HermesServiceManager', return_value=self.mock_hermes_service,
        ))
        self.mock_scheduler_start = self.enterContext(patch(
            'workflow.domains.hermes_agent.gpu_handoff_scheduler.start_gpu_handoff_scheduler',
        ))
        self.mock_scheduler_start.return_value.set.side_effect = lambda: self.cleanup_event_log.append('scheduler')
        self.mock_generation_bindings = self.enterContext(patch.object(
            runtime, '_bind_generation_services', return_value={name: Mock() for name in MANAGEMENT_SERVICE_ROUTES},
        ))
        self.enterContext(patch.object(runtime, '_bind_runtime_services'))

    def test_early_failure_closes_only_document_worker(self):
        self.mock_generation_bindings.side_effect = ValueError('초기화 실패')
        with self.assertRaisesRegex(ValueError, '초기화 실패'):
            runtime.create_management_runtime()
        self.mock_hermes_service.start_chat_queue_dispatcher.assert_not_called()
        self.mock_scheduler_start.assert_not_called()
        self.assertEqual(self.cleanup_event_log, ['writer'])

    def test_scheduler_failure_stops_and_wakes_dispatcher(self):
        self.mock_scheduler_start.side_effect = RuntimeError('스케줄러 실패')
        with self.assertRaisesRegex(RuntimeError, '스케줄러 실패'):
            runtime.create_management_runtime()
        self.assertEqual(self.cleanup_event_log, ['stop', 'wake', 'writer'])

    def test_cleanup_continues_after_wakeup_failure_and_runs_once(self):
        current_runtime_manager = runtime.create_management_runtime()
        self.mock_hermes_service.chat_queue_wakeup.set.side_effect = RuntimeError('깨우기 실패')
        with self.assertRaisesRegex(RuntimeError, '깨우기 실패'):
            current_runtime_manager.close_runtime_services()
        current_runtime_manager.close_runtime_services()
        self.assertEqual(self.cleanup_event_log, ['stop', 'scheduler', 'writer'])

    def test_history_handler_preempts_commands_and_service_handlers(self):
        current_runtime_manager = runtime.create_management_runtime()
        self.addCleanup(current_runtime_manager.close_runtime_services)
        current_http_handler = Mock(command='POST', path='/management/history-summaries')
        with patch.object(runtime, 'handle_record_folder_request', return_value=False), \
                patch.object(runtime, 'handle_history_summaries_request', return_value=True), \
                patch.object(runtime, 'handle_history_tag_request') as tag_request_handler, \
                patch.object(current_runtime_manager.management_command_gateway, 'handle') as command_request_handler:
            self.assertTrue(current_runtime_manager.dispatch_runtime_request(current_http_handler))
        tag_request_handler.assert_not_called()
        command_request_handler.assert_not_called()
        self.mock_document_service.handle_writer_request.assert_not_called()
