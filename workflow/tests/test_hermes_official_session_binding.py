from pathlib import Path
import tempfile
import unittest

from workflow.domains.hermes_agent.session_store import HermesSessionStore
from workflow.domains.hermes_agent.official_session_protocol import local_session_id
from workflow.domains.hermes_agent.chat_queue_store import enqueue


class OfficialSessionBindingTests(unittest.TestCase):
    def test_binding_blocks_new_legacy_requests_and_detects_changed_job(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HermesSessionStore(Path(directory))
            sid, rid = 'a' * 32, 'request-123'
            store.create_session_record(sid)
            store.append_session_request(sid, 'oldrequest1', '기존 질문')
            store.attach_session_job(sid, 'oldrequest1', '2026-12-16_01-02-03-abcdef12')
            result = {'status': {'status': 'completed'}, 'final_response': '기존 답변'}
            store.begin_official_session_binding(sid, rid, 'default', 'owner', read_job=lambda _: result)
            with self.assertRaisesRegex(ValueError, '전환 중'):
                store.append_session_request(sid, 'newrequest1', '새 질문')
            with self.assertRaisesRegex(ValueError, '전환 중'):
                enqueue(store, sid, 'newrequest1', '새 질문')
            store.mark_official_session_sending(sid, rid, read_job=lambda _: result)
            result['final_response'] = '바뀐 답변'
            with self.assertRaisesRegex(ValueError, '변경'):
                store.attach_official_session(sid, rid, local_session_id('default', 'owner', sid, rid), read_job=lambda _: result)
            self.assertEqual(store.read_session_record(sid)['official_hermes_binding']['state'], 'pending')

    def test_binding_does_not_interrupt_existing_queued_request(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HermesSessionStore(Path(directory))
            sid = 'b' * 32
            store.create_session_record(sid)
            enqueue(store, sid, 'queuedreq1', '대기 요청')
            with self.assertRaisesRegex(ValueError, '대기'):
                store.begin_official_session_binding(sid, 'request-123', 'default', 'owner', read_job=lambda _: None)
            session = store.read_session_record(sid)
            self.assertNotIn('official_hermes_binding', session)
            self.assertEqual(session['chat_queue'][0]['state'], 'queued')

    def test_persist_reopen_and_refuse_identity_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = HermesSessionStore(root)
            sid, rid = 'a' * 32, 'request-123'
            store.create_session_record(sid)
            self.assertFalse(store.begin_official_session_binding(sid, rid, 'default', 'owner', read_job=lambda _: None)['duplicate'])
            store = HermesSessionStore(root)
            self.assertTrue(store.begin_official_session_binding(sid, rid, 'default', 'owner', read_job=lambda _: None)['duplicate'])
            with self.assertRaises(ValueError):
                store.begin_official_session_binding(sid, rid, 'default', 'other', read_job=lambda _: None)
            with self.assertRaises(ValueError):
                store.attach_official_session(sid, rid, 'local-' + 'f' * 64, read_job=lambda _: None)
            self.assertFalse(store.mark_official_session_sending(sid, rid, read_job=lambda _: None)['duplicate'])
            self.assertTrue(store.mark_official_session_sending(sid, rid, read_job=lambda _: None)['duplicate'])
            official_id = local_session_id('default', 'owner', sid, rid)
            self.assertFalse(store.attach_official_session(sid, rid, official_id, read_job=lambda _: None)['duplicate'])
            self.assertTrue(store.attach_official_session(sid, rid, official_id, read_job=lambda _: None)['duplicate'])
            self.assertEqual(HermesSessionStore(root).read_session_record(sid)['official_hermes_binding']['stored_session_id'], official_id)

    def test_corrupt_sibling_and_independent_binding_fail_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = HermesSessionStore(root)
            sid, rid = 'b' * 32, 'request-123'
            store.create_session_record(sid)
            store.begin_official_session_binding(sid, rid, 'default', 'owner', read_job=lambda _: None)
            store.mark_official_session_sending(sid, rid, read_job=lambda _: None)
            with self.assertRaises(ValueError):
                store.begin_independent_session_binding(sid, rid)
            (root / ('a' * 32 + '.archived')).write_text('{broken')
            with self.assertRaises(ValueError):
                store.attach_official_session(sid, rid, local_session_id('default', 'owner', sid, rid), read_job=lambda _: None)
            self.assertEqual(store.read_session_record(sid)['official_hermes_binding']['state'], 'pending')
        with tempfile.TemporaryDirectory() as directory:
            store = HermesSessionStore(Path(directory))
            store.create_session_record(sid)
            store.begin_independent_session_binding(sid, rid)
            with self.assertRaises(ValueError):
                store.begin_official_session_binding(sid, rid, 'default', 'owner', read_job=lambda _: None)

    def test_cancel_prepared_unblocks_legacy_but_never_reuses_cancelled_id(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HermesSessionStore(Path(directory))
            sid, rid = 'c' * 32, 'request-123'
            store.create_session_record(sid)
            store.begin_official_session_binding(sid, rid, 'default', 'owner', read_job=lambda _: None)
            self.assertEqual(store.cancel_official_session_prepared(sid, rid)['state'], 'cancelled')
            self.assertTrue(store.cancel_official_session_prepared(sid, rid)['duplicate'])
            with self.assertRaisesRegex(ValueError, '취소'):
                store.begin_official_session_binding(sid, rid, 'default', 'owner', read_job=lambda _: None)
            with self.assertRaises(ValueError):
                store.mark_official_session_sending(sid, rid, read_job=lambda _: None)
            store.append_session_request(sid, 'newrequest1', '기존 경로 재개')

    def test_uncertain_send_cannot_be_cancelled(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HermesSessionStore(Path(directory))
            sid, rid = 'd' * 32, 'request-123'
            store.create_session_record(sid)
            store.begin_official_session_binding(sid, rid, 'default', 'owner', read_job=lambda _: None)
            store.mark_official_session_sending(sid, rid, read_job=lambda _: None)
            with self.assertRaisesRegex(ValueError, '취소할 수 없습니다'):
                store.cancel_official_session_prepared(sid, rid)
            with self.assertRaisesRegex(ValueError, '전환 중'):
                store.append_session_request(sid, 'newrequest1', '중복 방지')
