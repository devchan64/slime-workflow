import json
from pathlib import Path
import tempfile
import unittest

from workflow.domains.hermes_agent.live_instruction_operations import settle
from workflow.tests.hermes_session_fixtures import seed_session_fields
from workflow.domains.hermes_agent.session_store import HermesSessionStore


class Manager:
    def __init__(self, root): self.root = root
    def resolve_hermes_job_path(self, job_id): return self.root / job_id


class LiveInstructionOperationsTests(unittest.TestCase):
    def test_settlement_requires_receipt_for_uncertain_delivery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            session, job = 'a' * 32, '2026-11-22_00-05-05-d6a85e1b'
            store = HermesSessionStore(root / 'sessions')
            store.create_session_record(session)
            seed_session_fields(store, session, live_instructions=[{
                'request_id': 'request_live', 'job_id': job, 'mode': 'redirect', 'text': '수정', 'state': 'unknown',
            }])
            rows = store.read_session_record(session)['live_instructions']
            control = root / job / 'live-control'
            control.mkdir(parents=True)
            (control.parent / 'status.json').write_text('{"status":"completed"}')
            self.assertEqual(settle(Manager(root), store, session, rows)[0]['state'], 'unknown')
            (control / 'settled.json').write_text(json.dumps([{'request_id':'request_live', 'state':'applied'}]))
            self.assertEqual(settle(Manager(root), store, session, rows)[0]['state'], 'applied')

    def test_service_recovery_is_idempotent(self):
        from workflow.domains.hermes_agent.service import HermesServiceManager
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);store=HermesSessionStore(root/'sessions');session='d'*32
            job='2026-11-22_00-05-05-d6a85e1b';store.create_session_record(session)
            store.append_session_request(session,'request_prev','질문');store.attach_session_job(session,'request_prev',job)
            job_root=root/'jobs'/job;job_root.mkdir(parents=True);(job_root/'status.json').write_text('{"status":"running"}')
            manager=HermesServiceManager(root/'jobs',root/'sessions')
            seed_session_fields(store, session, live_instructions=[{
                'request_id': 'request_live', 'job_id': job, 'mode': 'steer', 'text': '추가', 'state': 'undelivered',
            }])
            request={'session_id':session,'request_id':'request_live'}
            self.assertFalse(manager.execute_hermes_command('hermes-live-instruction-recover',request)['duplicate'])
            self.assertTrue(manager.execute_hermes_command('hermes-live-instruction-recover',request)['duplicate'])
            self.assertEqual(len(store.read_session_record(session)['chat_queue']),1)

    def test_recovery_display_tracks_queued_dispatched_and_cancelled(self):
        from workflow.domains.hermes_agent.live_instruction_operations import annotate_recoveries, recovery_id
        row = {'request_id': 'request_live', 'state': 'undelivered'}
        self.assertNotIn('recovery', annotate_recoveries([dict(row)], {'chat_queue': [], 'messages': []})[0])
        for state in ('queued', 'dispatching', 'dispatched', 'cancelled'):
            entry = {'request_id': recovery_id('request_live'), 'state': state, 'job_id': 'job_12345'}
            result = annotate_recoveries([dict(row)], {'chat_queue': [entry], 'messages': []})[0]
            self.assertEqual(result['recovery'], {'state': state, 'job_id': 'job_12345'})
        message = {'request_id': recovery_id('request_live'), 'job_id': 'job_12345'}
        result = annotate_recoveries([dict(row)], {'chat_queue': [], 'messages': [message]})[0]
        self.assertEqual(result['recovery'], {'state': 'dispatched', 'job_id': 'job_12345'})
