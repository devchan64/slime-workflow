"""Lifecycle for the gateway-owned local Agent Hub MCP HTTP transports."""
from __future__ import annotations
import os
from pathlib import Path
import secrets
import socket
import stat
import subprocess
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
PYTHON = ROOT / '.local/hermes-mcp/bin/python'
SERVER = ROOT / 'mcp/agent_hub_http.py'
TOKEN_DIR = ROOT / '.local/agent-hub-http'


def _token_file(agent: str) -> Path:
    TOKEN_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = TOKEN_DIR.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError(f'MCP 토큰 디렉터리 권한을 확인하세요: {TOKEN_DIR}')
    path = TOKEN_DIR / (agent + '.token')
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
            raise ValueError(f'MCP 토큰 파일 권한을 확인하세요: {path}')
    else:
        with os.fdopen(fd, 'w', encoding='ascii') as token_file:
            token_file.write(secrets.token_urlsafe(48) + '\n')
    return path


class HubHttpRuntime:
    def __init__(self, gateway_port: int):
        self.gateway_port = gateway_port
        self.children = []

    def start(self):
        if not PYTHON.is_file():
            raise ValueError(f'MCP Python 환경이 없습니다: {PYTHON}')
        ports = {'codex': int(os.environ.get('SLIME_AGENT_HUB_CODEX_MCP_PORT', '8772')),
                 'antigravity': int(os.environ.get('SLIME_AGENT_HUB_ANTIGRAVITY_MCP_PORT', '8773'))}
        if len(set(ports.values())) != 2 or any(p < 1024 or p > 65535 or p == self.gateway_port for p in ports.values()):
            raise ValueError('Agent Hub MCP 포트 설정이 중복되었거나 올바르지 않습니다.')
        try:
            for agent, port in ports.items():
                token_path = _token_file(agent)
                env = os.environ.copy()
                env.update(AGENT_HUB_AGENT=agent, AGENT_HUB_HTTP_TOKEN_FILE=str(token_path),
                           AGENT_HUB_HTTP_PORT=str(port), AGENT_HUB_GATEWAY_PID=str(os.getpid()), SLIME_MANAGEMENT_GATEWAY_URL=f'http://127.0.0.1:{self.gateway_port}')
                with socket.socket() as listener:
                    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    listener.bind(('127.0.0.1', port))
                    listener.listen(128)
                    env['AGENT_HUB_HTTP_FD'] = str(listener.fileno())
                    child = subprocess.Popen([str(PYTHON), str(SERVER)], env=env, stdin=subprocess.DEVNULL,
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                             pass_fds=(listener.fileno(),))
                self.children.append(child)
                token = token_path.read_text(encoding='ascii').strip()
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    if child.poll() is not None:
                        raise RuntimeError(f'{agent} MCP 서버가 시작 중 종료되었습니다.')
                    request = urllib.request.Request(f'http://127.0.0.1:{port}/mcp', headers={'Authorization': 'Bearer ' + token})
                    try:
                        urllib.request.urlopen(request, timeout=.5).close()
                        break
                    except urllib.error.HTTPError as exc:
                        with exc:
                            if exc.code in (405, 406):
                                break
                    except (OSError, urllib.error.URLError):
                        pass
                    time.sleep(.1)
                else:
                    raise RuntimeError(f'{agent} MCP 서버 준비 시간 초과')
        except BaseException:
            self.close()
            raise
        return ports

    def close(self):
        for child in self.children:
            if child.poll() is None:
                child.terminate()
        for child in self.children:
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        self.children.clear()
