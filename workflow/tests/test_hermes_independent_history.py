import hashlib
import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

from workflow.domains.hermes_agent.independent_admission import IndependentAdmission
from workflow.domains.hermes_agent.independent_events import IndependentEventJournal, IndependentEventReceiver
from workflow.domains.hermes_agent.independent_history import record_verified_answer
from workflow.domains.hermes_agent.independent_rpc import IndependentRPC
from workflow.domains.hermes_agent.independent_session import reconnect_live_independent_session
from workflow.domains.hermes_agent.service import HermesServiceManager
from workflow.domains.hermes_agent.session_store import HermesSessionStore


class IndependentHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = HermesSessionStore(self.root / 'sessions')
        self.session, self.request, self.runtime, self.epoch = 'a' * 32, 'request-123', 'b' * 8, 'c' * 32
        self.store.create_session_record(self.session)
        self.store.begin_independent_session_binding(self.session, 'create-123')
        self.store.attach_independent_session(self.session, 'create-123', '20261216_123456_abcdef')
        self.store.append_session_request(self.session, self.request, 'hello', execution_owner='independent')
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.admission, self.journal = IndependentAdmission(self.db), IndependentEventJournal(self.db)
        raw = json.dumps({'runtime_session_id': self.runtime, 'text': 'hello'}, ensure_ascii=False,
                         sort_keys=True, separators=(',', ':')).encode()
        self.admission.admit(self.session, self.request, hashlib.sha256(raw).hexdigest())
        self.admission.record_submit_receipt(self.session, self.request, self.runtime, 101, self.epoch)

    def append_completion(self, text='answer', user_row=101):
        self.journal.append(self.runtime, self.epoch, [{'session_id': self.runtime, 'seq': 1,
            'type': 'message.complete', 'payload': {'status': 'complete', 'text': text,
            'persisted_turn': {'complete': True, 'user_row_id': user_row,
                               'final_assistant_row_id': 102, 'row_ids': [user_row, 102]}}}])

    def test_confirmed_answer_is_idempotent_and_visible_without_claiming_execution_finished(self):
        self.append_completion()
        first = record_verified_answer(self.store, self.admission, self.journal, self.session, self.request)
        second = record_verified_answer(self.store, self.admission, self.journal, self.session, self.request)
        self.assertEqual(first, {'state': 'recorded', 'duplicate': False, 'execution_finished': False})
        self.assertTrue(second['duplicate'])
        manager = HermesServiceManager(self.root / 'jobs', self.root / 'sessions')
        view = manager.read_hermes_session_view_locked({'session_id': self.session})
        self.assertEqual([item['text'] for item in view['messages']], ['hello', 'answer'])
        self.assertTrue(view['messages'][1]['result_notice'])
        self.assertIsNone(view['messages'][0]['job'])
        self.assertEqual(self.admission.begin_drain('d' * 32)['unresolved'], 1)

    def test_missing_or_wrong_submission_never_writes_answer(self):
        self.assertEqual(record_verified_answer(self.store, self.admission, self.journal, self.session, self.request)['state'], 'unconfirmed')
        self.append_completion(user_row=999)
        self.assertEqual(record_verified_answer(self.store, self.admission, self.journal, self.session, self.request)['state'], 'unconfirmed')
        self.assertEqual(len(self.store.read_session_record(self.session)['messages']), 1)

    def test_live_complete_after_receipt_records_once_before_delivery(self):
        path = self.root / 'events.sqlite3'
        with closing(sqlite3.connect(path)) as destination:
            self.db.backup(destination)
        delivered = []
        def on_event(frame):
            if frame['params']['type'] == 'message.complete':
                delivered.append([item['text'] for item in self.store.read_session_record(self.session)['messages']])
        receiver = IndependentEventReceiver(lambda: sqlite3.connect(path), on_event, history_store=self.store)
        receiver({'jsonrpc': '2.0', 'method': 'event', 'params': {'type': 'gateway.ready',
                  'payload': {'replay_epoch': self.epoch}}})
        event = {'session_id': self.runtime, 'seq': 1, 'type': 'message.complete',
                 'payload': {'status': 'complete', 'text': 'answer', 'persisted_turn': {'complete': True,
                             'user_row_id': 101, 'final_assistant_row_id': 102, 'row_ids': [101, 102]}}}
        frame = {'jsonrpc': '2.0', 'method': 'event', 'params': event}
        receiver(frame)
        receiver(frame)
        self.assertEqual(delivered, [['hello', 'answer'], ['hello', 'answer']])
        with closing(sqlite3.connect(path)) as connection:
            admission = IndependentAdmission(connection)
            self.assertEqual(admission.begin_drain('d' * 32)['unresolved'], 1)

    def test_live_unmatched_completion_does_not_record_answer(self):
        path = self.root / 'events.sqlite3'
        with closing(sqlite3.connect(path)) as destination:
            self.db.backup(destination)
        receiver = IndependentEventReceiver(lambda: sqlite3.connect(path), lambda frame: None, history_store=self.store)
        receiver({'jsonrpc': '2.0', 'method': 'event', 'params': {'type': 'gateway.ready',
                  'payload': {'replay_epoch': self.epoch}}})
        receiver({'jsonrpc': '2.0', 'method': 'event', 'params': {'session_id': self.runtime, 'seq': 1,
                  'type': 'message.complete', 'payload': {'status': 'complete', 'text': 'wrong answer',
                  'persisted_turn': {'complete': True, 'user_row_id': 999, 'final_assistant_row_id': 1000,
                                     'row_ids': [999, 1000]}}}})
        self.assertEqual([item['text'] for item in self.store.read_session_record(self.session)['messages']], ['hello'])

    def test_live_record_failure_keeps_event_for_recovery_without_delivery(self):
        path = self.root / 'events.sqlite3'
        with closing(sqlite3.connect(path)) as destination:
            self.db.backup(destination)
        delivered = []
        receiver = IndependentEventReceiver(lambda: sqlite3.connect(path), delivered.append, history_store=self.store)
        receiver({'jsonrpc': '2.0', 'method': 'event', 'params': {'type': 'gateway.ready',
                  'payload': {'replay_epoch': self.epoch}}})
        delivered.clear()
        frame = {'jsonrpc': '2.0', 'method': 'event', 'params': {'session_id': self.runtime, 'seq': 1,
                 'type': 'message.complete', 'payload': {'status': 'complete', 'text': 'answer',
                 'persisted_turn': {'complete': True, 'user_row_id': 101, 'final_assistant_row_id': 102,
                                    'row_ids': [101, 102]}}}}
        with patch('workflow.domains.hermes_agent.independent_history.record_verified_answer', side_effect=OSError('sync failed')):
            with self.assertRaises(OSError):
                receiver(frame)
        self.assertEqual(delivered, [])
        with closing(sqlite3.connect(path)) as connection:
            admission, journal = IndependentAdmission(connection), IndependentEventJournal(connection)
            result = record_verified_answer(self.store, admission, journal, self.session, self.request)
            self.assertEqual(result['state'], 'recorded')
        self.assertEqual([item['text'] for item in self.store.read_session_record(self.session)['messages']], ['hello', 'answer'])

    def test_changed_local_request_is_preserved_and_refused(self):
        self.append_completion()
        with self.store.hold_session_storage_lock():
            path = self.store.resolve_session_record_path(self.session)
            record = json.loads(path.read_text())
            record['messages'][0]['execution_prompt'] = 'different'
            path.write_text(json.dumps(record))
        with self.assertRaises(ValueError):
            record_verified_answer(self.store, self.admission, self.journal, self.session, self.request)
        self.assertEqual(len(self.store.read_session_record(self.session)['messages']), 1)

    def test_concurrent_answer_recording_has_one_notice(self):
        fingerprint = self.db.execute('SELECT fingerprint FROM independent_admission').fetchone()[0]
        def write():
            store = HermesSessionStore(self.root / 'sessions')
            return store.record_independent_answer(self.session, self.request, '20261216_123456_abcdef',
                                                   self.runtime, self.epoch, 1, fingerprint, 'answer')
        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = [future.result() for future in (pool.submit(write), pool.submit(write))]
        self.assertEqual(sorted((first['duplicate'], second['duplicate'])), [False, True])
        self.assertEqual([item['text'] for item in self.store.read_session_record(self.session)['messages']],
                         ['hello', 'answer'])

    def test_retry_after_directory_sync_failure_resyncs_existing_answer(self):
        from workflow.domains.hermes_agent import session_store
        self.append_completion()
        original_fsync = session_store.os.fsync
        calls = [0]
        def fail_directory_sync(fd):
            calls[0] += 1
            if calls[0] == 2:
                raise OSError('directory sync failed')
            return original_fsync(fd)
        with patch.object(session_store.os, 'fsync', side_effect=fail_directory_sync):
            with self.assertRaises(OSError):
                record_verified_answer(self.store, self.admission, self.journal, self.session, self.request)
        self.assertEqual([item['text'] for item in self.store.read_session_record(self.session)['messages']],
                         ['hello', 'answer'])
        with patch.object(session_store, '_write_session_claim_durably', wraps=session_store._write_session_claim_durably) as sync:
            result = record_verified_answer(self.store, self.admission, self.journal, self.session, self.request)
        self.assertTrue(result['duplicate'])
        self.assertEqual(sync.call_count, 1)
        self.assertEqual(len(self.store.read_session_record(self.session)['messages']), 2)

    def test_reconnect_keeps_unfinished_answer_unrecorded(self):
        receiver = IndependentEventReceiver(lambda: sqlite3.connect(':memory:'), lambda event: None)
        rpc = Mock(spec=IndependentRPC)
        rpc._on_event = receiver
        rpc.current_epoch.return_value = self.epoch
        rpc.call.return_value = {'session_id': self.runtime, 'stored_session_id': '20261216_123456_abcdef',
                                 'epoch': self.epoch}
        rpc.begin_session_recovery.return_value = True
        rpc.finish_session_recovery.return_value = True
        with patch('workflow.domains.hermes_agent.independent_events.replay_buffered_owned_session',
                   return_value={'last_seq': 0}):
            result = reconnect_live_independent_session(self.store, self.admission, self.journal, receiver,
                                                        rpc, self.session, self.request)
        self.assertFalse(result['answer_recorded'])
        self.assertFalse(result['history_delivered'])
        self.assertFalse(result['restart_safe'])
        self.assertEqual(len(self.store.read_session_record(self.session)['messages']), 1)
        rpc.finish_session_recovery.assert_called_once()

    def test_reconnect_closes_before_ownership_if_answer_record_fails(self):
        self.append_completion()
        receiver = IndependentEventReceiver(lambda: sqlite3.connect(':memory:'), lambda event: None)
        rpc = Mock(spec=IndependentRPC)
        rpc._on_event = receiver
        rpc.current_epoch.return_value = self.epoch
        rpc.call.return_value = {'session_id': self.runtime, 'stored_session_id': '20261216_123456_abcdef',
                                 'epoch': self.epoch}
        rpc.begin_session_recovery.return_value = True
        with patch('workflow.domains.hermes_agent.independent_events.replay_buffered_owned_session',
                   return_value={'last_seq': 1}), \
             patch('workflow.domains.hermes_agent.independent_history.record_verified_answer', side_effect=OSError('sync failed')):
            with self.assertRaises(OSError):
                reconnect_live_independent_session(self.store, self.admission, self.journal, receiver,
                                                   rpc, self.session, self.request)
        rpc.finish_session_recovery.assert_not_called()
        rpc.close.assert_called_once()
        self.assertEqual(len(self.store.read_session_record(self.session)['messages']), 1)

    def test_existing_job_or_long_answer_does_not_overwrite_history(self):
        self.append_completion(text='x' * 12001)
        with self.assertRaises(ValueError):
            record_verified_answer(self.store, self.admission, self.journal, self.session, self.request)
        self.assertEqual(len(self.store.read_session_record(self.session)['messages']), 1)
        with self.store.hold_session_storage_lock():
            path = self.store.resolve_session_record_path(self.session)
            record = json.loads(path.read_text())
            record['messages'][0]['job_id'] = '2026-12-16_12-00-00-12345678'
            path.write_text(json.dumps(record))
        fingerprint = self.db.execute('SELECT fingerprint FROM independent_admission').fetchone()[0]
        with self.assertRaises(ValueError):
            self.store.record_independent_answer(self.session, self.request, '20261216_123456_abcdef',
                                                 self.runtime, self.epoch, 1, fingerprint, 'answer')
        self.assertEqual(self.store.read_session_record(self.session)['messages'][0]['job_id'],
                         '2026-12-16_12-00-00-12345678')
