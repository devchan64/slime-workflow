import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow.common import management_gateway as gateway


class VideoCliHistoryTagTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'request.json'
        self.send = self.enterContext(patch.object(gateway, 'execute_management_command', return_value={}))
        self.enterContext(patch('builtins.print'))

    def generate(self, service, fields, *options):
        self.path.write_text(json.dumps({'action': 'generate', **fields}))
        return gateway.execute_gateway_arguments(service, ['generate', '--payload-file', str(self.path), '--detach', *options])

    def test_rejects_missing_or_invalid_tag_before_submission(self):
        for service in ('minimax-h3-i2v', 'minimax-h3-ref2va'):
            for fields in ({}, {'tag': service}, {'history_tag': None}, {'history_tag': '  '},
                           {'history_tag': '두\n줄'}, {'history_tag': '가' * 81}):
                with self.subTest(service=service, fields=fields), self.assertRaises(ValueError):
                    self.generate(service, fields)
        self.send.assert_not_called()

    def test_submits_trimmed_tag_without_changing_prompt(self):
        for service in ('minimax-h3-i2v', 'minimax-h3-ref2va'):
            self.assertEqual(self.generate(service, {'history_tag': ' 걷기 ', 'prompt': 'walk'}), 0)
            self.assertEqual(self.send.call_args.args[2], {'action': 'generate', 'history_tag': '걷기', 'prompt': 'walk'})

    def test_cli_option_is_forwarded_as_history_tag(self):
        for service in ('minimax-h3-i2v', 'minimax-h3-ref2va'):
            self.assertEqual(self.generate(service, {}, '--tag', ' 독갓달팽이·대기 '), 0)
            self.assertEqual(self.send.call_args.args[2], {'action': 'generate', 'history_tag': '독갓달팽이·대기'})

    def test_conflicting_tags_do_not_submit(self):
        with self.assertRaises(ValueError):
            self.generate('minimax-h3-i2v', {'history_tag': '공격'}, '--tag', '피격')
        self.send.assert_not_called()
