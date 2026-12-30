"""GUI 수명과 독립된 로컬 명령 게이트웨이·작업 서비스 서버."""
import argparse
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import signal
import sys
import threading
import traceback
from urllib.parse import urlsplit

WORKFLOW_ROOT_DIRECTORY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKFLOW_ROOT_DIRECTORY))
from workflow.common.management_health import (
    GATEWAY_ROLE, GATEWAY_HEALTH_PATH, HEALTH_OK, STACK_TOKEN_ENV, HERMES_QUEUE_FEATURE,
)
from workflow.common.management_transport import send_management_json_response, validate_management_http_request

from workflow.common.management_environment import GATEWAY_SERVER_HOST, GATEWAY_SERVER_PORT
GATEWAY_HEARTBEAT_SECONDS = 5


def create_gateway_request_handler(dispatch_runtime_request):
    class GatewayRequestHandler(BaseHTTPRequestHandler):
        def handle_runtime_request(self):
            # 공식 Hermes의 모델 호출은 브라우저 관리 명령과 별도 인증한다.
            if self.command == 'POST' and self.path == '/hermes-local/v1/chat/completions':
                from workflow.domains.hermes_agent.official_qwen_http import handle_desktop_qwen
                return handle_desktop_qwen(self)
            try:
                validate_management_http_request(self)
            except ValueError as request_validation_error:
                send_management_json_response(self, 400, {'error': str(request_validation_error)})
                return
            request_route_path = urlsplit(self.path).path
            segments = request_route_path.strip('/').split('/')
            if self.command == 'POST' and segments[0].startswith(('wan21-', 'wan22-')) and (segments[1:2] == ['resume'] or segments[-1] in ('jobs', 'prepare', 'generate', 'queue', 'resume', 'resume-reviewed', 'prioritize')):
                send_management_json_response(self, 410, {'error': 'Wan 영상 생성과 모델 준비 기능은 폐기되었습니다.'})
                return
            if self.command == 'GET' and request_route_path == GATEWAY_HEALTH_PATH:
                current_health_record = {'status': HEALTH_OK, 'role': GATEWAY_ROLE, 'pid': os.getpid(), 'features': [HERMES_QUEUE_FEATURE], 'minimax_preferred': getattr(self.server, 'minimax_preferred', False)}
                current_mcp_runtime = getattr(self.server, 'agent_hub_mcp', None)
                if current_mcp_runtime is not None:
                    current_health_record['agent_hub_mcp'] = ('ready' if len(current_mcp_runtime.children) == 2 and all(child.poll() is None for child in current_mcp_runtime.children) else 'unavailable')
                if os.environ.get(STACK_TOKEN_ENV):
                    current_health_record['launch_token'] = os.environ[STACK_TOKEN_ENV]
                from workflow.common.management_gateway import CLIENT_DISCONNECT_ERRORS
                try:
                    send_management_json_response(self, 200, current_health_record)
                except CLIENT_DISCONNECT_ERRORS:
                    # 기동 대기 중 제한 시간이 지난 상태 조회에는 응답을 재전송하지 않는다.
                    self.close_connection = True
                return
            if self.command == 'GET' and request_route_path == '/management/hermes-gpu-queue':
                from workflow.domains.hermes_agent.management_observer import read_hermes_queue_snapshot
                from workflow.common.gpu_status import read_gpu_status
                from workflow.domains.hermes_agent.queue_observation_states import OBSERVATION_STATUS_AVAILABLE
                current_queue_record = read_hermes_queue_snapshot()
                if current_queue_record['status'] != OBSERVATION_STATUS_AVAILABLE:
                    send_management_json_response(self,503,{'error':'GPU 대기열을 확인할 수 없습니다.'})
                    return
                current_queue_jobs=current_queue_record['jobs']
                try:current_gpu_record=read_gpu_status()
                except (OSError,ValueError,TypeError,KeyError,RuntimeError):current_gpu_record={'status':'unavailable','processes':[]}
                send_management_json_response(self,200,{'jobs':[{'id':current_job_record['id'],'service':current_job_record['service']} for current_job_record in current_queue_jobs],'gpu_status':current_gpu_record})
                return
            if self.command == 'GET' and request_route_path in ('/management/gpu-status', '/management/gpu-queue'):
                from workflow.common.gpu_status import read_gpu_status
                try:response_record_values = read_gpu_status()
                except (OSError,ValueError,TypeError,KeyError,RuntimeError):response_record_values={'status':'unavailable'}
                if request_route_path == '/management/gpu-queue':
                    from workflow.common.gpu_job_queue import list_waiting_gpu_jobs
                    try:
                        response_record_values = list_waiting_gpu_jobs(observation_limits=True) | {'gpu_status': response_record_values}
                    except (OSError,ValueError,TypeError,KeyError,RuntimeError):
                        send_management_json_response(self, 503, {'error':'GPU 대기열을 확인할 수 없습니다.'})
                        return
                send_management_json_response(self, 200, response_record_values)
                return
            if not dispatch_runtime_request(self):
                send_management_json_response(self, 404, {'error': '지원하지 않는 작업 경로'})

        do_GET = handle_runtime_request
        do_POST = handle_runtime_request

        def log_message(self, request_message_format, *request_message_arguments):
            self.server.emit_gateway_trace('request', (request_message_format % request_message_arguments).replace('\n', ' '))

    return GatewayRequestHandler


