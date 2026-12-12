from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workflow.common.management_gateway import execute_management_command, resolve_management_command
from workflow.domains.agent_hub.service import execute_hub_command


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
            run('post_message', agent='codex', body='from codex')
            self.assertEqual(run('read_messages', agent='antigravity')['messages'][0]['body'], 'from codex')
            run('post_message', agent='antigravity', body='from antigravity')
            self.assertEqual(run('read_messages', agent='codex')['messages'][0]['body'], 'from antigravity')
            with self.assertRaises(ValueError):
                run('read_messages', agent='codex', limit='many')
            with self.assertRaises(ValueError):
                run('post_message', agent='unknown', body='x')

if __name__ == '__main__': unittest.main()
