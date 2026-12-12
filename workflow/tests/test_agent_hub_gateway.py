from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workflow.common.management_gateway import execute_management_command, resolve_management_command
from workflow.domains.agent_hub.service import execute_hub_command


def template(actor, text):
    return f"[Agent Hub 협업 요청 v1]\n작업 주체: {actor}\n출처 화면: 확인 불가\n출처 세션 ID: 확인 불가\n응답 대상·기대 결과: 응답\n목적·내용: {text}\n관련 기록: 없음\n확인 상태: 미수행"


class AgentHubGatewayTest(unittest.TestCase):
    def test_route_registration_and_cli_transport(self):
        payload = {'agent': 'codex', 'body': 'hello'}
        self.assertEqual(resolve_management_command('agent-hub', 'agent-hub-post-message', payload),
                         ('POST', '/agent-hub/agent-hub-post-message'))
        with patch('workflow.common.management_gateway.call_management_api', return_value={'id': 1}) as call:
            self.assertEqual(execute_management_command('agent-hub', 'agent-hub-post-message', payload), {'id': 1})
            self.assertEqual(call.call_args.args[1:3], ('/agent-hub/agent-hub-post-message', payload))
        with self.assertRaises(ValueError):
            resolve_management_command('agent-hub', 'not-a-command', {})

    def test_two_identities_exchange_messages_and_reject_bad_input(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / 'runs.sqlite3'
            root = Path(temp)
            def run(command, **payload):
                return execute_hub_command(command, payload, db, root)
            run('post_message', agent='codex', body=template('Codex', 'from codex'))
            self.assertIn('from codex', run('read_messages', agent='antigravity')['messages'][0]['body'])
            run('post_message', agent='antigravity', body=template('Antigravity', 'from antigravity'))
            self.assertIn('from antigravity', run('read_messages', agent='codex')['messages'][0]['body'])
            with self.assertRaises(ValueError):
                run('read_messages', agent='codex', limit='many')
            with self.assertRaises(ValueError):
                run('post_message', agent='unknown', body='x')

if __name__ == '__main__': unittest.main()