def create_gateway_trace_logger(gateway_log_path):
    """파일 로그는 필수로 기록하고 닫힌 콘솔 파이프는 HTTP 응답에 전파하지 않는다."""
    gateway_trace_lock = threading.Lock()
    console_output_active = True

    def emit_gateway_trace(trace_stage_name, trace_message_text):
        nonlocal console_output_active
        trace_line_text = f'{datetime.now().isoformat()}/management-gateway/{trace_stage_name} {trace_message_text}'
        with gateway_trace_lock:
            with gateway_log_path.open('a') as gateway_log_stream:
                gateway_log_stream.write(trace_line_text + '\n')
            if console_output_active:
                try:
                    print(trace_line_text, flush=True)
                except BrokenPipeError:
                    console_output_active = False
                    with gateway_log_path.open('a') as gateway_log_stream:
                        gateway_log_stream.write(f'{datetime.now().isoformat()}/management-gateway/console-detached 콘솔 파이프 종료 · 파일 로그 유지\n')
    return emit_gateway_trace


def run_management_gateway(server_port_number, writer_workspace_config=None, minimax_preferred=False):
    from workflow.common.content_launch_config import apply_content_launch_configuration
    apply_content_launch_configuration()
    from workflow.common.management_runtime import create_management_runtime
    from generators.writer_agent.documents import DEFAULT_WORKSPACE_CONFIG
    gateway_stop_event = threading.Event()
    gateway_log_directory = WORKFLOW_ROOT_DIRECTORY / '.tmp/gateway-server-logs'
    gateway_log_directory.mkdir(parents=True, exist_ok=True)
    gateway_log_path = gateway_log_directory / f'{datetime.now():%Y-%m-%d_%H-%M-%S}-{os.getpid()}.log'

    emit_gateway_trace = create_gateway_trace_logger(gateway_log_path)

    def emit_gateway_heartbeat():
        while not gateway_stop_event.wait(GATEWAY_HEARTBEAT_SECONDS):
            emit_gateway_trace('heartbeat', f'pid={os.getpid()} port={server_port_number} log_bytes={gateway_log_path.stat().st_size}')

    def terminate_gateway_server(received_signal_number, current_stack_frame):
        raise KeyboardInterrupt

    management_service_runtime = None
    hub_http_runtime = None
    current_writer_config_path=str(Path(writer_workspace_config or DEFAULT_WORKSPACE_CONFIG).absolute())
    previous_signal_handler = signal.signal(signal.SIGTERM, terminate_gateway_server)
    current_writer_environment=os.environ.get('SLIME_WRITER_WORKSPACE_CONFIG')
    previous_policy_environment = os.environ.get('SLIME_HERMES_MINIMAX_PREFERRED')
    previous_gateway_environment = os.environ.get('SLIME_MANAGEMENT_GATEWAY_URL')
    os.environ['SLIME_HERMES_MINIMAX_PREFERRED'] = '1' if minimax_preferred else '0'
    os.environ['SLIME_MANAGEMENT_GATEWAY_URL'] = f'http://127.0.0.1:{server_port_number}'
    os.environ['SLIME_WRITER_WORKSPACE_CONFIG']=current_writer_config_path
    try:
        management_service_runtime = create_management_runtime(writer_workspace_config)
        with ThreadingHTTPServer((GATEWAY_SERVER_HOST, server_port_number), create_gateway_request_handler(management_service_runtime.dispatch_runtime_request)) as gateway_http_server:
            gateway_http_server.minimax_preferred = minimax_preferred
            gateway_http_server.emit_gateway_trace = emit_gateway_trace
            from workflow.common.agent_hub_http_runtime import HubHttpRuntime
            hub_http_runtime = HubHttpRuntime(server_port_number)
            hub_ports = hub_http_runtime.start()
            gateway_http_server.agent_hub_mcp = hub_http_runtime
            emit_gateway_trace('mcp', f'Agent Hub HTTP MCP started: codex={hub_ports["codex"]}, antigravity={hub_ports["antigravity"]}')
            emit_gateway_trace('start', f'http://{GATEWAY_SERVER_HOST}:{server_port_number} pid={os.getpid()} log={gateway_log_path}')
            from workflow.domains.hermes_agent.workflow_scheduler import start_gateway_workflow_scheduler
            workflow_scheduler_thread = start_gateway_workflow_scheduler(
                WORKFLOW_ROOT_DIRECTORY, server_port_number, gateway_stop_event)
            from workflow.common.gpu_queue_recovery import start_gpu_queue_recovery_scheduler
            gpu_recovery_thread = start_gpu_queue_recovery_scheduler(gateway_stop_event, emit_gateway_trace)
            from workflow.common.generator_availability import start_availability_scheduler
            availability_thread = start_availability_scheduler(gateway_stop_event)
            from workflow.domains.agent_hub.codex_delivery import start_gateway_delivery
            delivery_thread = start_gateway_delivery(WORKFLOW_ROOT_DIRECTORY, gateway_stop_event, emit_gateway_trace)
            gateway_heartbeat_thread = threading.Thread(target=emit_gateway_heartbeat, daemon=True)
            gateway_heartbeat_thread.start()
            try:
                gateway_http_server.serve_forever(poll_interval=.5)
            except KeyboardInterrupt:
                emit_gateway_trace('stop', '게이트웨이 종료 · 별도 GPU 대기·실행 프로세스 유지')
            finally:
                gateway_stop_event.set()
                gateway_heartbeat_thread.join(timeout=1)
                workflow_scheduler_thread.join(timeout=2)
                gpu_recovery_thread.join(timeout=2)
                availability_thread.join(timeout=2)
                delivery_thread.join(timeout=2)
    except Exception:
        emit_gateway_trace('failure', traceback.format_exc())
        print('\n'.join(gateway_log_path.read_text().splitlines()[-20:]), flush=True)
        raise
    finally:
        try:
            if hub_http_runtime is not None:
                hub_http_runtime.close()
            if management_service_runtime is not None:
                management_service_runtime.close_runtime_services()
        finally:
            try:signal.signal(signal.SIGTERM, previous_signal_handler)
            finally:
                if previous_policy_environment is None: os.environ.pop('SLIME_HERMES_MINIMAX_PREFERRED', None)
                else: os.environ['SLIME_HERMES_MINIMAX_PREFERRED'] = previous_policy_environment
                if previous_gateway_environment is None: os.environ.pop('SLIME_MANAGEMENT_GATEWAY_URL', None)
                else: os.environ['SLIME_MANAGEMENT_GATEWAY_URL'] = previous_gateway_environment
                if current_writer_environment is None:os.environ.pop('SLIME_WRITER_WORKSPACE_CONFIG',None)
                else:os.environ['SLIME_WRITER_WORKSPACE_CONFIG']=current_writer_environment


