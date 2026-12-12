"""Authenticated local HTTP transport for one Agent Hub identity."""
from __future__ import annotations
import hmac
import os
from pathlib import Path
import sys
import threading
import time
import signal

sys.path.insert(0, str(Path(__file__).resolve().parent))
from unified_server import unified_mcp_server
import uvicorn


class BearerGuard:
    def __init__(self, app, token: str):
        self.app = app
        self.token = token.encode('ascii')

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        headers = scope.get('headers', [])
        values = [v for k, v in headers if k.lower() == b'authorization']
        client = scope.get('client')
        if (not client or client[0] not in ('127.0.0.1', '::1') or len(values) != 1
                or not hmac.compare_digest(values[0], b'Bearer ' + self.token)):
            await send({'type': 'http.response.start', 'status': 401, 'headers': [(b'content-length', b'0')]})
            await send({'type': 'http.response.body', 'body': b''})
            return
        await self.app(scope, receive, send)


def main():
    agent = os.environ.get('AGENT_HUB_AGENT')
    if agent not in ('codex', 'antigravity'):
        raise SystemExit('AGENT_HUB_AGENT must be codex or antigravity')
    token_path = Path(os.environ['AGENT_HUB_HTTP_TOKEN_FILE'])
    token = token_path.read_text(encoding='ascii').strip()
    if len(token) < 40:
        raise SystemExit('Invalid MCP bearer token')
    port = int(os.environ['AGENT_HUB_HTTP_PORT'])
    parent_pid = int(os.environ['AGENT_HUB_GATEWAY_PID'])
    def stop_if_parent_exits():
        while os.getppid() == parent_pid:
            time.sleep(2)
        os.kill(os.getpid(), signal.SIGTERM)
    threading.Thread(target=stop_if_parent_exits, daemon=True).start()
    app = unified_mcp_server.streamable_http_app(host='127.0.0.1', streamable_http_path='/mcp')
    uvicorn.run(BearerGuard(app, token), fd=int(os.environ['AGENT_HUB_HTTP_FD']), log_level='warning', access_log=False)

if __name__ == '__main__':
    main()
