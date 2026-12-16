from contextlib import AsyncExitStack
from pathlib import Path
import asyncio
import importlib
import io
import json
import os
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp'))
from unified_server import unified_mcp_server, hermes_mcp_server, hub_mcp
import agent_hub_server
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

if __name__ == '__main__': unittest.main()
