import unittest
import json
import socket
import threading
from unittest.mock import Mock
from workflow.domains.hermes_agent.writer_direct_bridge import submit_requested_edit, serve_writer_connections


class WriterDirectTests(unittest.TestCase):
    def test_binds_request_to_user_text_and_deterministic_job(self):
        prompt = '작가 AI 직접 접수: overview/srpg-plan.md\n수정 지시: 첫 문단을 명료하게 다듬는다.'
        dispatch = Mock(return_value={'state':'accepted','job_id':'20261130-123456-12345678'})
        first = submit_requested_edit(prompt, 'job-1', dispatch)
        second = submit_requested_edit(prompt, 'job-1', dispatch)
        self.assertEqual(first['request_id'], second['request_id'])
        command, payload = dispatch.call_args.args
        self.assertEqual(command, 'hermes-delegate-writer')
        self.assertEqual(payload['request'], {'mode':'edit','target_path':'overview/srpg-plan.md','prompt':'첫 문단을 명료하게 다듬는다.'})

    def test_refuses_unbound_or_negative_requests(self):
        dispatch = Mock()
        for prompt in ('작가 AI로 문서를 수정해 주세요', '작가 AI로 a/x.md와 b/y.md를 수정해 주세요',
                       '작가 AI로 a/x.md를 수정하지 마세요', 'a/x.md를 수정해 주세요',
                       '작가 AI로 a/x.md를 수정할 수 있나요?', '작가 AI로 /a/x.md 수정해 주세요',
                       '작가 AI의 a/x.md 문서 수정 방법을 설명해 주세요',
                       '작가 AI로 a/x.md를 수정해 주세요. 실제 작업은 실행하지 마세요.',
                       '작가 AI로 a/x.md를 수정해 주세요 라는 문장을 번역해 주세요.',
                       '작가 AI 직접 접수: a/x.md\n수정 지시: 실제 작업은 실행하지 마세요.',
                       '작가 AI 직접 접수: a/x.md\n수정 지시: 접수를 취소해 주세요.',
                       '작가 AI 직접 접수: a/x.md\n수정 지시: do not submit this job.'):
            with self.subTest(prompt=prompt), self.assertRaises(ValueError):
                submit_requested_edit(prompt, 'job-1', dispatch)
        dispatch.assert_not_called()

    def test_preserves_document_constraints_and_content_terms(self):
        for instruction in ('날짜는 변경하지 말고 첫 문단을 명료하게 다듬는다.', '첫 문단의 배경 설명을 명료하게 다듬는다.', '금지 규칙과 취소 절차를 설명한다.'):
            with self.subTest(instruction=instruction):
                dispatch = Mock(return_value={'state':'accepted','job_id':'20261130-123456-12345678'})
                submit_requested_edit('작가 AI 직접 접수: a/x.md\n수정 지시: '+instruction, 'job-1', dispatch)
                self.assertEqual(dispatch.call_args.args[1]['request']['prompt'], instruction)

    def test_report_session_uses_resident_handoff_guard(self):
        from workflow.domains.hermes_agent.worker import writer_session_for_request
        from workflow.domains.hermes_agent.writer_direct_bridge import dispatch_session_writer
        from unittest.mock import patch
        session = 'a'*32
        self.assertEqual(writer_session_for_request({'report_session_id':session}, resident=True), session)
        self.assertEqual(writer_session_for_request({'context':{'session_id':session}}, resident=True), session)
        with self.assertRaises(ValueError):
            writer_session_for_request({}, resident=True)
        store = Mock()
        store.run_without_open_session_handoff.side_effect = lambda session_id, callback: callback()
        dispatch = Mock()
        with patch('workflow.domains.hermes_agent.gpu_handoff_store.GpuHandoffStore', return_value=store), patch('workflow.domains.hermes_agent.resident_queue.find_session_resident', return_value={'id':'resident'}) as find:
            with self.assertRaisesRegex(ValueError, 'GPU 양도'):
                dispatch_session_writer(writer_session_for_request({'report_session_id':session}, resident=True), dispatch, 'hermes-delegate-writer', {})
        find.assert_called_once_with(session)
        dispatch.assert_not_called()

    def test_socket_uses_bound_user_input_and_returns_receipt(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX) as listener:
            address = str(Path(tmp) / 'writer.sock')
            listener.bind(address)
            listener.listen()
            dispatch = Mock(return_value={'state':'accepted','job_id':'20261130-123456-12345678'})
            prompt = '작가 AI 직접 접수: world/test.md\n수정 지시: 첫 문단을 수정한다.'
            thread = threading.Thread(target=serve_writer_connections, args=(listener, prompt, 'job-1', dispatch), daemon=True)
            thread.start()
            with socket.socket(socket.AF_UNIX) as client:
                client.connect(address)
                client.sendall(b'submit\n')
                result = json.loads(client.recv(4096))
            self.assertEqual(result['state'], 'accepted')
            self.assertEqual(dispatch.call_args.args[1]['request']['target_path'], 'world/test.md')

    def test_session_resident_blocks_submission_under_handoff_lock(self):
        from workflow.domains.hermes_agent.writer_direct_bridge import dispatch_session_writer
        from unittest.mock import patch
        dispatch = Mock()
        store = Mock()
        store.run_without_open_session_handoff.side_effect = lambda session, callback: callback()
        with patch('workflow.domains.hermes_agent.gpu_handoff_store.GpuHandoffStore', return_value=store), patch('workflow.domains.hermes_agent.resident_queue.find_session_resident', return_value={'id':'resident'}):
            with self.assertRaisesRegex(ValueError, 'GPU 양도'):
                dispatch_session_writer('a'*32, dispatch, 'hermes-delegate-writer', {})
        dispatch.assert_not_called()
