"""Exercise the actual Codex CLI, stdio server and launcher using temporary user settings."""
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import tomllib
import unittest

from workflow.common import mcp_deployment as deployment


class DeploymentTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.env = {**os.environ, 'CODEX_HOME': str(self.home)}
        self.config = self.home / 'config.toml'
        self.config.write_text('[mcp_servers.other]\ncommand = "/bin/true"\n')

    def launch(self, *args, success=True):
        result = subprocess.run([str(deployment.ROOT/'scripts/workflow.sh'), 'mcp', *args],
                                env=self.env, text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_disabled_tool_overrides_allowlist_and_empty_allowlist_denies_all(self):
        name = 'list_hermes_document_relations'
        self.assertTrue(deployment._tool_enabled(name, {name}, {}))
        self.assertFalse(deployment._tool_enabled(name, set(), {}))
        self.assertFalse(deployment._tool_enabled(name, {name}, {'enabled_tools': []}))
        filters = {'enabled_tools': [name], 'disabled_tools': [name]}
        self.assertFalse(deployment._tool_enabled(name, {name}, filters))

    def test_register_and_replace(self):
        self.launch('register')
        original = self.config.read_bytes()
        self.launch('register')
        self.assertEqual(hashlib.sha256(original).digest(), hashlib.sha256(self.config.read_bytes()).digest())
        previous = original.decode().replace(str(deployment.ROOT), '/old checkout').replace(
            '[mcp_servers.slime-hermes]', '[mcp_servers.slime-hermes]\ntool_timeout_sec = 72\ndisabled_tools = ["unused"]')
        self.config.write_text(previous)
        self.assertIn('등록 경로', self.launch('doctor', success=False))
        self.assertIn('--replace', self.launch('register', success=False))
        self.assertEqual(self.config.read_text(), previous)
        self.launch('register', '--replace')
        expected = tomllib.loads(previous)
        expected['mcp_servers'][deployment.NAME].update(command=str(deployment.PYTHON), args=[str(deployment.SERVER)])
        self.assertEqual(tomllib.loads(self.config.read_text()), expected)

    def test_doctor_reads_empty_relations_and_reports_gateway_failure(self):
        calls = []

        class Gateway(BaseHTTPRequestHandler):
            def do_POST(handler):
                calls.append((handler.path, json.loads(handler.rfile.read(int(handler.headers['Content-Length'])))))
                handler.send_response(200)
                handler.end_headers()
                handler.wfile.write(b'{"items":[],"next_offset":null}')

            def log_message(handler, *args):
                pass

        self.launch('register')
        with HTTPServer(('127.0.0.1', 0), Gateway) as server:
            with self.config.open('a') as stream:
                stream.write(f'\n[mcp_servers.slime-hermes.env]\nSLIME_MANAGEMENT_GATEWAY_URL = "http://127.0.0.1:{server.server_port}"\n')
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                self.assertIn('게이트웨이 문서 관계 조회 0', self.launch('doctor'))
            finally:
                server.shutdown()
                thread.join()
        self.assertEqual(calls, [('/management/command', {'service':'hermes-agent','command':'hermes-relation-list','payload':{'offset':0}})])
        self.assertIn('게이트웨이 문서 관계 조회 실패', self.launch('doctor', success=False))

    def test_server_start_failure(self):
        record = {'transport': {'command':'/bin/false','args':[]}}
        result = subprocess.run([str(deployment.PYTHON), str(Path(deployment.__file__))],
                                input=json.dumps(record), env=self.env, text=True, capture_output=True, timeout=15)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('MCP 서버 시작 실패', result.stderr)