def parse_gateway_arguments(command_argument_values=None):
    gateway_argument_parser = argparse.ArgumentParser(description=__doc__)
    gateway_argument_parser.add_argument('--port', type=int, default=GATEWAY_SERVER_PORT, help=f'게이트웨이 포트 (기본: {GATEWAY_SERVER_PORT})')
    gateway_argument_parser.add_argument('--minimax', action='store_true', help='헤르메스가 지원되는 MiniMax 생성기를 우선 선택')
    gateway_argument_parser.add_argument('--watch', action='store_true', help='게이트웨이·작업 서비스 코드 변경 시 게이트웨이만 재시작')
    gateway_argument_parser.add_argument('--writer-agent-config', type=Path, help='작가 에이전트 로컬 작업 공간 YAML')
    gateway_argument_values = gateway_argument_parser.parse_args(command_argument_values)
    if not 1024 <= gateway_argument_values.port <= 65535:
        gateway_argument_parser.error('포트는 1024~65535여야 합니다.')
    return gateway_argument_values


if __name__ == '__main__':
    gateway_argument_values = parse_gateway_arguments()
    if gateway_argument_values.watch:
        from workflow.common.gateway_watch import run_gateway_watch_mode
        run_gateway_watch_mode(gateway_argument_values.port, gateway_argument_values.writer_agent_config, gateway_argument_values.minimax)
    else:
        try:
            run_management_gateway(gateway_argument_values.port, gateway_argument_values.writer_agent_config, gateway_argument_values.minimax)
        except ModuleNotFoundError as error:
            if not (error.name or '').startswith('workflow.generators.'):
                raise
            from workflow.common.gateway_watch import MISSING_GENERATOR_EXIT
            print(error, file=sys.stderr, flush=True)
            raise SystemExit(MISSING_GENERATOR_EXIT) from None
