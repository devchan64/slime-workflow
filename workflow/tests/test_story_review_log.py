import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow.common.story_review_log import APPEND, READ, review_command


class ReviewLogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / 'reviews').mkdir()
        (self.root / 'episodes').mkdir()
        (self.root / 'episodes/02-example.md').touch()
        self.query = {'episode': 'CS-GARAM-EP02'}
        self.payload = dict(self.query, source_hash=self.read()['source_hash'], note='장갑 확인')

    def read(self):
        return review_command(READ, self.query, root=self.root)

    def append(self, **changes):
        return review_command(APPEND, self.payload | changes, root=self.root)

    def test_stale_write_and_retry(self):
        first = self.append()
        with self.assertRaises(ValueError):
            self.append()
        self.assertEqual(self.read(), first)
        second = self.append(source_hash=first['source_hash'], note='견갑 확인')
        self.assertTrue(second['report'].startswith(first['report']))
        self.assertEqual(self.read()['report'].count('견갑 확인'), 1)

    def test_invalid_input(self):
        for changes in [dict(note=' '), dict(note='가'*16001), dict(path='/tmp'),
                        dict(episode='../02'), dict(episode='CS-GARAM-EP77')]:
            with self.assertRaises(ValueError):
                self.append(**changes)
        self.assertFalse(self.read()['report'])

    def test_failure_keeps_old_record(self):
        first = self.append()
        with patch.object(Path, 'replace', side_effect=OSError), self.assertRaises(OSError):
            self.append(source_hash=first['source_hash'])
        self.assertEqual(self.read(), first)
        self.assertEqual(len(list((self.root / 'reviews').iterdir())), 1)

    def test_mcp_and_cli_share_review_commands(self):
        from workflow.common.management_gateway import MANAGEMENT_SERVICE_COMMANDS
        from workflow.domains.hermes_agent.capabilities import list_hermes_capability_catalog
        from workflow.maintenance.check_hermes_mcp_coverage import inspect_hermes_mcp_command_coverage
        records = list_hermes_capability_catalog()['records']
        source = (Path(__file__).resolve().parents[2] / 'mcp/hermes_server.py').read_text()
        coverage = inspect_hermes_mcp_command_coverage(source, records)
        for name in (READ, APPEND):
            self.assertIn(name, MANAGEMENT_SERVICE_COMMANDS['hermes-agent'])
            self.assertNotIn(name, coverage['missing'])
            self.assertNotIn(name, coverage['unadvertised'])
        self.assertNotIn('read_hermes_story_review', coverage['unsafe_read_only'])
