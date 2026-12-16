"""독립 Hermes용 MCP의 실제 stdio 등록 범위 검사."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class HermesReadonlyMCPTests(unittest.TestCase):
    def test_isolated_hermes_mcp_queries_existing_service(self):
        self._check_isolated_mcp(live_gateway=False)

    @unittest.skipUnless(os.environ.get('SLIME_TEST_LIVE_GATEWAY') == '1', '실제 게이트웨이 조회를 명시한 경우에만 실행')
    def test_isolated_hermes_mcp_queries_live_gateway(self):
        self._check_isolated_mcp(live_gateway=True)

    def _check_isolated_mcp(self, *, live_gateway):
        from workflow.domains.hermes_agent.independent_config_snapshot import open_sealed_config
        from workflow.domains.hermes_agent.independent_prepare import inspect_bubblewrap
        from workflow.domains.hermes_agent.independent_sandbox_command import build_sandbox_command
        from workflow.domains.hermes_agent.readonly_mcp_bridge import open_readonly_bridge, gateway_readonly_dispatch, gateway_inprocess_readonly_dispatch
        from workflow.domains.hermes_agent.service import HermesServiceManager
        from workflow.common.management_environment import DEFAULT_GATEWAY_ADDRESS
        import shutil
        import socket
        if not shutil.which('bwrap') or inspect_bubblewrap()['state'] != 'available':
            self.skipTest('현재 테스트 환경에서 bubblewrap을 사용할 수 없습니다.')
        root = Path(__file__).resolve().parents[2]
        runtime = root / '.local/hermes-agent-runtime'
        environment = root / '.local/hermes-independent/venv'
        if not (environment / 'bin/python').is_file():
            self.skipTest('독립 Hermes Python 환경이 없습니다.')
        program = r'''
import json
from tools.mcp_tool_discovery import register_mcp_servers
from tools.mcp_tool_handlers import _make_tool_handler
from tools.mcp_tool_lifecycle import shutdown_mcp_servers
try:
    names = register_mcp_servers({'slime-readonly': {'command': '/runtime/.venv/bin/python',
                                'args': ['/control/slime-readonly-server.py']}})
    assert 'mcp__slime_readonly__search_management_services' in names, names
    handler = _make_tool_handler('slime-readonly', 'search_management_services', 20)
    response = json.loads(handler({'query': 'hermes', 'limit': 1}))
    result = response['result']
    if isinstance(result, str): result = json.loads(result)
    assert result['total'] >= 1, response
finally:
    shutdown_mcp_servers()
'''
        with tempfile.TemporaryDirectory(prefix='hermes-mcp-isolated-') as directory:
            bridge_directory = Path(directory) / 'readonly'
            bridge_directory.mkdir(mode=0o700)
            if live_gateway:
                dispatch = gateway_readonly_dispatch(DEFAULT_GATEWAY_ADDRESS)
            else:
                manager = HermesServiceManager(Path(directory) / 'jobs', Path(directory) / 'sessions')
                dispatch = gateway_inprocess_readonly_dispatch({'hermes-agent': manager.handle_hermes_request}, 8771)
            with open_readonly_bridge(bridge_directory, dispatch) as path:
                home = Path(directory) / 'home'
                home.mkdir(mode=0o700)
                (home / 'config.yaml').write_text('''desktop: {auto_continue: {enabled: false}}
mcp_servers:
  slime-readonly:
    enabled: true
    command: /runtime/.venv/bin/python
    args: [/control/slime-readonly-server.py]
''')
                config_fd = open_sealed_config(home)
                read_fd, write_fd = os.pipe()
                try:
                    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as provision:
                        provision_path = Path(directory) / 'provision.sock'
                        provision.bind(str(provision_path))
                        provision_path.chmod(0o600)
                        command = build_sandbox_command(runtime, environment, home, provision_path, config_fd, write_fd,
                                                        readonly_bridge=path)
                        command[-1:] = ['-c', program]
                        result = subprocess.run(command, pass_fds=(config_fd, write_fd), capture_output=True, text=True, timeout=40)
                finally:
                    os.close(config_fd)
                    os.close(read_fd)
                    os.close(write_fd)
        self.assertEqual(result.returncode, 0, result.stderr[-4000:])

    def test_separate_hermes_environment_discovers_readonly_mcp(self):
        root = Path(__file__).resolve().parents[2]
        runtime = root / '.local/hermes-agent-runtime'
        python = root / '.local/hermes-independent/venv/bin/python'
        if not python.is_file():
            self.skipTest('독립 Hermes Python 환경이 없습니다.')
        script = r'''
import sys
from tools.mcp_tool_discovery import register_mcp_servers
from tools.mcp_tool_lifecycle import shutdown_mcp_servers
try:
    names = register_mcp_servers({'slime-readonly': {'command': sys.executable, 'args': [sys.argv[1]]}})
    expected = {'list_management_services', 'search_management_services', 'read_world_map', 'search_expression_presets',
                'list_resources', 'read_resource', 'list_prompts', 'get_prompt'}
    assert set(names) == {'mcp__slime_readonly__' + name for name in expected}, names
finally:
    shutdown_mcp_servers()
'''
        with tempfile.TemporaryDirectory(prefix='hermes-independent-contract-') as directory:
            env = dict(os.environ, HOME=directory, HERMES_HOME=str(Path(directory) / 'hermes'),
                       PYTHONDONTWRITEBYTECODE='1')
            result = subprocess.run([str(python), '-c', script, str(root / 'mcp/hermes_readonly_server.py')],
                                    cwd=runtime, env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-4000:])

    def test_stdio_query_crosses_socket_to_existing_service(self):
        from workflow.domains.hermes_agent.readonly_mcp_bridge import open_readonly_bridge
        from workflow.domains.hermes_agent.service import HermesServiceManager

        root = Path(__file__).resolve().parents[2]
        python = root / '.local/hermes-mcp/bin/python'
        if not python.is_file():
            self.skipTest('Hermes MCP 런타임이 없습니다.')
        script = r'''
import asyncio, json, os, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
bootstrap = """import os, runpy, socket
original = socket.socket.connect
def connect(self, address):
    return original(self, os.environ['TEST_READONLY_SOCKET'] if address == '/control/readonly/slime-readonly.sock' else address)
