from contextlib import contextmanager
from pathlib import Path
import importlib.util
import asyncio
import os
import socket
import tempfile
import unittest
from unittest.mock import patch

from workflow.common import agent_hub_http_runtime as runtime


class TokenTest(unittest.TestCase):
    def test_separate_private_tokens_and_reuse(self):
        with tempfile.TemporaryDirectory() as d, patch.object(runtime, 'TOKEN_DIR', Path(d) / 'tokens'):
            one = runtime._token_file('codex')
            two = runtime._token_file('antigravity')
            self.assertEqual(one.stat().st_mode & 0o777, 0o600)
            self.assertNotEqual(one.read_text(), two.read_text())
            self.assertEqual(runtime._token_file('codex').read_text(), one.read_text())

    def test_reject_symlink_token(self):
        with tempfile.TemporaryDirectory() as d, patch.object(runtime, 'TOKEN_DIR', Path(d) / 'tokens'):
            runtime.TOKEN_DIR.mkdir(mode=0o700)
            (runtime.TOKEN_DIR / 'codex.token').symlink_to(Path(d) / 'elsewhere')
            with self.assertRaises(ValueError): runtime._token_file('codex')


    def test_runtime_can_restart_without_stranding_ports(self):
        with tempfile.TemporaryDirectory() as d, patch.object(runtime, 'TOKEN_DIR', Path(d) / 'tokens'):
            with socket.socket() as first, socket.socket() as second:
                first.bind(('127.0.0.1', 0)); second.bind(('127.0.0.1', 0))
                ports = [first.getsockname()[1], second.getsockname()[1]]
            env = {'SLIME_AGENT_HUB_CODEX_MCP_PORT': str(ports[0]),
                   'SLIME_AGENT_HUB_ANTIGRAVITY_MCP_PORT': str(ports[1])}
            with patch.dict(os.environ, env):
                for _ in range(2):
                    current = runtime.HubHttpRuntime(8771)
                    try:
                        self.assertEqual(set(current.start()), {'codex', 'antigravity'})
                        self.assertTrue(all(child.poll() is None for child in current.children))
                    finally:
                        current.close()
                    self.assertEqual(current.children, [])


    def test_fresh_http_sessions_after_runtime_restart(self):
        from mcp import ClientSession
        from mcp.client.streamable_http import streamable_http_client
        import httpx2

        async def check_connections(ports, tokens):
            for agent in ('codex', 'antigravity'):
                async with httpx2.AsyncClient(headers={'Authorization': 'Bearer ' + tokens[agent]}, timeout=10) as client:
                    async with streamable_http_client(f'http://127.0.0.1:{ports[agent]}/mcp', http_client=client) as streams:
                        async with ClientSession(streams[0], streams[1]) as session:
                            await session.initialize()
                            names = {tool.name for tool in (await session.list_tools()).tools}
                            self.assertIn('hub_status', names)
                            self.assertIn('list_hermes_generator_source_history', names)

        with tempfile.TemporaryDirectory() as d, patch.object(runtime, 'TOKEN_DIR', Path(d) / 'tokens'):
            with socket.socket() as first, socket.socket() as second:
                first.bind(('127.0.0.1', 0)); second.bind(('127.0.0.1', 0))
                port_values = [first.getsockname()[1], second.getsockname()[1]]
            env = {'SLIME_AGENT_HUB_CODEX_MCP_PORT': str(port_values[0]),
                   'SLIME_AGENT_HUB_ANTIGRAVITY_MCP_PORT': str(port_values[1])}
            with patch.dict(os.environ, env):
                first_runtime = runtime.HubHttpRuntime(8771)
                try:
                    ports = first_runtime.start()
                    tokens = {agent: (runtime.TOKEN_DIR / f'{agent}.token').read_text().strip() for agent in ports}
                    first_pids = [child.pid for child in first_runtime.children]
                    asyncio.run(check_connections(ports, tokens))
                finally:
                    first_runtime.close()
                second_runtime = runtime.HubHttpRuntime(8771)
                try:
                    self.assertEqual(second_runtime.start(), ports)
                    self.assertNotEqual([child.pid for child in second_runtime.children], first_pids)
                    self.assertEqual(tokens, {agent: (runtime.TOKEN_DIR / f'{agent}.token').read_text().strip() for agent in ports})
                    asyncio.run(check_connections(ports, tokens))
                finally:
                    second_runtime.close()


class GuardTest(unittest.IsolatedAsyncioTestCase):
    async def test_only_matching_token_and_loopback_are_accepted(self):
        path = Path(__file__).resolve().parents[2] / 'mcp/agent_hub_http.py'
        import sys
        sys.path.insert(0, str(path.parent))
        self.addCleanup(sys.path.remove, str(path.parent))
        spec = importlib.util.spec_from_file_location('agent_hub_http_test', path)
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        events=[]
        async def app(scope, receive, send): events.append('accepted')
        async def send(event): events.append(event)
        async def receive(): return {}
        guard=module.BearerGuard(app, 'test-token')
        for client, header in [('127.0.0.1', b'Bearer wrong'), ('192.0.2.1', b'Bearer test-token')]:
            events.clear()
            await guard({'type':'http','client':(client,1234),'headers':[(b'authorization',header)]},receive,send)
            self.assertEqual(events[0]['status'],401)
        events.clear()
        await guard({'type':'http','client':('127.0.0.1',1234),'headers':[(b'authorization',b'Bearer test-token')]},receive,send)
        self.assertEqual(events,['accepted'])

if __name__ == '__main__': unittest.main()
