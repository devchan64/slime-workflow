import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow.domains.hermes_agent.chat_queue_store import enqueue, update
from workflow.domains.hermes_agent.service import HermesServiceManager
from workflow.domains.hermes_agent.session_store import HermesSessionStore
from workflow.tests.hermes_session_fixtures import seed_session_fields


class EditHoldTest(unittest.TestCase):
    def test_existing_edit_lock_blocks_dispatch_and_cancellation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = HermesSessionStore(root / 'sessions')
            session = 'a' * 32
            store.create_session_record(session)
            row = enqueue(store, session, 'request_123', '원래 내용', require_resident=True)['request']
            row.update(edit_token='b' * 32, revision=2)
            seed_session_fields(store, session, chat_queue=[row])
            manager = HermesServiceManager(root / 'jobs', root / 'sessions')
            with patch('workflow.domains.hermes_agent.resident_queue.find_session_resident') as find:
                self.assertIsNone(manager.dispatch_chat_queue(session))
                find.assert_not_called()
            with self.assertRaisesRegex(ValueError, '수정 중'):
                update(store, session, 'request_123', 2, cancel=True)
            self.assertEqual(store.read_session_record(session)['chat_queue'], [row])
