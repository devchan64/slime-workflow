import json
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from workflow.domains.agent_hub.codex_delivery import connect, register, deliver_available, register_app, deliver_app_available
from workflow.domains.agent_hub.service import HubService

THREAD = '01a27463-3ae5-7862-bdf7-006d8b8eb993'


class DeliveryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state = connect(Path(temp.name) / 'delivery.sqlite')
        self.board = sqlite3.connect(':memory:')
        self.addCleanup(self.state.close)
        self.addCleanup(self.board.close)
        self.board.execute('CREATE TABLE agent_hub_messages(id INTEGER PRIMARY KEY,from_agent TEXT,to_agent TEXT,kind TEXT,body TEXT,refs_json TEXT)')
        self.board.execute("INSERT INTO agent_hub_messages VALUES (1,'codex','antigravity','question','요청','[]')")
        register(self.state, self.board, 1, THREAD)

    def reply(self, mid, status, ref='message:1', sender='antigravity'):
        self.board.execute('INSERT INTO agent_hub_messages VALUES (?,?,?,?,?,?)', (mid, sender, 'codex', 'review_result', f'전달 상태: {status}\n', json.dumps([ref])))

    def test_only_registered_final_once_even_for_duplicate_replies(self):
        self.reply(2, '진행 중')
        self.reply(3, '완료')
        self.reply(4, '완료')
        calls = []
        def runner(args, **kwargs):
            calls.append(args)
            return SimpleNamespace(returncode=0)
        deliver_available(self.state, self.board, runner)
        deliver_available(self.state, self.board, runner)
        self.assertEqual(len(calls), 1)
        self.assertIn('message:3', calls[0][5])
        self.assertEqual(self.state.execute('SELECT status FROM deliveries').fetchone()[0], 'queued')

    def test_timeout_is_not_retried_after_restart(self):
        self.reply(5, '실패')
        def timeout(*args, **kwargs):
            raise subprocess.TimeoutExpired('codex', 30)
        deliver_available(self.state, self.board, timeout)
        deliver_available(self.state, self.board, lambda *a, **k: self.fail('결과 불명 재전송'))
        self.assertEqual(self.state.execute('SELECT status FROM deliveries').fetchone()[0], 'unknown')

    def test_registration_and_source_checks(self):
        with self.assertRaises(ValueError):
            register(self.state, self.board, 1, 'invalid')
        with self.assertRaises(ValueError):
            register(self.state, self.board, 7, THREAD)
        self.reply(6, '완료', sender='codex')
        self.reply(7, '완료', ref='message:99')
        deliver_available(self.state, self.board, lambda *a, **k: self.fail('대상이 아닌 메시지'))

    def test_gateway_service_rejects_antigravity_registration_and_status(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            service = HubService(root / '.local/hermes-workflows/runs.sqlite3', root, 'antigravity')
            with self.assertRaises(ValueError):
                service.register_codex_delivery(1, THREAD)
            with self.assertRaises(ValueError):
                service.codex_delivery_status(1)

    def test_app_final_only_once_and_no_truncated_or_pending_delivery(self):
        session = '81d30db3-de53-4afb-b5ac-029598ae6bba'
        request = 'fbb93406-d320-42e0-bcca-cb3a1841bfd2'
        register_app(self.state, session, request, THREAD)
        self.state.execute("UPDATE app_bindings SET send_status='sent' WHERE request_id=?", (request,))
        reply = {'status':'answered','response':'[진행 중] 검수 중','response_truncated':False,'step_index':1}
        calls = []
        reader = lambda *args: reply
        runner = lambda args, **kwargs: (calls.append(args), SimpleNamespace(returncode=0))[1]
        deliver_app_available(self.state, Path('/tmp'), runner, reader)
        reply.update(response='[최종 결과] 완료',response_truncated=True,step_index=2)
        deliver_app_available(self.state, Path('/tmp'), runner, reader)
        self.assertEqual(calls, [])
        reply['response_truncated'] = False
        deliver_app_available(self.state, Path('/tmp'), runner, reader)
        deliver_app_available(self.state, Path('/tmp'), runner, reader)
        self.assertEqual(len(calls), 1)
        self.assertIn(request, calls[0][5])
        self.assertEqual(self.state.execute('SELECT status FROM app_deliveries').fetchone()[0], 'queued')


if __name__ == '__main__':
    unittest.main()
