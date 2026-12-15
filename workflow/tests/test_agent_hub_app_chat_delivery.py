import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow.domains.agent_hub.app_chat import app_turn


SESSION = '81d30db3-de53-4afb-b5ac-029598ae6bba'
REQUEST = 'f972894b-b5e8-4daf-bc85-9ead83cd0ee8'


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
