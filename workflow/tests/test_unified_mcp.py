from pathlib import Path
import io
import base64
from tempfile import TemporaryDirectory
from uuid import uuid4
import json
import os
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp'))
from unified_server import unified_mcp_server, hermes_mcp_server, hub_mcp
import agent_hub_server
import hermes_server
from workflow.domains.hermes_agent import report_review
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


class UnifiedMCPTest(unittest.IsolatedAsyncioTestCase):
    def test_hermes_identity_is_forwarded_to_agent_hub(self):
        response = io.BytesIO(b'{"ok":true}')
        with patch.dict(os.environ, {'AGENT_HUB_AGENT': 'hermes'}), \
             patch.object(agent_hub_server.urllib.request, 'build_opener') as opener:
            opener.return_value.open.return_value = response
            agent_hub_server.call_gateway('hub_status', {})
        request = opener.return_value.open.call_args.args[0]
        body = json.loads(request.data)
        self.assertEqual(body['service'], 'agent-hub')
        self.assertEqual(body['payload']['agent'], 'hermes')

    async def test_all_schemas_and_permission_annotations_are_preserved(self):
        original = {}
        for source in (hermes_mcp_server, hub_mcp):
            for tool in await source.list_tools():
                self.assertNotIn(tool.name, original)
                original[tool.name] = tool.model_dump(exclude_none=True)
        actual = {tool.name: tool.model_dump(exclude_none=True) for tool in await unified_mcp_server.list_tools()}
        self.assertEqual(actual, original)
        self.assertIn('hub_status', actual)
        self.assertIn('submit_hermes_coding_task', actual)

    async def test_both_legacy_stdio_paths_expose_unified_tools(self):
        python = ROOT / '.local/hermes-mcp/bin/python'
        env = os.environ.copy(); env['AGENT_HUB_AGENT'] = 'codex'
        for filename in ('hermes_server.py', 'agent_hub_server.py'):
            params = StdioServerParameters(command=str(python), args=[str(ROOT / 'mcp' / filename)], env=env)
            async with stdio_client(params) as streams, ClientSession(*streams) as session:
                await session.initialize()
                tools = {tool.name for tool in (await session.list_tools()).tools}
                self.assertIn('hub_status', tools)
                self.assertIn('submit_hermes_coding_task', tools)

class ReportReviewMcpTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary_review_root = Path(self.enterContext(TemporaryDirectory()))
        self.review_database_path = temporary_review_root / 'reviews.sqlite3'
        self.comparison_image_root = temporary_review_root / 'comparisons'
        self.enterContext(patch.object(report_review, 'COMPARISON_ROOT', self.comparison_image_root))
        self.enterContext(patch.object(hermes_server, 'call_hermes_management_gateway',
                                       side_effect=self.execute_report_command))
        self.current_report_id = 'sample-r1'
        self.execute_report_command('hermes-report-create', dict(
            report_id=self.current_report_id, title='문항 검수', html='본문', notify_thread_id=str(uuid4()),
            items=[dict(id='art', question='그림', choices=[
                dict(id='adopt', label='채택', decision='approved'),
                dict(id='revise', label='수정', decision='rejected')]),
                dict(id='other', question='다른 문항'), dict(id='later', question='보류')]))

    def execute_report_command(self, gateway_command_name, gateway_payload_record):
        return report_review.execute_review(gateway_command_name, gateway_payload_record, self.review_database_path)

    def get_report_item(self, current_item_id):
        return json.loads(hermes_server.read_review_item(self.current_report_id, current_item_id)[0].text)

    def test_preview_hold_and_atomic_confirmation(self):
        report = self.current_report_id
        approvals = [dict(id='art', decision='approved', choice_id='adopt',
                          review_token=self.get_report_item('art')['review_token']),
                     dict(id='other', decision='rejected', review_token=self.get_report_item('other')['review_token']),
                     dict(id='later', decision='hold', review_token=self.get_report_item('later')['review_token'])]
        self.assertFalse(hermes_server.answer_review_report(report, approvals)['confirmed'])
        self.assertFalse(hermes_server.answer_review_report(report, approvals[2:], True)['confirmed'])
        self.assertEqual(len(hermes_server.get_review_report(report, True)['items']), 3)
        with self.assertRaisesRegex(hermes_server.ToolError, '선택지'):
            hermes_server.answer_review_report(report, [approvals[1], dict(approvals[0], choice_id='revise')], True)
        self.assertEqual(hermes_server.review_delivery_status(report)['notifications'], [])
        result = hermes_server.answer_review_report(report, approvals, True)
        self.assertEqual(result['held'], ['later'])
        self.assertEqual([row['status'] for row in result['items']], ['approved', 'rejected'])
        self.assertEqual(result['items'][0]['choice_id'], 'adopt')
        self.assertEqual([i['id'] for i in hermes_server.get_review_report(report, True)['items']], ['later'])
        self.assertEqual(len(hermes_server.list_review_reports(True)['reports']), 1)
        with self.assertRaisesRegex(hermes_server.ToolError, '미응답'):
            hermes_server.answer_review_report(report, approvals, True)
        notifications = hermes_server.review_delivery_status(report)['notifications']
        self.assertEqual(len(notifications), 1)
        self.assertEqual((notifications[0]['approved_count'], notifications[0]['rejected_count']), (1, 1))

    def test_memo_revision_prevents_approval_after_an_edit(self):
        report = self.current_report_id
        answer = dict(id='other', decision='approved', review_token=self.get_report_item('other')['review_token'])
        hermes_server.save_review_memo(report, 'other', '재검토', 0)
        with self.assertRaisesRegex(hermes_server.ToolError, '메모'):
            hermes_server.save_review_memo(report, 'other', '덮어쓰기', 0)
        with self.assertRaisesRegex(hermes_server.ToolError, '변경'):
            hermes_server.answer_review_report(report, [answer], True)
        self.assertEqual(self.get_report_item('other')['item']['memo'], '재검토')
        self.assertEqual(self.get_report_item('other')['item']['status'], 'pending')
        with self.assertRaisesRegex(hermes_server.ToolError, 'answer_review_report'):
            hermes_server.execute_management_gateway_command('hermes-agent', 'hermes-report-answer', {})

    async def test_image_blocks_and_stale_attachment(self):
        report = self.current_report_id
        root = self.comparison_image_root / report / 'art'
        root.mkdir(parents=True)
        black_pixel_webp = base64.b64decode('UklGRhoAAABXRUJQVlA4TA4AAAAvAAAAAAcQEf0PRET/Aw==')
        for filename in ('before.webp', 'after.webp', 'reference.webp'):
            (root / filename).write_bytes(black_pixel_webp)
        response = await unified_mcp_server.call_tool('read_review_item', dict(report_id=report, item_id='art'))
        self.assertEqual([b.type for b in response.content], ['text', 'text', 'image', 'text', 'image', 'text', 'image'])
        self.assertEqual([b.text for b in response.content[1::2]], ['before', 'after', 'reference'])
        self.assertEqual(base64.b64decode(response.content[2].data), black_pixel_webp)
        answer = dict(id='art', decision='approved', choice_id='adopt',
                      review_token=json.loads(response.content[0].text)['review_token'])
        (root / 'reference.webp').unlink()
        with self.assertRaisesRegex(hermes_server.ToolError, '변경'):
            hermes_server.answer_review_report(report, [answer], True)
        (root / 'after.webp').unlink()
        answer['review_token'] = self.get_report_item('art')['review_token']
        with self.assertRaisesRegex(hermes_server.ToolError, '비교 그림'):
            hermes_server.answer_review_report(report, [answer], True)
        self.assertEqual(self.get_report_item('art')['item']['status'], 'pending')


if __name__ == '__main__': unittest.main()
