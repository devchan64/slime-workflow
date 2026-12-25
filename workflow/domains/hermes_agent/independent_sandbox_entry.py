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


HERMES_HOME_VARIABLE = 'HERMES_HOME'
SESSION_TOKEN_VARIABLE = 'HERMES_DASHBOARD_SESSION_TOKEN'
SESSION_TOKEN_FILE = 'file:/proc/self/fd/{descriptor}'
SANDBOX_RUNTIME_PATH = '/runtime'
HERMES_CONFIG_NAME = 'config.yaml'
HANDOFF_MODULE_LOCATION = ('slime_handoff', '/control/handoff.py')
RELAY_MODULE_LOCATION = ('slime_relay', '/control/relay.py')
ATTACH_MODULE_LOCATION = ('slime_session_attach', '/control/session-attach.py')
PROVISION_SOCKET_PATH = '/control/provision.sock'
ASGI_LOOPBACK_ADDRESS = '127.0.0.1'
ASGI_LOG_LEVEL = 'error'
ASGI_LISTEN_BACKLOG = 128
HANDOFF_TIMEOUT_SECONDS = 30
STARTUP_TIMEOUT_SECONDS = 20
STARTUP_POLL_SECONDS = 0.05
SHUTDOWN_TIMEOUT_SECONDS = 15
SERVER_READY_SIGNAL = b'R'
SERVER_STOP_COMMAND = b'S'
CONFIG_BACKUP_TARGET = 'hermes_cli.config_backups.backup_config'
GATEWAY_CONFIG_LOADER = '_load_cfg'
READONLY_MCP_NAME = 'slime-readonly'
SANDBOX_PYTHON_EXECUTABLE = '/runtime/.venv/bin/python'
READONLY_MCP_SCRIPT = '/control/slime-readonly-server.py'
READONLY_PROBE_TOOL = 'search_management_services'
READONLY_DISCOVERY_TOOL = 'mcp__slime_readonly__search_management_services'
READONLY_READY_PATH = '/api/slime/readonly-ready'
READONLY_QUERY_METHOD = 'GET'
MINIMUM_READONLY_TOOLS = 4
BRIDGE_PROBE_TIMEOUT_SECONDS = 20


def _load_control_module(module_import_name, module_file_path):
    module_import_spec = importlib.util.spec_from_file_location(module_import_name, module_file_path)
    loaded_control_module = importlib.util.module_from_spec(module_import_spec)
    module_import_spec.loader.exec_module(loaded_control_module)
    return loaded_control_module


def _import_authenticated_server(secret_file_descriptor):
    """Hermes가 모듈을 읽는 동안만 인증값 경로를 노출하고 실패해도 전달받은 fd를 닫는다."""
    try:
        os.environ[SESSION_TOKEN_VARIABLE] = SESSION_TOKEN_FILE.format(descriptor=secret_file_descriptor)
        import hermes_cli.web_server as hermes_web_server
    finally:
        os.environ.pop(SESSION_TOKEN_VARIABLE, None)
        os.close(secret_file_descriptor)
    hermes_web_server._configure_auth_gate(ASGI_LOOPBACK_ADDRESS, False, None, None)
    if hermes_web_server.app.state.auth_required:
        raise RuntimeError('루프백 인증 모드를 확인할 수 없습니다.')
    return hermes_web_server


def _load_sandbox_config(sandbox_config_path: Path) -> dict:
    """세션 연결을 설치하고 격리된 홈의 설정만 읽는다. 자동 계속이 켜져 있으면 기동을 거절한다."""
    from unittest.mock import patch
    from hermes_cli import managed_scope
    from hermes_cli.config_effective import load_user_config_effective
    from agent.safe_worker_policy import worker_config_snapshot
    import tui_gateway.server as gateway_server_module
    from tui_gateway.event_replay import replay_epoch
    session_attach_module = _load_control_module(*ATTACH_MODULE_LOCATION)
    session_attach_module.install_live_session_attach(gateway_server_module, replay_epoch)
    if (managed_scope.get_managed_dir() is not None or worker_config_snapshot() is not None
            or gateway_server_module._active_config_path() != sandbox_config_path):
        raise RuntimeError('Hermes 설정 범위를 확인할 수 없습니다.')
    with patch(CONFIG_BACKUP_TARGET, return_value=None):
        effective_user_config = load_user_config_effective(sandbox_config_path, fail_closed=True)
    with patch.object(gateway_server_module, GATEWAY_CONFIG_LOADER, return_value=effective_user_config):
        if gateway_server_module._auto_continue_config()[0]:
            raise RuntimeError('Hermes 자동 계속 정책이 활성화되어 있습니다.')
    return effective_user_config


