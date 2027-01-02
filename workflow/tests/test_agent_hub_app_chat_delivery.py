import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow.domains.agent_hub import app_chat
from workflow.domains.agent_hub.app_chat import app_turn


SESSION = '81d30db3-de53-4afb-b5ac-029598ae6bba'
REQUEST = 'f972894b-b5e8-4daf-bc85-9ead83cd0ee8'


class DesktopDaemonDiscoveryTest(unittest.TestCase):
    def setUp(self):
        temporary_home_path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, 'home', return_value=temporary_home_path))
        self.current_project_root = temporary_home_path / 'workspace'
        project_config_root = temporary_home_path / '.gemini/config/projects'
        project_config_root.mkdir(parents=True)
        self.daemon_config_root = temporary_home_path / '.gemini/antigravity/daemon'
        self.daemon_config_root.mkdir(parents=True)
        project_resource_config = {'resources': [{'folderUri': self.current_project_root.as_uri()}]}
        (project_config_root / 'sample.json').write_text(json.dumps({
            'id': 'sample', 'projectResources': project_resource_config,
        }))
        self.check_process_exists = self.enterContext(patch.object(app_chat.os, 'kill'))
        self.open_desktop_connection = self.enterContext(patch.object(app_chat.http.client, 'HTTPConnection'))
        self.open_desktop_connection.return_value.getresponse.return_value.status = 200
        self.open_desktop_connection.return_value.getresponse.return_value.read.return_value = b'{}'

    def write_daemon_descriptor(self, process_identifier_number, listening_port_number):
        daemon_file_path = self.daemon_config_root / f'hub_{listening_port_number}.json'
        daemon_file_path.write_text(json.dumps({
            'pid': process_identifier_number, 'httpPort': listening_port_number, 'csrfToken': 'sample',
        }))
        daemon_file_path.chmod(0o600)
        return daemon_file_path

    def test_one_active_daemon_among_three_stale_files(self):
        def check_daemon_process(process_identifier_number, probe_signal_number):
            self.assertEqual(probe_signal_number, 0)
            if process_identifier_number != 102:
                raise ProcessLookupError

        self.check_process_exists.side_effect = check_daemon_process
        for sample_process_number in range(101, 105):
            self.write_daemon_descriptor(sample_process_number, 40000 + sample_process_number)
        self.assertEqual(app_chat.list_app_chats(self.current_project_root, '')['project_id'], 'sample')
        self.open_desktop_connection.assert_called_once_with('127.0.0.1', 40102, timeout=30)
        self.assertEqual(len(list(self.daemon_config_root.glob('hub_*.json'))), 4)

    def test_stale_only_cannot_receive_a_new_conversation(self):
        self.write_daemon_descriptor(101, 40101)
        self.check_process_exists.side_effect = ProcessLookupError
        with self.assertRaisesRegex(ValueError, '실행 중인 .*없습니다'):
            app_chat.create_app_chat(self.current_project_root, '검수', '검수 대화')
        self.open_desktop_connection.assert_not_called()

    def test_two_running_daemons_never_receive_a_message(self):
        self.write_daemon_descriptor(101, 40101)
        self.write_daemon_descriptor(102, 40102)
        with self.assertRaisesRegex(ValueError, '여러 개'):
            app_turn(self.current_project_root, SESSION, REQUEST, '검수')
        self.open_desktop_connection.assert_not_called()

    def test_untrusted_descriptor_is_not_used(self):
        self.write_daemon_descriptor(101, 40101).chmod(0o644)
        with self.assertRaisesRegex(ValueError, '권한 오류'):
            app_chat.list_app_chats(self.current_project_root, '')
        self.check_process_exists.assert_not_called()
        self.open_desktop_connection.assert_not_called()

    def test_invalid_process_id_does_not_probe_a_process_group(self):
        for invalid_process_id in (None, True, 0, -1, 2**31):
            with self.subTest(pid=invalid_process_id):
                self.write_daemon_descriptor(invalid_process_id, 40101)
                with self.assertRaisesRegex(ValueError, '프로세스 ID 오류'):
                    app_chat.list_app_chats(self.current_project_root, '')
        self.check_process_exists.assert_not_called()
        self.open_desktop_connection.assert_not_called()

    def test_inaccessible_process_is_not_assumed_to_have_stopped(self):
        self.write_daemon_descriptor(101, 40101)
        self.write_daemon_descriptor(102, 40102)
        self.check_process_exists.side_effect = [None, PermissionError()]
        with self.assertRaises(PermissionError):
            app_chat.list_app_chats(self.current_project_root, '')
        self.open_desktop_connection.assert_not_called()


