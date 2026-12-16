import tempfile
import unittest
from pathlib import Path

from workflow.domains.hermes_agent.session_store import HermesSessionStore


class IndependentSessionBindingTests(unittest.TestCase):
    def test_persists_intent_and_idempotent_binding(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            session_id = 'a' * 32
            store = HermesSessionStore(root)
            store.create_session_record(session_id)
            first = store.begin_independent_session_binding(session_id, 'request-123')
            self.assertFalse(first['duplicate'])
            reopened = HermesSessionStore(root)
            self.assertTrue(reopened.begin_independent_session_binding(session_id, 'request-123')['duplicate'])
            with self.assertRaises(ValueError):
                reopened.begin_independent_session_binding(session_id, 'request-456')
            stored = '20261216_123456_abcdef'
            self.assertFalse(reopened.attach_independent_session(session_id, 'request-123', stored)['duplicate'])
            self.assertTrue(store.attach_independent_session(session_id, 'request-123', stored)['duplicate'])
            with self.assertRaises(ValueError):
                store.attach_independent_session(session_id, 'request-123', '20261216_123456_123456')
            self.assertEqual(store.read_session_record(session_id)['independent_hermes_binding']['stored_session_id'], stored)

    def test_rejects_invalid_or_unstarted_binding(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HermesSessionStore(Path(directory))
            session_id = 'b' * 32
            store.create_session_record(session_id)
            with self.assertRaises(ValueError):
                store.attach_independent_session(session_id, 'request-123', '20261216_123456_abcdef')
            with self.assertRaises(ValueError):
                store.begin_independent_session_binding(session_id, '../bad')
            store.begin_independent_session_binding(session_id, 'request-123')
            with self.assertRaises(ValueError):
                store.attach_independent_session(session_id, 'request-123', '../outside')
            self.assertEqual(store.read_session_record(session_id)['independent_hermes_binding']['state'], 'pending')

    def test_stored_session_cannot_be_shared_with_active_or_archived_session(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = HermesSessionStore(root)
            first, second = 'a' * 32, 'b' * 32
            for session_id in (first, second):
                store.create_session_record(session_id)
                store.begin_independent_session_binding(session_id, 'request-123')
            stored = '20261216_123456_abcdef'
            store.attach_independent_session(first, 'request-123', stored)
            with self.assertRaises(ValueError):
                store.attach_independent_session(second, 'request-123', stored)
            (root / (first + '.json')).rename(root / (first + '.archived'))
            with self.assertRaises(ValueError):
                store.attach_independent_session(second, 'request-123', stored)
            self.assertEqual(store.read_session_record(second)['independent_hermes_binding']['state'], 'pending')

    def test_corrupt_existing_session_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = HermesSessionStore(root)
            session_id = 'b' * 32
            store.create_session_record(session_id)
            store.begin_independent_session_binding(session_id, 'request-123')
            (root / ('a' * 32 + '.json')).write_text('{broken')
            with self.assertRaises(ValueError):
                store.attach_independent_session(session_id, 'request-123', '20261216_123456_abcdef')
