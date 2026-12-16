import tempfile
import unittest
from pathlib import Path

from workflow.domains.hermes_agent.live_instruction_store import transition
from workflow.tests.hermes_session_fixtures import seed_session_fields
from workflow.domains.hermes_agent.session_store import HermesSessionStore


class LiveInstructionStoreTests(unittest.TestCase):
    def test_uncertain_delivery_cannot_return_to_pending(self):
        with tempfile.TemporaryDirectory() as root:
            store = HermesSessionStore(Path(root))
            session = 'a' * 32
            store.create_session_record(session)
            seed_session_fields(store, session, live_instructions=[{
                'request_id': 'instruction_1', 'state': 'delivering',
            }])
            transition(store, session, 'instruction_1', 'delivering', 'unknown')
            with self.assertRaises(ValueError):
                transition(store, session, 'instruction_1', 'unknown', 'pending')
            recovered = HermesSessionStore(Path(root)).read_session_record(session)
            self.assertEqual(recovered['live_instructions'][0]['state'], 'unknown')
