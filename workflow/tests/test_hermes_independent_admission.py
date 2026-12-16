import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from workflow.domains.hermes_agent.independent_admission import AdmissionConflict, IndependentAdmission
from workflow.domains.hermes_agent.independent_events import IndependentEventJournal


class IndependentAdmissionTests(unittest.TestCase):
    def test_cancel_drain_preserves_active_requests_and_rejects_started_retirement(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        gate = IndependentAdmission(db)
        gate.admit('a' * 32, 'request-123', 'a' * 64)
        gate.begin_drain('b' * 32)
        with self.assertRaises(AdmissionConflict):
            gate.cancel_drain('c' * 32)
        self.assertEqual(gate.cancel_drain('b' * 32), {'state': 'open', 'unresolved': 1})
        with self.assertRaises(AdmissionConflict):
            gate.admit('a' * 32, 'request-456', 'a' * 64)
        gate.admit('d' * 32, 'request-456', 'a' * 64)
        gate.begin_drain('c' * 32)
        db.execute('CREATE TABLE independent_retirement (drain_id TEXT PRIMARY KEY, state TEXT)')
        db.execute('INSERT INTO independent_retirement VALUES (?, ?)', ('c' * 32, 'committing'))
        db.commit()
        with self.assertRaises(AdmissionConflict):
            gate.cancel_drain('c' * 32)
        db.execute("UPDATE independent_retirement SET state='refused'")
        db.commit()
        self.assertEqual(gate.cancel_drain('c' * 32), {'state': 'open', 'unresolved': 2})

    def test_drain_survives_reopen_and_unknown_blocks_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'admission.sqlite3'
            first = sqlite3.connect(path)
            gate = IndependentAdmission(first)
            session, request, drain = 'a' * 32, 'request-123', 'b' * 32
            self.assertFalse(gate.admit(session, request, 'a' * 64)['duplicate'])
            gate.mark_unknown(session, request)
            self.assertEqual(gate.begin_drain(drain)['unresolved'], 1)
            self.assertEqual(gate.list_unresolved(drain)['items'], [{'session_id': session,
                'request_id': request, 'state': 'unknown', 'result_verified': False, 'interrupt_state': None}])
            with self.assertRaises(AdmissionConflict):
                gate.list_unresolved('c' * 32)
            first.close()
            second = sqlite3.connect(path)
            self.addCleanup(second.close)
            gate = IndependentAdmission(second)
            self.assertTrue(gate.admit(session, request, 'a' * 64)['duplicate'])
            with self.assertRaises(AdmissionConflict):
                gate.admit(session, 'request-456', 'a' * 64)
            with self.assertRaises(AdmissionConflict):
                gate.reopen(drain)
            gate.record_terminal(session, request, 'completed')
            self.assertTrue(gate.begin_drain(drain)['idle'])
            gate.reopen(drain)
            self.assertFalse(gate.admit(session, 'request-456', 'a' * 64)['duplicate'])

    def test_other_drain_and_terminal_change_are_rejected(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        gate = IndependentAdmission(db)
        session = 'a' * 32
        gate.admit(session, 'request-123', 'a' * 64)
        with self.assertRaises(AdmissionConflict):
            gate.admit(session, 'request-123', 'b' * 64)
        gate.record_terminal(session, 'request-123', 'failed')
        with self.assertRaises(AdmissionConflict):
            gate.record_terminal(session, 'request-123', 'completed')
        gate.begin_drain('b' * 32)
        with self.assertRaises(AdmissionConflict):
            gate.begin_drain('c' * 32)

    def test_drain_and_new_admission_are_serialized(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'admission.sqlite3'
            with sqlite3.connect(path) as db:
                IndependentAdmission(db)
            barrier = threading.Barrier(2)
            def admit():
                with sqlite3.connect(path) as db:
                    gate = IndependentAdmission(db)
                    barrier.wait()
                    try:
                        gate.admit('a' * 32, 'request-123', 'a' * 64)
                        return True
                    except AdmissionConflict:
                        return False
            def drain():
                with sqlite3.connect(path) as db:
                    gate = IndependentAdmission(db)
                    barrier.wait()
                    return gate.begin_drain('b' * 32)
            with ThreadPoolExecutor(max_workers=2) as pool:
                admission_future = pool.submit(admit)
                drain_future = pool.submit(drain)
                admitted, state = admission_future.result(), drain_future.result()
            self.assertEqual(state['unresolved'], 1 if admitted else 0)

    def test_previous_record_without_fingerprint_is_preserved_and_not_replayed(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('CREATE TABLE independent_admission (session_id TEXT, request_id TEXT, state TEXT, terminal_outcome TEXT, PRIMARY KEY(session_id, request_id))')
        db.execute('INSERT INTO independent_admission VALUES (?, ?, ?, NULL)', ('a' * 32, 'request-123', 'active'))
        db.commit()
        gate = IndependentAdmission(db)
        with self.assertRaises(AdmissionConflict):
            gate.admit('a' * 32, 'request-123', 'b' * 64)
        self.assertEqual(gate.begin_drain('c' * 32)['unresolved'], 1)

    def test_matching_success_does_not_prove_execution_has_stopped(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        gate, journal = IndependentAdmission(db), IndependentEventJournal(db)
        session, request, runtime, epoch = 'a' * 32, 'request-123', 'b' * 8, 'c' * 32
        gate.admit(session, request, 'd' * 64)
        with self.assertRaises(AdmissionConflict):
            gate.admit(session, 'request-456', 'e' * 64)
        gate.record_submit_receipt(session, request, runtime, 101, epoch)
        self.assertEqual(gate.reconcile_recorded_success(session, request)['result'], 'not_found')
        def event(seq, user, complete):
            return {'session_id': runtime, 'seq': seq, 'type': 'message.complete', 'payload': {
                'status': 'complete', 'persisted_turn': {'complete': complete,
                'user_row_id': user, 'final_assistant_row_id': 102, 'row_ids': [user, 102]}}}
        journal.append(runtime, epoch, [event(1, 999, True), event(2, 101, False), event(3, 101, True)])
        self.assertEqual(gate.reconcile_recorded_success(session, request)['result'], 'success_verified')
        for seq in (1, 2, 4):
            with self.subTest(seq=seq), self.assertRaises(AdmissionConflict):
                gate.verify_success_from_journal(session, request, epoch, seq)
        self.assertEqual(gate.begin_drain('f' * 32)['unresolved'], 1)
        self.assertFalse(gate.verify_success_from_journal(session, request, epoch, 3)['restart_safe'])
        self.assertTrue(gate.list_unresolved('f' * 32)['items'][0]['result_verified'])
        self.assertEqual(gate.begin_drain('f' * 32)['unresolved'], 1)
        # 원 서비스의 실행 종료를 별도로 확인한 뒤에만 종료 기록을 남긴다.
        gate.record_terminal(session, request, 'completed')
        self.assertTrue(gate.begin_drain('f' * 32)['idle'])
