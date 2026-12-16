import json
import sqlite3
import tempfile
import queue
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from workflow.domains.hermes_agent.independent_events import EventContinuityError, IndependentEventJournal, IndependentEventReceiver, replay_owned_session, replay_buffered_owned_session
from workflow.domains.hermes_agent.independent_rpc import IndependentRPC
from workflow.domains.hermes_agent.independent_admission import IndependentAdmission


class IndependentEventJournalTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.journal = IndependentEventJournal(self.db)
        self.sid, self.epoch = 'a' * 8, 'b' * 32

    def event(self, seq, text='x'):
        return {'session_id': self.sid, 'seq': seq, 'type': 'message.delta', 'payload': {'text': text}}

    def test_replay_deduplicates_and_updates_atomically(self):
        self.assertEqual(self.journal.append(self.sid, self.epoch, [self.event(1), self.event(2)])['last_seq'], 2)
        result = self.journal.append(self.sid, self.epoch, [self.event(2), self.event(3)])
        self.assertEqual(result, {'last_seq': 3, 'accepted': 1})
        self.assertEqual(self.db.execute('SELECT count(*) FROM hermes_event_record').fetchone()[0], 3)

    def test_gap_epoch_truncation_and_conflicting_duplicate_fail_closed(self):
        self.journal.append(self.sid, self.epoch, [self.event(1)])
        with self.assertRaises(EventContinuityError):
            self.journal.append(self.sid, self.epoch, [self.event(2), self.event(4)])
        self.assertEqual(self.db.execute('SELECT last_seq FROM hermes_event_cursor').fetchone()[0], 1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM hermes_event_record').fetchone()[0], 1)
        for epoch, events, truncated in [(self.epoch, [self.event(1, 'different')], False),
                                         ('c' * 32, [], False), (self.epoch, [], True)]:
            with self.subTest(epoch=epoch, truncated=truncated), self.assertRaises(EventContinuityError):
                self.journal.append(self.sid, epoch, events, truncated=truncated)

    def test_receiver_records_after_ready_and_rejects_gap(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'events.sqlite3'
            received = []
            def frame(params):
                return {'jsonrpc': '2.0', 'method': 'event', 'params': params}
            receiver = IndependentEventReceiver(lambda: sqlite3.connect(path), received.append)
            with self.assertRaises(EventContinuityError):
                receiver(frame(self.event(1)))
            receiver(frame({'type': 'gateway.ready', 'payload': {'replay_epoch': self.epoch}}))
            receiver(frame(self.event(1)))
            with self.assertRaises(EventContinuityError):
                receiver(frame(self.event(3)))
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute('SELECT last_seq FROM hermes_event_cursor').fetchone()[0], 1)
            self.assertEqual(len(received), 2)

    def test_replay_result_checks_latest_and_open_requests_atomically(self):
        self.journal.append(self.sid, self.epoch, [self.event(1)])
        replay = {'epoch': self.epoch, 'events': [self.event(2)], 'count': 1,
                  'latest_seq': 3, 'truncated': False, 'open_requests': []}
        with self.assertRaises(EventContinuityError):
            self.journal.apply_replay(self.sid, self.epoch, replay)
        self.assertEqual(self.db.execute('SELECT last_seq FROM hermes_event_cursor').fetchone()[0], 1)
        self.assertEqual(self.db.execute('SELECT count(*) FROM hermes_event_record').fetchone()[0], 1)
        replay['latest_seq'] = 2
        replay['open_requests'] = [{'id': 'unanswered'}]
        with self.assertRaises(EventContinuityError):
            self.journal.apply_replay(self.sid, self.epoch, replay)
        replay['open_requests'] = []
        self.assertEqual(self.journal.apply_replay(self.sid, self.epoch, replay)['last_seq'], 2)
        replay['epoch'] = 'c' * 32
        with self.assertRaises(EventContinuityError):
            self.journal.apply_replay(self.sid, self.epoch, replay)

    def test_replay_requires_unchanged_ownership(self):
        journal = self.journal
        sid, epoch = self.sid, self.epoch
        event = self.event(1)
        class RPC:
            owned = True
            def current_epoch(self):
                return epoch
            def owns_runtime_session(self, *args):
                return self.owned
            def call(self, method, params):
                self.owned = False
                return {'epoch': epoch, 'events': [event], 'count': 1,
                        'latest_seq': 1, 'truncated': False, 'open_requests': []}
        rpc = RPC()
        with self.assertRaises(EventContinuityError):
            replay_owned_session(journal, rpc, 's', 'stored', sid)
        self.assertIsNone(self.db.execute('SELECT last_seq FROM hermes_event_cursor').fetchone())

    def test_replay_buffers_live_events_until_gap_is_filled(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'events.sqlite3'
            received = []
            def frame(params):
                return {'jsonrpc': '2.0', 'method': 'event', 'params': params}
            def consume(item):
                received.append(item)
                if item['params'].get('seq') == 2:
                    receiver(frame(self.event(4)))
            receiver = IndependentEventReceiver(lambda: sqlite3.connect(path), consume)
            receiver(frame({'type': 'gateway.ready', 'payload': {'replay_epoch': self.epoch}}))
            receiver.hold_session(self.sid)
            sid, epoch = self.sid, self.epoch
            outer = self
            class RPC:
                closed = False
                def current_epoch(self):
                    return epoch
                def owns_runtime_session(self, *args):
                    return not self.closed
                def call(self, method, params):
                    receiver(frame(outer.event(2)))
                    receiver(frame(outer.event(3)))
                    return {'epoch': epoch, 'events': [outer.event(1), outer.event(2)],
                            'count': 2, 'latest_seq': 2, 'truncated': False, 'open_requests': []}
                def close(self):
                    self.closed = True
            rpc = RPC()
            rpc._on_event = receiver
            with sqlite3.connect(path) as db:
                journal = IndependentEventJournal(db)
                replay_buffered_owned_session(journal, rpc, receiver, 's', 'stored', sid)
                self.assertEqual(db.execute('SELECT last_seq FROM hermes_event_cursor').fetchone()[0], 4)
                delivered = []
                journal.deliver('history', sid, epoch, lambda item: delivered.append(item['params']['seq']))
                self.assertEqual(delivered, [1, 2, 3, 4])
            self.assertEqual([f['params']['seq'] for f in received if 'seq' in f['params']], [2, 3, 4])
            self.assertFalse(rpc.closed)

    def test_buffer_overflow_fails_closed(self):
        receiver = IndependentEventReceiver(lambda: sqlite3.connect(':memory:'), lambda frame: None)
        receiver.hold_session(self.sid)
        frame = {'jsonrpc': '2.0', 'method': 'event', 'params': self.event(1)}
        for _ in range(512):
            receiver(frame)
        with self.assertRaises(EventContinuityError):
            receiver(frame)
        with self.assertRaises(EventContinuityError):
            receiver.release_session(self.sid)

    def test_buffer_release_stops_when_ownership_is_lost(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'events.sqlite3'
            received = []
            receiver = IndependentEventReceiver(lambda: sqlite3.connect(path), received.append)
            def frame(params):
                return {'jsonrpc': '2.0', 'method': 'event', 'params': params}
            receiver(frame({'type': 'gateway.ready', 'payload': {'replay_epoch': self.epoch}}))
            receiver.hold_session(self.sid)
            receiver(frame(self.event(1)))
            epoch = self.epoch
            class RPC:
                checks = 0
                closed = False
                _on_event = receiver
                def current_epoch(self):
                    return epoch
                def owns_runtime_session(self, *args):
                    self.checks += 1
                    return self.checks <= 2
                def call(self, method, params):
                    return {'epoch': epoch, 'events': [], 'count': 0,
                            'latest_seq': 0, 'truncated': False, 'open_requests': []}
                def close(self):
                    self.closed = True
            rpc = RPC()
            with sqlite3.connect(path) as db:
                with self.assertRaises(EventContinuityError):
                    replay_buffered_owned_session(IndependentEventJournal(db), rpc, receiver, 's', 'stored', self.sid)
            self.assertTrue(rpc.closed)
            self.assertEqual(len(received), 1)

    def test_delivery_resumes_after_consumer_failure(self):
        self.journal.append(self.sid, self.epoch, [self.event(1), self.event(2), self.event(3)])
        seen = []
        def consume(frame):
            seq = frame['params']['seq']
            seen.append(seq)
            if seq == 2:
                raise RuntimeError('consumer failed')
        with self.assertRaises(RuntimeError):
            self.journal.deliver('history', self.sid, self.epoch, consume)
        self.assertEqual(seen, [1, 2])
        delivered = []
        result = self.journal.deliver('history', self.sid, self.epoch,
                                      lambda frame: delivered.append(frame['params']['seq']), limit=1)
        self.assertEqual((delivered, result['remaining']), ([2], True))
        self.journal.deliver('history', self.sid, self.epoch,
                             lambda frame: delivered.append(frame['params']['seq']))
        self.assertEqual(delivered, [2, 3])
        with self.assertRaises(EventContinuityError):
            self.journal.deliver('history', self.sid, 'c' * 32, lambda frame: None)

    def test_rpc_reader_persists_session_event_in_its_own_thread(self):
        class Socket:
            def __init__(self):
                self.frames = queue.Queue()
            def recv(self):
                item = self.frames.get(timeout=3)
                if item is None:
                    raise EOFError()
                return json.dumps(item)
            def close(self):
                self.frames.put(None)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'events.sqlite3'
            arrived = threading.Event()
            receiver = IndependentEventReceiver(lambda: sqlite3.connect(path),
                                                lambda frame: arrived.set() if frame['params']['type'] == 'message.delta' else None)
            socket = Socket()
            rpc = IndependentRPC(socket, receiver)
            try:
                socket.frames.put({'jsonrpc': '2.0', 'method': 'event', 'params': {
                    'type': 'gateway.ready', 'payload': {'replay_epoch': self.epoch}}})
                socket.frames.put({'jsonrpc': '2.0', 'method': 'event', 'params': self.event(1)})
                self.assertTrue(arrived.wait(2))
                with sqlite3.connect(path) as db:
                    self.assertEqual(db.execute('SELECT last_seq FROM hermes_event_cursor').fetchone()[0], 1)
            finally:
                rpc.close()

    def test_late_success_reconciles_only_matching_server_epoch(self):
        for server_epoch, matched in ((self.epoch, True), ('d' * 32, False)):
            with self.subTest(matched=matched), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'events.sqlite3'
                session_id, request_id = 'f' * 32, 'request-123'
                with sqlite3.connect(path) as db:
                    admission = IndependentAdmission(db)
                    admission.admit(session_id, request_id, 'a' * 64)
                    admission.record_submit_receipt(session_id, request_id, self.sid, 101, server_epoch)
                receiver = IndependentEventReceiver(lambda: sqlite3.connect(path), lambda frame: None)
                def frame(params):
                    return {'jsonrpc': '2.0', 'method': 'event', 'params': params}
                receiver(frame({'type': 'gateway.ready', 'payload': {'replay_epoch': self.epoch}}))
                receiver(frame({'session_id': self.sid, 'seq': 1, 'type': 'message.complete',
                    'payload': {'status': 'complete', 'persisted_turn': {'complete': True,
                    'user_row_id': 101, 'final_assistant_row_id': 102, 'row_ids': [101, 102]}}}))
                with sqlite3.connect(path) as db:
                    admission = IndependentAdmission(db)
                    admission.begin_drain('a' * 32)
                    item = admission.list_unresolved('a' * 32)['items'][0]
                    self.assertEqual(item['result_verified'], matched)
                    self.assertEqual(item['state'], 'active')

    def test_concurrent_receipt_and_event_reconcile(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'events.sqlite3'
            session, request = 'f' * 32, 'request-123'
            with sqlite3.connect(path) as db:
                admission = IndependentAdmission(db)
                IndependentEventJournal(db)
                admission.admit(session, request, 'a' * 64)
            receiver = IndependentEventReceiver(lambda: sqlite3.connect(path), lambda frame: None)
            receiver({'jsonrpc': '2.0', 'method': 'event', 'params': {
                'type': 'gateway.ready', 'payload': {'replay_epoch': self.epoch}}})
            frame = {'jsonrpc': '2.0', 'method': 'event', 'params': {
                'session_id': self.sid, 'seq': 1, 'type': 'message.complete',
                'payload': {'status': 'complete', 'persisted_turn': {'complete': True,
                'user_row_id': 101, 'final_assistant_row_id': 102, 'row_ids': [101, 102]}}}}
            barrier = threading.Barrier(2)
            def receipt():
                with sqlite3.connect(path) as db:
                    gate = IndependentAdmission(db)
                    barrier.wait()
                    gate.record_submit_receipt(session, request, self.sid, 101, self.epoch)
                    gate.reconcile_recorded_success(session, request)
            def event():
                barrier.wait()
                receiver(frame)
            with ThreadPoolExecutor(max_workers=2) as pool:
                first, second = pool.submit(receipt), pool.submit(event)
                first.result()
                second.result()
            with sqlite3.connect(path) as db:
                gate = IndependentAdmission(db)
                gate.begin_drain('a' * 32)
                item = gate.list_unresolved('a' * 32)['items'][0]
                self.assertTrue(item['result_verified'])
                self.assertEqual(item['state'], 'active')
