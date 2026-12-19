import base64
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from workflow.common.management_gateway import execute_gateway_arguments
from workflow.common.minimax_image_client import prepare_image_request
from workflow.tests.test_hermes_mcp import hermes_module_value as mcp

GUIDE = 'building-structure-36'
DIGEST = 'a' * 64
SERVICE = 'minimax-h3-image'


def cli(operation, *args):
    with patch('workflow.common.management_gateway.execute_management_command', return_value={}) as send, \
            patch('sys.stdout', new=io.StringIO()):
        execute_gateway_arguments(SERVICE, [operation, *args])
        send.assert_called_once()
        return send.call_args.args[2]


class MiniMaxImageClientTests(unittest.TestCase):
    def test_preview_and_submit_match_mcp(self):
        guide = next(g for g in mcp.list_minimax_building_guides()['guides'] if g['id'] == GUIDE)
        self.assertEqual((guide['width'], guide['depth'], guide['entrance']), (4, 4, 'east'))
        args = ['--prompt', '공방', '--seed', '42', '--building-guide', GUIDE]
        preview = cli('preview', *args)
        submit = cli('generate', *args, '--detach', '--expected-prompt-sha256', DIGEST)
        self.assertEqual(submit, dict(preview, expected_prompt_sha256=DIGEST))
        with patch.object(mcp, 'send_gateway_command', return_value={}) as send:
            mcp.preview_minimax_building(GUIDE, '공방')
            send.assert_called_once_with(SERVICE, 'preview', preview, None)
            send.reset_mock()
            mcp.generate_minimax_building(GUIDE, '공방', DIGEST)
            send.assert_called_once_with(SERVICE, 'generate', submit, None)

    def test_json_round_trip_and_guide_first(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'input.json'
            original = cli('generate', '--prompt', '공방', '--detach')
            self.assertEqual(original['seed'], 251204)
            original['images'] = ['second']
            path.write_text(json.dumps(original))
            args = ['--payload-file', str(path), '--building-guide', GUIDE]
            preview = cli('preview', *args)
            self.assertEqual(preview, cli('generate', *args, '--detach'))
            self.assertTrue(base64.b64decode(preview['images'][0]).startswith(b'\x89PNG'))
            self.assertEqual(preview['images'][1], 'second')
            with self.assertRaises(ValueError):
                cli('generate', *args, '--seed', '0', '--detach')

    def test_invalid_inputs_do_not_submit(self):
        with patch.object(mcp, 'send_gateway_command') as send:
            with self.assertRaises(ValueError):
                mcp.generate_minimax_building('../other', '공방', DIGEST)
            with self.assertRaises(ValueError):
                mcp.generate_minimax_building(GUIDE, '공방', 'invalid')
            with self.assertRaises(ValueError):
                prepare_image_request({'images': ['a', 'b']}, GUIDE)
            with self.assertRaises(ValueError):
                prepare_image_request({'expected_prompt_sha256': 'b' * 64}, expected=DIGEST)
            send.assert_not_called()

    def test_status(self):
        with patch.object(mcp, 'send_gateway_command', return_value={}) as send:
            mcp.read_minimax_image_status()
            send.assert_called_once_with(SERVICE, 'active', {}, None)
            mcp.read_minimax_image_status('2026-12-18_21-12-03-c237a7aa')
            self.assertEqual(send.call_args.args[1], 'status')
