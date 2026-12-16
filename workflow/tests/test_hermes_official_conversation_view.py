from pathlib import Path
import tempfile
import unittest

from workflow.domains.hermes_agent.service import HermesServiceManager
from workflow.domains.hermes_agent.session_store import HermesSessionStore
from workflow.domains.hermes_agent.official_session_protocol import OfficialReceipt, local_session_id


class OfficialConversationViewTests(unittest.TestCase):
    def test_gateway_view_projects_recorded_state_without_claiming_live_status(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = HermesSessionStore(root / 'sessions')
            manager = HermesServiceManager(root / 'jobs', root / 'sessions')
            sid, rid, req = 'a' * 32, 'binding_123', 'request_123'
            store.create_session_record(sid)
            store.begin_official_session_binding(sid, rid, 'default', 'uid:1000', read_job=lambda _: None)
            store.mark_official_session_sending(sid, rid, read_job=lambda _: None)
            official_id = local_session_id('default', 'uid:1000', sid, rid)
            store.attach_official_session(sid, rid, official_id, read_job=lambda _: None)
            store.begin_official_turn(sid, req, '질문', profile_id='default', principal_id='uid:1000')
            store.mark_official_turn_sending(sid, req)
            view = manager.execute_hermes_command('hermes-session-view', {'session_id':sid})
            self.assertEqual(view['official_binding'], {'state':'attached'})
            self.assertEqual(view['messages'][0]['official_status'], {'state':'sending'})
            receipt = OfficialReceipt('admission', 'default', official_id, 1, 'queued', None, 1, None)
            store.record_official_turn_receipt(sid, req, receipt)
            view = manager.execute_hermes_command('hermes-session-view', {'session_id':sid})
            self.assertEqual(view['messages'][0]['official_status'], {'state':'received','receipt_status':'queued'})
            terminal = OfficialReceipt('admission', 'default', official_id, 1, 'terminal', 'completed', 1, 1)
            store.record_official_answer(sid, req, terminal, '답변')
            view = manager.execute_hermes_command('hermes-session-view', {'session_id':sid})
            self.assertEqual(view['messages'][0]['official_status'], {'state':'answer_recorded'})
            self.assertTrue(view['messages'][1]['result_notice'])
            self.assertEqual(view['messages'][1]['text'], '답변')
            self.assertNotIn('official_hermes_result', view['messages'][1])
            first = manager.execute_hermes_command('hermes-session-view', {'session_id':sid, 'limit':1})
            older = manager.execute_hermes_command('hermes-session-view', {'session_id':sid, 'limit':1, 'offset':1, 'snapshot':first['snapshot']})
            self.assertEqual(older['messages'][0]['official_status'], {'state':'answer_recorded'})

    def test_malformed_official_record_does_not_claim_completion(self):
        from workflow.domains.hermes_agent.official_conversation_view import official_turn_view
        row = {'execution_owner':'official','official_turn':{'state':'received'}}
        self.assertEqual(official_turn_view({'id':'a' * 32, 'messages':[row]}, row), {'state':'unavailable'})