def validate_readonly_mcp_config(effective_user_config: dict) -> bool:
    """명령 생성과 격리 진입 시 같은 정책을 적용한다. 허용된 조회 서버가 활성화된 경우만 True다."""
    configured_mcp_servers = effective_user_config.get('mcp_servers', {})
    if not isinstance(configured_mcp_servers, dict) or set(configured_mcp_servers) - {READONLY_MCP_NAME}:
        raise RuntimeError('허용되지 않은 Hermes MCP 설정')
    readonly_mcp_config = configured_mcp_servers.get(READONLY_MCP_NAME)
    if readonly_mcp_config is None:
        return False
    if not isinstance(readonly_mcp_config, dict) or type(readonly_mcp_config.get('enabled')) is not bool:
        raise RuntimeError('Hermes MCP 활성 상태를 확인할 수 없습니다.')
    if not readonly_mcp_config['enabled']:
        return False
    expected_readonly_config = {
        'enabled': True, 'command': SANDBOX_PYTHON_EXECUTABLE, 'args': [READONLY_MCP_SCRIPT],
    }
    if readonly_mcp_config != expected_readonly_config:
        raise RuntimeError('Hermes 조회 MCP 설정이 일치하지 않습니다.')
    return True


def _probe_readonly_bridge() -> bool:
    from tools.mcp_tool_handlers import _make_tool_handler

    query_management_services = _make_tool_handler(READONLY_MCP_NAME, READONLY_PROBE_TOOL, BRIDGE_PROBE_TIMEOUT_SECONDS)
    bridge_probe_response = json.loads(query_management_services({'query': '', 'limit': 1}))
    if not isinstance(bridge_probe_response, dict):
        return False
    bridge_probe_result = bridge_probe_response.get('result')
    if isinstance(bridge_probe_result, str):
        bridge_probe_result = json.loads(bridge_probe_result)
    return (
        isinstance(bridge_probe_result, dict)
        and type(bridge_probe_result.get('total')) is int
        and bridge_probe_result['total'] >= 0
    )


def _install_readonly_probe(hermes_web_server):
    from fastapi import HTTPException, Request
    from starlette.concurrency import run_in_threadpool

    async def readonly_bridge_ready(request: Request):
        if not hermes_web_server._has_valid_session_token(request):
            raise HTTPException(status_code=401, detail='unauthorized')
        try:
            return {'ok': bool(await run_in_threadpool(_probe_readonly_bridge))}
        except Exception:
            return {'ok': False}

    hermes_web_server.app.add_api_route(READONLY_READY_PATH, readonly_bridge_ready, methods=[READONLY_QUERY_METHOD])
    # 설치본의 SPA catch-all보다 먼저 선택되어야 한다.
    registered_api_routes = hermes_web_server.app.router.routes
    registered_api_routes.insert(0, registered_api_routes.pop())


def _verify_readonly_bridge():
    from tools.mcp_tool_discovery import discover_mcp_tools, get_mcp_status

    discovered_tool_names = discover_mcp_tools(allowed_mcp_names=[READONLY_MCP_NAME])
    readonly_server_connected = any(
        item.get('name') == READONLY_MCP_NAME and item.get('connected')
        and item.get('tools', 0) >= MINIMUM_READONLY_TOOLS
        for item in get_mcp_status()
    )
    if not readonly_server_connected or READONLY_DISCOVERY_TOOL not in discovered_tool_names:
        raise RuntimeError('Hermes 조회 MCP 연결을 확인할 수 없습니다.')
    if not _probe_readonly_bridge():
        raise RuntimeError('Hermes 조회 MCP 브리지를 확인할 수 없습니다.')


def _watch_stop_commands(relay_stop_event):
    """제어 파이프가 끊겨도 서버를 유지한다. 종료 확정 후 받은 중단 명령만 처리한다."""
    from hermes_cli.backend_retirement import retirement

    while control_pipe_command := sys.stdin.buffer.read(1):
        if control_pipe_command != SERVER_STOP_COMMAND:
            continue
        with retirement._lock:
            retirement_is_committed = retirement._committed
        if retirement_is_committed:
            relay_stop_event.set()
            return


