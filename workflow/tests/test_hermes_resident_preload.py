from workflow.tests.hermes_session_fixtures import stored_session
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow.domains.hermes_agent import resident_preload as preload


class ResidentPreloadTests(unittest.TestCase):
    def test_corrupt_policy_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'policy'
            with preload.locked_policy(root):
                (root / 'policy.json').write_text('{}')
            with self.assertRaises(ValueError):
                preload.read_policy(root)

    def test_explicit_release_and_start_update_existing_policy(self):
        from workflow.domains.hermes_agent.service import HermesServiceManager
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manager = HermesServiceManager(root / 'jobs', root / 'sessions')
            session = 'a' * 32
            stored_session(manager, {'session_id':session})
            with patch.object(preload, 'POLICY_ROOT', root / 'policy'), \
                 patch('workflow.domains.hermes_agent.service.validate_hermes_runtime_ready'), \
                 patch('workflow.domains.hermes_agent.resident_queue.ensure_session_resident', return_value={'state':'accepted','id':'resident_123'}), \
                 patch('workflow.domains.hermes_agent.resident_queue.request_resident_release', return_value={'state':'requested'}), \
                 patch('workflow.domains.hermes_agent.gpu_handoff_store.GpuHandoffStore.run_without_open_session_handoff', side_effect=lambda session, action: action()):
                manager.execute_hermes_command('hermes-resident-start', {'session_id':session,'request_id':'request_123'})
                manager.execute_hermes_command('hermes-resident-release', {'session_id':session,'resident_id':'resident_123','confirmed':True})
                with preload.locked_policy(root / 'policy') as policy:
                    self.assertFalse(preload.read_policy(policy)['enabled'])
                manager.execute_hermes_command('hermes-resident-start', {'session_id':session,'request_id':'request_456'})
                with preload.locked_policy(root / 'policy') as policy:
                    self.assertTrue(preload.read_policy(policy)['enabled'])

if __name__ == '__main__':
    unittest.main()
