"""격리 내부 실험용 Hermes ASGI 실행기. 운영 게이트웨이에는 연결하지 않는다.

호출자는 신뢰할 수 있는 격리, 고정 소스·설정·HERMES_HOME 마운트와 일회성
핸드오프 상대 검증을 책임진다. 이 프로그램은 hermes serve 전체가 아니다.
"""
import importlib.util
import json
import os
from pathlib import Path
import signal
import socket
import sys
import threading
import time


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    home = os.environ.get('HERMES_HOME', '')
    if not home or not Path(home).is_absolute() or os.environ.get('HERMES_DASHBOARD_SESSION_TOKEN'):
        raise RuntimeError('격리 Hermes 홈 또는 인증 환경 오류')
    sys.path.insert(0, '/runtime')
    handoff = _load('slime_handoff', '/control/handoff.py')
    relay = _load('slime_relay', '/control/relay.py')
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as provision:
        provision.settimeout(30)
        provision.connect('/control/provision.sock')
        listener, secret_fd = handoff.receive_listener_and_secret(provision)
        try:
            os.environ['HERMES_DASHBOARD_SESSION_TOKEN'] = f'file:/proc/self/fd/{secret_fd}'
            try:
                import hermes_cli.web_server as hermes
            finally:
                os.environ.pop('HERMES_DASHBOARD_SESSION_TOKEN', None)
                os.close(secret_fd)
            hermes._configure_auth_gate('127.0.0.1', False, None, None)
            if hermes.app.state.auth_required:
                raise RuntimeError('루프백 인증 모드를 확인할 수 없습니다.')
            from unittest.mock import patch
            from hermes_cli import managed_scope
            from hermes_cli.config_effective import load_user_config_effective
            from agent.safe_worker_policy import worker_config_snapshot
            import tui_gateway.server as gateway
            from tui_gateway.event_replay import replay_epoch
            attach = _load('slime_session_attach', '/control/session-attach.py')
            attach.install_live_session_attach(gateway, replay_epoch)
            if (managed_scope.get_managed_dir() is not None or worker_config_snapshot() is not None
                    or gateway._active_config_path() != Path(home) / 'config.yaml'):
                raise RuntimeError('Hermes 설정 범위를 확인할 수 없습니다.')
            with patch('hermes_cli.config_backups.backup_config', return_value=None):
                effective = load_user_config_effective(Path(home) / 'config.yaml', fail_closed=True)
            with patch.object(gateway, '_load_cfg', return_value=effective):
                if gateway._auto_continue_config()[0]:
                    raise RuntimeError('Hermes 자동 계속 정책이 활성화되어 있습니다.')
            configured = effective.get('mcp_servers', {})
            if not isinstance(configured, dict) or set(configured) - {'slime-readonly'}:
                raise RuntimeError('허용되지 않은 Hermes MCP 설정')
            readonly = configured.get('slime-readonly')
            mcp_enabled = isinstance(readonly, dict) and readonly.get('enabled') is True
            expected = {'enabled': True, 'command': '/runtime/.venv/bin/python',
                        'args': ['/control/slime-readonly-server.py']}
            if (readonly is not None and not mcp_enabled
                    and (not isinstance(readonly, dict) or readonly.get('enabled') is not False)):
                raise RuntimeError('Hermes MCP 활성 상태를 확인할 수 없습니다.')
            if mcp_enabled and readonly != expected:
                raise RuntimeError('Hermes 조회 MCP 설정이 일치하지 않습니다.')
            if mcp_enabled:
                from fastapi import HTTPException, Request
                from starlette.concurrency import run_in_threadpool
                from tools.mcp_tool_handlers import _make_tool_handler

                def probe_readonly_bridge():
                    response = json.loads(_make_tool_handler('slime-readonly', 'search_management_services', 20)
                                          ({'query': '', 'limit': 1}))
                    result = response.get('result') if isinstance(response, dict) else None
                    if isinstance(result, str):
                        result = json.loads(result)
                    return isinstance(result, dict) and type(result.get('total')) is int and result['total'] >= 0

                async def readonly_ready(request: Request):
                    if not hermes._has_valid_session_token(request):
                        raise HTTPException(status_code=401, detail='unauthorized')
                    try:
                        return {'ok': bool(await run_in_threadpool(probe_readonly_bridge))}
                    except Exception:
                        return {'ok': False}

                hermes.app.add_api_route('/api/slime/readonly-ready', readonly_ready, methods=['GET'])
                # 설치본의 SPA catch-all보다 먼저 선택되어야 한다.
                hermes.app.router.routes.insert(0, hermes.app.router.routes.pop())
            hermes.app.state.bound_host = '127.0.0.1'
            import uvicorn
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as backend_socket:
                backend_socket.bind(('127.0.0.1', 0))
                backend_socket.listen(128)
                backend = uvicorn.Server(uvicorn.Config(hermes.app, log_level='error', access_log=False))
                thread = threading.Thread(target=lambda: backend.run(sockets=[backend_socket]), daemon=True)
                thread.start()
                deadline = time.monotonic() + 20
                while not backend.started and thread.is_alive() and time.monotonic() < deadline:
                    time.sleep(0.05)
                if not backend.started:
                    raise RuntimeError('Hermes ASGI 기동을 확인할 수 없습니다.')
                if mcp_enabled:
                    from tools.mcp_tool_discovery import discover_mcp_tools, get_mcp_status
                    names = discover_mcp_tools(allowed_mcp_names=['slime-readonly'])
                    status = get_mcp_status()
                    if (not any(item.get('name') == 'slime-readonly' and item.get('connected')
                                and item.get('tools', 0) >= 4 for item in status)
                            or 'mcp__slime_readonly__search_management_services' not in names):
                        raise RuntimeError('Hermes 조회 MCP 연결을 확인할 수 없습니다.')
                    if not probe_readonly_bridge():
                        raise RuntimeError('Hermes 조회 MCP 브리지를 확인할 수 없습니다.')
                stop = threading.Event()
                backend_failed = threading.Event()
                signal.signal(signal.SIGTERM, lambda *_: stop.set())
                signal.signal(signal.SIGINT, lambda *_: stop.set())
                def watch():
                    from hermes_cli.backend_retirement import retirement
                    while True:
                        command = sys.stdin.buffer.read(1)
                        if not command:
                            return
                        if command == b'S':
                            with retirement._lock:
                                committed = retirement._committed
                            if committed:
                                stop.set()
                                return
                threading.Thread(target=watch, daemon=True).start()
                def watch_backend():
                    thread.join()
                    if not backend.should_exit:
                        backend_failed.set()
                    stop.set()
                threading.Thread(target=watch_backend, daemon=True).start()
                provision.sendall(b'R')
                provision.close()
                try:
                    relay.serve_unix_to_loopback(listener, backend_socket.getsockname()[1], stop)
                finally:
                    backend.should_exit = True
                    thread.join(15)
                    if mcp_enabled:
                        from tools.mcp_tool_lifecycle import shutdown_mcp_servers
                        shutdown_mcp_servers()
                if thread.is_alive():
                    raise RuntimeError('Hermes ASGI 종료를 확인할 수 없습니다.')
                if backend_failed.is_set():
                    raise RuntimeError('Hermes ASGI가 예상보다 일찍 종료되었습니다.')
        finally:
            listener.close()


if __name__ == '__main__':
    main()