class AppChatDeliveryTest(unittest.TestCase):
    def test_message_includes_configured_plan_model(self):
        calls = []
        def call(method, payload, service=None):
            calls.append((method, payload))
            return {'conversations': [{'id': SESSION}]} if method == 'ListConversations' else {}
        with patch('workflow.domains.agent_hub.app_chat._desktop', return_value=(call, {})), patch.dict('os.environ', {'SLIME_ANTIGRAVITY_PLAN_MODEL': 'MODEL_PLACEHOLDER_M532'}):
            result = app_turn(Path('/tmp'), SESSION, REQUEST, '검수')
        self.assertEqual(calls[-1][1]['cascadeConfig']['plannerConfig']['planModel'], 'MODEL_PLACEHOLDER_M532')
        self.assertTrue(calls[-1][1]['propagateError'])
        self.assertEqual(result['delivery'], 'unconfirmed')

    def test_transport_error_is_not_reported_as_pending(self):
        def call(method, payload, service=None):
            return {'conversations': [{'id': SESSION}]} if method == 'ListConversations' else {'error': 'rejected'}
        with patch('workflow.domains.agent_hub.app_chat._desktop', return_value=(call, {})):
            with self.assertRaisesRegex(ValueError, 'rejected'):
                app_turn(Path('/tmp'), SESSION, REQUEST, '검수')

    def test_recorded_request_and_reply_are_distinct_from_unconfirmed_delivery(self):
        def call(method, payload, service=None):
            return {'conversations': [{'id': SESSION}]} if method == 'ListConversations' else {}

        with tempfile.TemporaryDirectory() as directory, patch('workflow.domains.agent_hub.app_chat._desktop', return_value=(call, {})), patch('workflow.domains.agent_hub.app_chat.Path.home', return_value=Path(directory)):
            path = Path(directory) / '.gemini/antigravity/brain' / SESSION / '.system_generated/logs/transcript.jsonl'
            path.parent.mkdir(parents=True)
            path.write_text('')
            self.assertEqual(app_turn(Path(directory), SESSION, REQUEST)['delivery'], 'unconfirmed')
            request = {'type': 'USER_INPUT', 'content': f'<USER_REQUEST>\n[Agent Hub {REQUEST}]\n검수'}
            path.write_text(json.dumps(request) + '\n')
            self.assertEqual(app_turn(Path(directory), SESSION, REQUEST)['delivery'], 'observed')
            answer = {'type': 'PLANNER_RESPONSE', 'source': 'MODEL', 'status': 'DONE', 'content': '확인', 'step_index': 2}
            with path.open('a') as stream:
                stream.write(json.dumps(answer) + '\n')
            result = app_turn(Path(directory), SESSION, REQUEST)
            self.assertEqual((result['delivery'], result['status'], result['response']), ('observed', 'answered', '확인'))


class AppReplyContentTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.logs = self.root / '.gemini/antigravity/brain' / SESSION / '.system_generated/logs'
        self.logs.mkdir(parents=True)
        self.compact = self.logs / 'transcript.jsonl'
        self.full = self.logs / 'transcript_full.jsonl'
        self.request = {'type': 'USER_INPUT', 'content': f'<USER_REQUEST>\n[Agent Hub {REQUEST}]\n검수'}
        self.answer = {'type': 'PLANNER_RESPONSE', 'source': 'MODEL', 'status': 'DONE',
                       'content': '처음\n<truncated 8000 bytes>\n끝', 'step_index': 3, 'truncated_fields': ['content']}

    def write(self, path, *steps):
        path.write_text(''.join(json.dumps(step, ensure_ascii=False) + '\n' for step in steps), encoding='utf-8')

    def read(self):
        def call(method, payload):
            self.assertEqual(method, 'ListConversations')
            return {'conversations': [{'id': SESSION}]}
        with patch('workflow.domains.agent_hub.app_chat._desktop', return_value=(call, {})), patch.object(Path, 'home', return_value=self.root):
            return app_turn(self.root, SESSION, REQUEST)

    def test_complete_unicode_response_and_no_other_fields(self):
        content = '처음' + '한글🍀' * 8000 + '끝'
        self.write(self.compact, self.request, self.answer)
        self.write(self.full, self.request, dict(self.answer, content=content, truncated_fields=['thinking'], thinking='private'))
        result = self.read()
        self.assertEqual(result['response'], content)
        self.assertFalse(result['response_truncated'])
        self.assertNotIn('thinking', result)

    def test_missing_or_lagging_full_log_reports_partial_until_complete(self):
        self.write(self.compact, self.request, self.answer)
        self.assertTrue(self.read()['response_truncated'])
        progress = dict(self.answer, content='진행 중', step_index=2, truncated_fields=[])
        self.write(self.full, self.request, progress)
        with self.full.open('ab') as stream:
            stream.write(b'{"content":"\xe3')
        partial = self.read()
        self.assertEqual(partial['step_index'], 3)
        self.assertTrue(partial['response_truncated'])
        self.write(self.full, self.request, progress, dict(self.answer, content='완료', truncated_fields=[]))
        self.assertEqual(self.read()['response'], '완료')

    def test_latest_completed_reply_stops_at_next_user(self):
        self.write(self.compact, self.request,
                   dict(self.answer, step_index=2, content='진행 중', truncated_fields=[]),
                   dict(self.answer, content='완료', truncated_fields=[]),
                   dict(self.answer, step_index=4, status='RUNNING'),
                   {'type': 'USER_INPUT', 'content': '다음 질문'},
                   dict(self.answer, step_index=6, content='다른 답변', truncated_fields=[]))
        self.assertEqual(self.read()['response'], '완료')

    def test_newer_full_reply_wins_over_complete_progress_in_compact_log(self):
        self.write(self.compact, self.request, dict(self.answer, content='진행 중', step_index=2, truncated_fields=[]))
        self.write(self.full, self.request, dict(self.answer, content='진행 중', step_index=2, truncated_fields=[]),
                   dict(self.answer, content='검수 완료', step_index=3, truncated_fields=[]))
        self.assertEqual(self.read()['response'], '검수 완료')

    def test_full_log_requires_matching_request_even_for_same_step_index(self):
        self.write(self.compact, self.request, dict(self.answer, truncated_fields=[]))
        self.write(self.full, {'type': 'USER_INPUT', 'content': '다른 질문'},
                   dict(self.answer, content='다른 답변', truncated_fields=[]))
        self.assertTrue(self.read()['response_truncated'])
        self.compact.unlink()
        self.assertEqual(self.read()['delivery'], 'unconfirmed')
        self.write(self.full, self.request, dict(self.answer, content='원문만 있음', truncated_fields=[]))
        self.assertEqual(self.read()['response'], '원문만 있음')


if __name__ == '__main__':
    unittest.main()