def _wait_for_startup(asgi_server_instance, asgi_worker_thread):
    startup_deadline_time = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    while not asgi_server_instance.started and asgi_worker_thread.is_alive() and time.monotonic() < startup_deadline_time:
        time.sleep(STARTUP_POLL_SECONDS)
    if not asgi_server_instance.started:
        raise RuntimeError('Hermes ASGI 기동을 확인할 수 없습니다.')


def _serve_until_shutdown(asgi_server_instance, backend_socket, readonly_server_enabled,
                          provision, listener, relay_module):
    """ASGI 시작 후 준비 확인이나 중계가 실패해도 시작한 서버와 MCP를 정리한다."""
    relay_stop_event = threading.Event()
    unexpected_backend_exit = threading.Event()
    asgi_worker_thread = threading.Thread(
        target=asgi_server_instance.run, kwargs={'sockets': [backend_socket]}, daemon=True
    )

    def watch_backend_exit():
        asgi_worker_thread.join()
        if not asgi_server_instance.should_exit:
            unexpected_backend_exit.set()
        relay_stop_event.set()

    discovery_was_attempted = False
    asgi_worker_thread.start()
    try:
        _wait_for_startup(asgi_server_instance, asgi_worker_thread)
        if readonly_server_enabled:
            discovery_was_attempted = True
            _verify_readonly_bridge()
        signal.signal(signal.SIGTERM, lambda *_: relay_stop_event.set())
        signal.signal(signal.SIGINT, lambda *_: relay_stop_event.set())
        threading.Thread(target=_watch_stop_commands, args=(relay_stop_event,), daemon=True).start()
        threading.Thread(target=watch_backend_exit, daemon=True).start()
        provision.sendall(SERVER_READY_SIGNAL)
        provision.close()
        relay_module.serve_unix_to_loopback(listener, backend_socket.getsockname()[1], relay_stop_event)
    finally:
        asgi_server_instance.should_exit = True
        asgi_worker_thread.join(SHUTDOWN_TIMEOUT_SECONDS)
        if discovery_was_attempted:
            from tools.mcp_tool_lifecycle import shutdown_mcp_servers
            shutdown_mcp_servers()
    if asgi_worker_thread.is_alive():
        raise RuntimeError('Hermes ASGI 종료를 확인할 수 없습니다.')
    if unexpected_backend_exit.is_set():
        raise RuntimeError('Hermes ASGI가 예상보다 일찍 종료되었습니다.')


def _run_sandbox_server(hermes_web_server, readonly_server_enabled, provision, listener, relay_module):
    if readonly_server_enabled:
        _install_readonly_probe(hermes_web_server)
    hermes_web_server.app.state.bound_host = ASGI_LOOPBACK_ADDRESS
    import uvicorn

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as backend_socket:
        backend_socket.bind((ASGI_LOOPBACK_ADDRESS, 0))
        backend_socket.listen(ASGI_LISTEN_BACKLOG)
        asgi_server_instance = uvicorn.Server(
            uvicorn.Config(hermes_web_server.app, log_level=ASGI_LOG_LEVEL, access_log=False)
        )
        _serve_until_shutdown(
            asgi_server_instance, backend_socket, readonly_server_enabled, provision, listener, relay_module
        )


def main():
    """격리 환경을 검증한 뒤 전달받은 리스너를 서버 종료 또는 초기화 실패 시 닫는다."""
    sandbox_home_path = os.environ.get(HERMES_HOME_VARIABLE, '')
    if not Path(sandbox_home_path).is_absolute() or os.environ.get(SESSION_TOKEN_VARIABLE):
        raise RuntimeError('격리 Hermes 홈 또는 인증 환경 오류')
    sys.path.insert(0, SANDBOX_RUNTIME_PATH)
    socket_handoff_module = _load_control_module(*HANDOFF_MODULE_LOCATION)
    socket_relay_module = _load_control_module(*RELAY_MODULE_LOCATION)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as provision:
        provision.settimeout(HANDOFF_TIMEOUT_SECONDS)
        provision.connect(PROVISION_SOCKET_PATH)
        listener, secret_file_descriptor = socket_handoff_module.receive_listener_and_secret(provision)
        with listener:
            hermes_web_server = _import_authenticated_server(secret_file_descriptor)
            effective_user_config = _load_sandbox_config(Path(sandbox_home_path) / HERMES_CONFIG_NAME)
            readonly_server_enabled = validate_readonly_mcp_config(effective_user_config)
            _run_sandbox_server(hermes_web_server, readonly_server_enabled, provision, listener, socket_relay_module)


if __name__ == '__main__':
    main()
