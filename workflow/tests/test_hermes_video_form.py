import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow.common.management_gateway import MANAGEMENT_SERVICE_COMMANDS, resolve_management_command
from workflow.domains.hermes_agent.capabilities import HERMES_CAPABILITY_RECORDS
from workflow.domains.hermes_agent.service import HermesServiceManager
from workflow.domains.hermes_agent.session_store import HermesSessionStore
from workflow.tests.hermes_session_fixtures import seed_session_fields


class VideoFormTests(unittest.TestCase):
    def test_retired_form_writes_are_not_advertised(self):
        commands = MANAGEMENT_SERVICE_COMMANDS['hermes-agent']
        catalog = {row['command'] for row in HERMES_CAPABILITY_RECORDS}
        for command in ('hermes-video-form-save', 'hermes-video-form-submit'):
            self.assertNotIn(command, commands)
            self.assertNotIn(command, catalog)
            with self.assertRaisesRegex(ValueError, '폐기'):
                resolve_management_command('hermes-agent', command, {})
        for command in ('hermes-video-form-read', 'hermes-video-form-status'):
            self.assertIn(command, commands)
            self.assertIn(command, catalog)

    def test_read_existing_snapshot_and_receipt_without_resubmitting(self):
        with tempfile.TemporaryDirectory() as root:
            manager = HermesServiceManager(hermes_session_root=Path(root))
            store = HermesSessionStore(root)
            session, form = 'a' * 32, 'b' * 32
            store.create_session_record(session)
            snapshot = {'request': {'prompt': 'walk'}, 'video_info': None}
            path = Path(root) / 'form-snapshots' / f'{session}-{form}.json'
            path.parent.mkdir()
            path.write_text(json.dumps(snapshot))
            seed_session_fields(store, session, messages=[{
                'form_id': form, 'form_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                'role': 'user', 'text': 'Wan Fun Control 생성 폼',
            }])
            payload = {'session_id': session, 'form_id': form}
            self.assertEqual(manager.execute_hermes_command('hermes-video-form-read', payload),
                             {'form_id': form, **snapshot})
            request_id = 'vf_' + hashlib.sha256(f'{session}:{form}'.encode()).hexdigest()
            with patch('workflow.domains.hermes_agent.delegation_store.HermesDelegationStore') as receipts:
                read = receipts.return_value.read_service_delegation
                for state in ('accepted', 'unknown'):
                    read.return_value = {'state': state}
                    self.assertEqual(manager.execute_hermes_command('hermes-video-form-status', payload), read.return_value)
                    read.assert_called_with(request_id, 'wan22-fun-control')
            path.write_text('{}')
            with self.assertRaisesRegex(ValueError, '변경'):
                manager.execute_hermes_command('hermes-video-form-read', payload)
