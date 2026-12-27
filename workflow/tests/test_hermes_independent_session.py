import tempfile
import json
import os
import queue
import sqlite3
import unittest
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from workflow.domains.hermes_agent.independent_session import create_independent_session, submit_independent_prompt, interrupt_independent_prompt
from workflow.domains.hermes_agent.independent_admission import AdmissionConflict, IndependentAdmission
from workflow.domains.hermes_agent.independent_rpc import IndependentRPC
from workflow.domains.hermes_agent.independent_events import IndependentEventJournal
from workflow.domains.hermes_agent.session_store import HermesSessionStore


class IndependentSessionTests(unittest.TestCase):
    def test_failed_claim_fsync_never_sends_and_preserves_uncertain_ownership(self):
        for fail_on in (1, 2):
            with self.subTest(fail_on=fail_on), tempfile.TemporaryDirectory() as directory:
                root, session_id = Path(directory), 'c' * 32
                store = HermesSessionStore(root)
                store.create_session_record(session_id)
                store.begin_independent_session_binding(session_id, 'create-123')
                store.attach_independent_session(session_id, 'create-123', '20261216_123456_abcdef')
                db = sqlite3.connect(':memory:')
                self.addCleanup(db.close)
                admission = IndependentAdmission(db)
                calls = []
                class Transport:
                    def current_epoch(self): return 'e' * 32
                    def owns_runtime_session(self, *args): return True
                    def call(self, *args): calls.append(args)
                fsync = os.fsync
                count = [0]
                def fail_once(fd):
                    count[0] += 1
                    if count[0] == fail_on:
                        raise OSError('fixture sync failure')
                    fsync(fd)
                args = (store, admission, session_id, 'request-123', '12345678', 'hello', Transport().call)
                with patch('workflow.domains.hermes_agent.session_store.os.fsync', side_effect=fail_once):
                    with self.assertRaises(AdmissionConflict):
                        submit_independent_prompt(*args)
                self.assertEqual(calls, [])
                self.assertEqual(admission.begin_drain('b' * 32)['unresolved'], 1)
                records = store.read_session_record(session_id)['messages']
                self.assertEqual(len(records), fail_on - 1)
                if records:
                    self.assertEqual(records[0]['execution_owner'], 'independent')
                self.assertFalse(list(root.glob('*.tmp')))
                self.assertEqual(submit_independent_prompt(*args)['state'], 'unknown')
                self.assertEqual(calls, [])

    def test_subsequent_session_and_queue_writes_sync_existing_claim(self):
        from workflow.domains.hermes_agent.chat_queue_store import enqueue
        with tempfile.TemporaryDirectory() as directory:
            store, session_id = HermesSessionStore(Path(directory)), 'c' * 32
            store.create_session_record(session_id)
            store.append_session_request(session_id, 'request-123', 'hello')
            with patch('workflow.domains.hermes_agent.session_store.os.fsync', wraps=os.fsync) as sync:
                store.append_result_notice(session_id, 'notice-123', 'result')
                enqueue(store, session_id, 'request-456', 'next')
            self.assertEqual(sync.call_count, 4)

    def test_legacy_retry_resyncs_claim_after_directory_sync_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            store, session_id = HermesSessionStore(Path(directory)), 'c' * 32
            store.create_session_record(session_id)
            fsync = os.fsync
            count = [0]
            def fail_directory(fd):
                count[0] += 1
                if count[0] == 2:
                    raise OSError('fixture directory sync failure')
                fsync(fd)
            with patch('workflow.domains.hermes_agent.session_store.os.fsync', side_effect=fail_directory):
                with self.assertRaises(OSError):
                    store.append_session_request(session_id, 'request-123', 'hello')
            self.assertEqual(store.read_session_record(session_id)['messages'][0]['execution_owner'], 'legacy')
            with patch('workflow.domains.hermes_agent.session_store.os.fsync', wraps=fsync) as sync:
                result = store.append_session_request(session_id, 'request-123', 'hello')
            self.assertTrue(result['duplicate'])
            self.assertEqual(sync.call_count, 2)

    def test_independent_request_cannot_be_retried_on_legacy_worker(self):
        from workflow.domains.hermes_agent.service import HermesServiceManager
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = HermesSessionStore(root / 'sessions')
            session_id = 'c' * 32
            store.create_session_record(session_id)
            store.begin_independent_session_binding(session_id, 'create-123')
            store.attach_independent_session(session_id, 'create-123', '20261216_123456_abcdef')
            db = sqlite3.connect(':memory:')
            self.addCleanup(db.close)
            admission = IndependentAdmission(db)
            class Transport:
                def current_epoch(self): return 'e' * 32
                def owns_runtime_session(self, *args): return True
                def call(self, method, params): return {'status': 'streaming', 'user_row_id': 101}
            result = submit_independent_prompt(store, admission, session_id, 'request-123', '12345678', 'hello', Transport().call)
            self.assertEqual(result['state'], 'accepted')
            manager = HermesServiceManager(root / 'jobs', root / 'sessions')
            with patch.object(manager, 'submit_hermes_job_locked') as launch:
                with self.assertRaises(ValueError):
                    manager.submit_hermes_session_message_locked({'session_id': session_id, 'request_id': 'request-123', 'prompt': 'hello'})
                launch.assert_not_called()
            with self.assertRaises(ValueError):
                store.attach_session_job(session_id, 'request-123', '2026-12-16_12-00-00-12345678')

    def test_legacy_request_cannot_be_submitted_independently(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HermesSessionStore(Path(directory))
            session_id = 'c' * 32
            store.create_session_record(session_id)
            store.begin_independent_session_binding(session_id, 'create-123')
            store.attach_independent_session(session_id, 'create-123', '20261216_123456_abcdef')
            store.append_session_request(session_id, 'request-123', 'hello')
            db = sqlite3.connect(':memory:')
            self.addCleanup(db.close)
            admission = IndependentAdmission(db)
            calls = []
            class Transport:
                def current_epoch(self): return 'e' * 32
                def owns_runtime_session(self, *args): return True
                def call(self, *args): calls.append(args)
            with self.assertRaises(AdmissionConflict):
                submit_independent_prompt(store, admission, session_id, 'request-123', '12345678', 'hello', Transport().call)
            self.assertEqual(calls, [])
            self.assertEqual(admission.begin_drain('b' * 32)['unresolved'], 1)
            self.assertEqual(store.read_session_record(session_id)['messages'][0]['execution_owner'], 'legacy')

    def test_execution_owner_claims_are_serialized(self):
        with tempfile.TemporaryDirectory() as directory:
            root, session_id = Path(directory), 'c' * 32
            store = HermesSessionStore(root)
            store.create_session_record(session_id)
            store.begin_independent_session_binding(session_id, 'create-123')
            store.attach_independent_session(session_id, 'create-123', '20261216_123456_abcdef')
            def claim(owner):
                try:
                    HermesSessionStore(root).append_session_request(session_id, 'request-123', 'hello', execution_owner=owner)
                    return owner
                except ValueError:
                    return None
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = [item.result() for item in (pool.submit(claim, 'legacy'), pool.submit(claim, 'independent'))]
            self.assertEqual(len([item for item in results if item]), 1)
            self.assertEqual(HermesSessionStore(root).read_session_record(session_id)['messages'][0]['execution_owner'], next(item for item in results if item))

    def test_queued_or_old_unmarked_request_cannot_be_claimed_independently(self):
        from workflow.domains.hermes_agent.chat_queue_store import enqueue
        with tempfile.TemporaryDirectory() as directory:
            store, session_id = HermesSessionStore(Path(directory)), 'c' * 32
            store.create_session_record(session_id)
            store.begin_independent_session_binding(session_id, 'create-123')
            store.attach_independent_session(session_id, 'create-123', '20261216_123456_abcdef')
            enqueue(store, session_id, 'request-queue', 'queued')
            with self.assertRaises(ValueError):
                store.append_session_request(session_id, 'request-queue', 'queued', execution_owner='independent')
            store.append_session_request(session_id, 'request-old', 'old')
            with store.hold_session_storage_lock():
                path = store.resolve_session_record_path(session_id)
                record = json.loads(path.read_text())
                del record['messages'][0]['execution_owner']
                path.write_text(json.dumps(record))
            with self.assertRaises(ValueError):
                store.append_session_request(session_id, 'request-old', 'old', execution_owner='independent')

    def test_different_requests_cannot_run_on_both_paths_in_one_session(self):
        from workflow.domains.hermes_agent.chat_queue_store import enqueue
        for legacy_first in (True, False):
            with self.subTest(legacy_first=legacy_first), tempfile.TemporaryDirectory() as directory:
                store, session_id = HermesSessionStore(Path(directory)), 'c' * 32
                store.create_session_record(session_id)
                store.begin_independent_session_binding(session_id, 'create-123')
                store.attach_independent_session(session_id, 'create-123', '20261216_123456_abcdef')
                if legacy_first:
                    store.append_session_request(session_id, 'request-old', 'legacy')
                    store.attach_session_job(session_id, 'request-old', '2026-12-16_12-00-00-12345678')
                    with self.assertRaises(ValueError):
                        store.append_session_request(session_id, 'request-new', 'independent', execution_owner='independent')
                else:
                    store.append_session_request(session_id, 'request-old', 'independent', execution_owner='independent')
                    with self.assertRaises(ValueError):
                        store.append_session_request(session_id, 'request-new', 'legacy')
                    with self.assertRaises(ValueError):
                        enqueue(store, session_id, 'request-new', 'legacy')
                self.assertEqual(len(store.read_session_record(session_id)['messages']), 1)
        with tempfile.TemporaryDirectory() as directory:
            store, session_id = HermesSessionStore(Path(directory)), 'c' * 32
            store.create_session_record(session_id)
            store.begin_independent_session_binding(session_id, 'create-123')
            store.attach_independent_session(session_id, 'create-123', '20261216_123456_abcdef')
            enqueue(store, session_id, 'request-queue', 'queued')
            with self.assertRaises(ValueError):
                store.append_session_request(session_id, 'request-new', 'independent', execution_owner='independent')
            from workflow.domains.hermes_agent.chat_queue_store import update
            update(store, session_id, 'request-queue', 1, cancel=True)
            store.append_session_request(session_id, 'request-new', 'independent', execution_owner='independent')

    def test_different_execution_paths_race_for_one_session(self):
        with tempfile.TemporaryDirectory() as directory:
            root, session_id = Path(directory), 'c' * 32
            store = HermesSessionStore(root)
            store.create_session_record(session_id)
            store.begin_independent_session_binding(session_id, 'create-123')
            store.attach_independent_session(session_id, 'create-123', '20261216_123456_abcdef')
            def claim(owner):
                try:
                    HermesSessionStore(root).append_session_request(session_id, 'request-' + owner, 'hello', execution_owner=owner)
                    return owner
                except ValueError:
                    return None
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = [future.result() for future in (pool.submit(claim, 'legacy'), pool.submit(claim, 'independent'))]
            self.assertEqual(len([owner for owner in results if owner]), 1)
            self.assertEqual(len(store.read_session_record(session_id)['messages']), 1)

    def test_interrupt_response_loss_blocks_terminal_and_is_not_resent(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HermesSessionStore(Path(directory))
            session_id, runtime, epoch = 'c' * 32, '12345678', 'e' * 32
            store.create_session_record(session_id)
            store.begin_independent_session_binding(session_id, 'create-123')
            store.attach_independent_session(session_id, 'create-123', '20261216_123456_abcdef')
            with closing(sqlite3.connect(':memory:')) as db, db:
                admission = IndependentAdmission(db)
                calls = []
                class Transport:
                    def current_epoch(self): return epoch
                    def owns_runtime_session(self, session, stored, live):
                        return (session, stored, live) == (session_id, '20261216_123456_abcdef', runtime)
                    def call(self, method, params):
                        calls.append(method)
                        if method == 'prompt.submit':
                            return {'status': 'streaming', 'user_row_id': 101}
                        # 전송 중 이전 접수의 종료 및 다음 접수가 불가능해야 한다.
                        with self_outer.assertRaises(AdmissionConflict):
                            admission.record_terminal(session_id, 'request-123', 'cancelled')
                        raise TimeoutError()
                self_outer = self
                transport = Transport()
                submit_independent_prompt(store, admission, session_id, 'request-123', runtime, 'hello', transport.call)
                args = (store, admission, session_id, 'request-123', runtime, transport.call)
                self.assertEqual(interrupt_independent_prompt(*args)['state'], 'unconfirmed')
                self.assertTrue(interrupt_independent_prompt(*args)['duplicate'])
                self.assertEqual(calls, ['prompt.submit', 'session.interrupt'])
                with self.assertRaises(AdmissionConflict):
                    admission.record_terminal(session_id, 'request-123', 'cancelled')
                self.assertEqual(admission.begin_drain('b' * 32)['unresolved'], 1)
                self.assertEqual(admission.list_unresolved('b' * 32)['items'][0]['interrupt_state'], 'unconfirmed')

    def test_success_event_before_submit_reply_is_reconciled_without_closing_work(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HermesSessionStore(Path(directory))
            session_id, runtime, epoch = 'c' * 32, '12345678', 'e' * 32
            store.create_session_record(session_id)
            store.begin_independent_session_binding(session_id, 'create-123')
            store.attach_independent_session(session_id, 'create-123', '20261216_123456_abcdef')
            db = sqlite3.connect(':memory:')
            self.addCleanup(db.close)
            admission, journal = IndependentAdmission(db), IndependentEventJournal(db)
            class Transport:
                def current_epoch(self):
                    return epoch
                def owns_runtime_session(self, session, stored, live):
                    return (session, stored, live) == (session_id, '20261216_123456_abcdef', runtime)
                def call(self, method, params):
                    journal.append(runtime, epoch, [{'session_id': runtime, 'seq': 1, 'type': 'message.complete',
                        'payload': {'status': 'complete', 'text': 'answer', 'persisted_turn': {'complete': True,
                        'user_row_id': 101, 'final_assistant_row_id': 102, 'row_ids': [101, 102]}}}])
                    return {'status': 'streaming', 'user_row_id': 101}
            result = submit_independent_prompt(store, admission, session_id, 'request-123', runtime, 'hello', Transport().call)
            self.assertTrue(result['result_verified'])
            self.assertTrue(result['answer_recorded'])
            self.assertEqual(result['history_state'], 'recorded')
            self.assertEqual([row['text'] for row in store.read_session_record(session_id)['messages']], ['hello', 'answer'])
            self.assertEqual(admission.begin_drain('b' * 32)['unresolved'], 1)

    def test_early_answer_record_failure_does_not_resubmit(self):
        with tempfile.TemporaryDirectory() as directory, closing(sqlite3.connect(':memory:')) as db:
            store = HermesSessionStore(Path(directory))
            session_id, runtime, epoch = 'c' * 32, '12345678', 'e' * 32
            store.create_session_record(session_id)
            store.begin_independent_session_binding(session_id, 'create-123')
            store.attach_independent_session(session_id, 'create-123', '20261216_123456_abcdef')
            admission, journal = IndependentAdmission(db), IndependentEventJournal(db)
            calls = []
            class Transport:
                def current_epoch(self): return epoch
                def owns_runtime_session(self, *args): return True
                def call(self, method, params):
                    calls.append(method)
                    journal.append(runtime, epoch, [{'session_id': runtime, 'seq': 1, 'type': 'message.complete',
                        'payload': {'status': 'complete', 'text': 'answer', 'persisted_turn': {'complete': True,
                        'user_row_id': 101, 'final_assistant_row_id': 102, 'row_ids': [101, 102]}}}])
                    return {'status': 'streaming', 'user_row_id': 101}
            args = (store, admission, session_id, 'request-123', runtime, 'hello', Transport().call)
            with patch('workflow.domains.hermes_agent.independent_history.record_verified_answer', side_effect=OSError('sync failed')):
                result = submit_independent_prompt(*args)
            self.assertEqual((result['state'], result['history_state']), ('accepted', 'unconfirmed'))
            self.assertFalse(result['answer_recorded'])
            self.assertTrue(submit_independent_prompt(*args)['duplicate'])
            self.assertEqual(calls, ['prompt.submit'])
            from workflow.domains.hermes_agent.independent_history import record_verified_answer
            self.assertEqual(record_verified_answer(store, admission, journal, session_id, 'request-123')['state'], 'recorded')

    def test_prompt_admission_prevents_duplicate_and_changed_input(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HermesSessionStore(Path(directory))
            session_id = 'c' * 32
            store.create_session_record(session_id)
            store.begin_independent_session_binding(session_id, 'create-123')
            store.attach_independent_session(session_id, 'create-123', '20261216_123456_abcdef')
            db = sqlite3.connect(':memory:')
            self.addCleanup(db.close)
            admission = IndependentAdmission(db)
            calls = []
            class Transport:
                def current_epoch(self):
                    return 'e' * 32
                def owns_runtime_session(self, session, stored, runtime):
                    return (session, stored, runtime) == (session_id, '20261216_123456_abcdef', '12345678')
                def call(self, method, params):
                    calls.append((method, params))
                    return {'status': 'streaming', 'user_row_id': 101}
            transport = Transport()
            args = (store, admission, session_id, 'request-123', '12345678', '안녕하세요', transport.call)
            self.assertEqual(submit_independent_prompt(*args)['state'], 'accepted')
            self.assertTrue(submit_independent_prompt(*args)['duplicate'])
            self.assertEqual(len(calls), 1)
            with self.assertRaises(AdmissionConflict):
                submit_independent_prompt(store, admission, session_id, 'request-123', '12345678', '다른 내용', transport.call)
            with self.assertRaises(ValueError):
                submit_independent_prompt(store, admission, session_id, 'request-456', '87654321', '안녕하세요', transport.call)
            self.assertEqual(admission.begin_drain('b' * 32)['unresolved'], 1)

    def test_prompt_response_loss_blocks_drain_without_resending(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HermesSessionStore(Path(directory))
            session_id = 'd' * 32
            store.create_session_record(session_id)
            store.begin_independent_session_binding(session_id, 'create-123')
            store.attach_independent_session(session_id, 'create-123', '20261216_123456_abcdef')
            db = sqlite3.connect(':memory:')
            self.addCleanup(db.close)
            admission = IndependentAdmission(db)
            calls = []
            class Transport:
                def current_epoch(self):
                    return 'e' * 32
                def owns_runtime_session(self, session, stored, runtime):
                    return (session, stored, runtime) == (session_id, '20261216_123456_abcdef', '12345678')
                def call(self, method, params):
                    calls.append(method)
                    raise TimeoutError()
            args = (store, admission, session_id, 'request-123', '12345678', 'hello', Transport().call)
            self.assertEqual(submit_independent_prompt(*args)['state'], 'unknown')
            self.assertTrue(submit_independent_prompt(*args)['duplicate'])
            self.assertEqual(calls, ['prompt.submit'])
            self.assertEqual(admission.begin_drain('b' * 32)['unresolved'], 1)

    def test_session_adapter_uses_rpc_transport_and_preserves_ready_event(self):
        class Socket:
            def __init__(self):
                self.frames = queue.Queue()
                self.frames.put(json.dumps({'jsonrpc': '2.0', 'method': 'event',
                                            'params': {'type': 'gateway.ready', 'payload': {'replay_epoch': 'e' * 32}}}))
            def send(self, raw):
                request = json.loads(raw)
                self.frames.put(json.dumps({'jsonrpc': '2.0', 'id': request['id'], 'result': {
                    'session_id': '12345678', 'stored_session_id': '20261216_123456_abcdef'}}))
            def recv(self):
                frame = self.frames.get(timeout=5)
                if frame is None:
                    raise EOFError()
                return frame
            def close(self):
                self.frames.put(None)
        with tempfile.TemporaryDirectory() as directory:
            store = HermesSessionStore(Path(directory))
            session_id = 'a' * 32
            store.create_session_record(session_id)
            events = []
            rpc = IndependentRPC(Socket(), events.append)
            try:
                result = create_independent_session(store, session_id, 'request-123', rpc.call)
                self.assertEqual(result['runtime_session_id'], '12345678')
                self.assertTrue(rpc.owns_runtime_session(session_id, result['stored_session_id'], '12345678'))
                self.assertFalse(rpc.owns_runtime_session('b' * 32, result['stored_session_id'], '12345678'))
                self.assertEqual(events[0]['params']['type'], 'gateway.ready')
                self.assertEqual(store.read_session_record(session_id)['independent_hermes_binding']['stored_session_id'],
                                 '20261216_123456_abcdef')
            finally:
                rpc.close()
            self.assertFalse(rpc.owns_runtime_session(session_id, result['stored_session_id'], '12345678'))

    def test_creates_once_and_returns_existing_binding(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HermesSessionStore(Path(directory))
            session_id = 'a' * 32
            store.create_session_record(session_id)
            calls = []
            def rpc(method, params):
                calls.append((method, params))
                return {'session_id': '12345678', 'stored_session_id': '20261216_123456_abcdef'}
            result = create_independent_session(store, session_id, 'request-123', rpc)
            self.assertEqual(result['state'], 'attached')
            self.assertEqual(result['runtime_session_id'], '12345678')
            self.assertEqual(calls[0][0], 'session.create')
            self.assertTrue(calls[0][1]['idempotency_key'].startswith('slime-'))
            repeated = create_independent_session(store, session_id, 'request-123', rpc)
            self.assertTrue(repeated['duplicate'])
            self.assertTrue(repeated['resume_required'])
            self.assertNotIn('runtime_session_id', repeated)
            self.assertEqual(len(calls), 1)

    def test_unconfirmed_response_is_not_retried_after_reopen(self):
        for response in (TimeoutError(), {}, {'stored_session_id': '../invalid', 'session_id': '12345678'},
                         {'stored_session_id': '20261216_123456_abcdef'},
                         {'stored_session_id': '20261216_123456_abcdef', 'session_id': '../invalid'}):
            with self.subTest(response=response), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                store = HermesSessionStore(root)
                session_id = 'b' * 32
                store.create_session_record(session_id)
                calls = []
                def rpc(method, params):
                    calls.append(method)
                    if isinstance(response, Exception):
                        raise response
                    return response
                result = create_independent_session(store, session_id, 'request-123', rpc)
                self.assertEqual(result['state'], 'pending')
                result = create_independent_session(HermesSessionStore(root), session_id, 'request-123', rpc)
                self.assertTrue(result['duplicate'])
                self.assertEqual(calls, ['session.create'])
