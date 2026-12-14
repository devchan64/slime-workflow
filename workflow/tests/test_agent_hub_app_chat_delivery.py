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


if __name__ == '__main__':
    unittest.main()