socket.socket.connect = connect
runpy.run_path('mcp/hermes_readonly_server.py', run_name='__main__')
"""
async def main():
    parameters = StdioServerParameters(command=sys.executable, args=['-c', bootstrap], env=dict(os.environ))
    async with stdio_client(parameters) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            result = await session.call_tool('search_management_services', {'query': 'hermes', 'limit': 1})
            assert not result.is_error and json.loads(result.content[0].text)['total'] >= 1, result
            invalid = await session.call_tool('search_management_services', {'query': 'hermes', 'limit': 99999})
            assert invalid.is_error, invalid
asyncio.run(main())
'''
        with tempfile.TemporaryDirectory(prefix='hermes-mcp-query-') as directory:
            manager = HermesServiceManager(Path(directory) / 'jobs', Path(directory) / 'sessions')
            with open_readonly_bridge(directory, manager.execute_hermes_command) as path:
                env = dict(os.environ, TEST_READONLY_SOCKET=str(path), PYTHONDONTWRITEBYTECODE='1')
                result = subprocess.run([str(python), '-c', script], cwd=root, env=env,
                                        capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-4000:])

    def test_installed_hermes_discovers_readonly_stdio_with_test_dependencies(self):
        root = Path(__file__).resolve().parents[2]
        runtime = root / '.local/hermes-agent-runtime'
        python = runtime / '.venv/bin/python'
        mcp_python = root / '.local/hermes-mcp/bin/python'
        site = root / '.local/hermes-mcp/lib/python3.14/site-packages'
        if not python.is_file() or not mcp_python.is_file() or not site.is_dir():
            self.skipTest('Hermes 또는 MCP 실행 환경이 없습니다.')
        script = r'''
import sys
sys.path.append(sys.argv[1])  # 시험에서만 별도 MCP 환경을 노출한다.
from tools.mcp_tool_discovery import register_mcp_servers
from tools.mcp_tool_lifecycle import shutdown_mcp_servers
try:
    names = register_mcp_servers({'slime-readonly': {'command': sys.argv[2], 'args': [sys.argv[3]]}})
    expected = {'list_management_services', 'search_management_services', 'read_world_map', 'search_expression_presets',
                'list_resources', 'read_resource', 'list_prompts', 'get_prompt'}
    assert set(names) == {'mcp__slime_readonly__' + name for name in expected}, names
finally:
    shutdown_mcp_servers()
'''
        with tempfile.TemporaryDirectory(prefix='hermes-mcp-contract-') as directory:
            env = dict(os.environ, HOME=directory, HERMES_HOME=str(Path(directory) / 'hermes'),
                       PYTHONDONTWRITEBYTECODE='1')
            result = subprocess.run([str(python), '-c', script, str(site), str(mcp_python),
                                     str(root / 'mcp/hermes_readonly_server.py')], cwd=runtime, env=env,
                                    capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-4000:])

    def test_stdio_exposes_only_readonly_tools(self):
        root = Path(__file__).resolve().parents[2]
        python = root / '.local/hermes-mcp/bin/python'
        if not python.is_file():
            self.skipTest('Hermes MCP 런타임이 없습니다.')
        script = r'''
import asyncio
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    parameters = StdioServerParameters(command=sys.executable, args=['mcp/hermes_readonly_server.py'])
    async with stdio_client(parameters) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            tools = (await session.list_tools()).tools
            assert {tool.name for tool in tools} == {'list_management_services', 'search_management_services',
                'read_world_map', 'search_expression_presets'}
            assert all(tool.annotations.read_only_hint is True and tool.annotations.destructive_hint is False for tool in tools)
            assert not (await session.list_resources()).resources
            assert not (await session.list_prompts()).prompts
            result = await session.call_tool('execute_management_gateway_command', {'service': 'hermes-agent', 'command': 'hermes-submit', 'payload': {}})
            assert result.is_error
asyncio.run(main())
'''
        result = subprocess.run([str(python), '-c', script], cwd=root, env=dict(os.environ),
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-4000:])
