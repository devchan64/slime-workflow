"""GUI의 동일 출처 API 중계. 작업 서비스를 가져오거나 실행하지 않는다."""
import http.client
import json
from urllib.parse import urlsplit

from workflow.common.management_environment import validate_gateway_address, validate_loopback_request_host

MANAGEMENT_COMMAND_PATH = '/management/command'
MAXIMUM_GATEWAY_BODY_BYTES = 90_000_000
GATEWAY_REQUEST_TIMEOUT_SECONDS = 30
GATEWAY_CONTROL_ROUTE_PATHS = (
    MANAGEMENT_COMMAND_PATH, '/management/gpu-queue', '/management/gpu-status',
    '/management/record-folder/open', '/management/record-folder/inspect', '/management/history-summaries', '/management/history-tag', '/management/history-marker', '/management/health',
)
PROXY_REMOVED_HEADER_NAMES = frozenset((
    'host', 'origin', 'x-slime-local-peer', 'connection', 'transfer-encoding', 'content-length',
    'proxy-connection', 'keep-alive', 'te', 'trailer', 'upgrade',
))


def is_management_runtime_request(request_path_value):
    from workflow.common.management_gateway import MANAGEMENT_SERVICE_ROUTES
    request_route_path = urlsplit(request_path_value).path
    service_route_prefixes = tuple(service_route_value + '/' for service_route_value in MANAGEMENT_SERVICE_ROUTES.values()) + ('/writer-agent/',)
    return (request_route_path in GATEWAY_CONTROL_ROUTE_PATHS
            or request_route_path.startswith(service_route_prefixes))


def send_management_json_response(current_http_handler, response_status_code, response_record_values):
    response_payload_bytes = json.dumps(response_record_values, ensure_ascii=False).encode()
    current_http_handler.send_response(response_status_code)
    current_http_handler.send_header('Content-Type', 'application/json; charset=utf-8')
    current_http_handler.send_header('Content-Length', str(len(response_payload_bytes)))
    current_http_handler.send_header('Cache-Control', 'no-store')
    current_http_handler.end_headers()
    current_http_handler.wfile.write(response_payload_bytes)


def validate_management_http_request(current_http_handler):
    expected_origin_value = validate_loopback_request_host(current_http_handler)
    if current_http_handler.headers.get('Transfer-Encoding'):
        raise ValueError('Transfer-Encoding 요청은 허용하지 않습니다.')
    request_content_length = int(current_http_handler.headers.get('Content-Length', '0'))
    if current_http_handler.command == 'POST':
        if current_http_handler.headers.get('Origin') != expected_origin_value:
            raise ValueError('동일 출처 요청만 허용합니다.')
        if not 0 < request_content_length <= MAXIMUM_GATEWAY_BODY_BYTES:
            raise ValueError('요청 크기 오류')
    elif request_content_length:
        raise ValueError('조회 요청에는 본문을 보낼 수 없습니다.')
    return request_content_length


def gateway_request_timeout(path, body):
    """시트 갱신과 팔레트 발행 요청은 게이트웨이의 90초 저장 대기와 응답 전달 시간을 확보한다."""
    if urlsplit(path).path == MANAGEMENT_COMMAND_PATH and body:
        try:
            command = json.loads(body)
        except (ValueError, RecursionError):
            return GATEWAY_REQUEST_TIMEOUT_SECONDS
        if (isinstance(command, dict) and command.get('service') == 'story-editor'
                and command.get('command') == 'dialogue-workspace'):
            return 60
        if (isinstance(command, dict) and command.get('service') == 'character-animation'
                and command.get('command') == 'sheet-update'):
            return 95
        if (isinstance(command, dict) and command.get('service') == 'map-assets'
                and command.get('command') == 'palette-editor' and isinstance(command.get('payload'), dict)
                and command['payload'].get('action') in ('register', 'apply')):
            return 95
    return GATEWAY_REQUEST_TIMEOUT_SECONDS


def proxy_management_request(current_http_handler, gateway_base_address):
    if not is_management_runtime_request(current_http_handler.path):
        return False
    try:
        validate_gateway_address(gateway_base_address)
        request_content_length = validate_management_http_request(current_http_handler)
    except ValueError as request_validation_error:
        send_management_json_response(current_http_handler, 400, {'error': str(request_validation_error)})
        return True
    gateway_url_parts = urlsplit(gateway_base_address)
    request_body_bytes = current_http_handler.rfile.read(request_content_length) if request_content_length else None
    request_header_values = {
        header_field_name: header_field_value
        for header_field_name, header_field_value in current_http_handler.headers.items()
        if header_field_name.lower() not in PROXY_REMOVED_HEADER_NAMES
        and not header_field_name.lower().startswith('x-forwarded-')
    }
    request_header_values['Host'] = gateway_url_parts.netloc
    if current_http_handler.command == 'POST':
        request_header_values['Origin'] = gateway_base_address
        # 원래 연결의 소유자를 게이트웨이에서 확인한다. 클라이언트 제공 헤더는 버린다.
        peer = getattr(current_http_handler, 'client_address', None)
        request_header_values['X-Slime-Local-Peer'] = (
            f'{peer[1]}:{current_http_handler.server.server_port}' if peer and peer[0] == '127.0.0.1' else 'unknown')
    gateway_connection_value = http.client.HTTPConnection(
        gateway_url_parts.hostname, gateway_url_parts.port, timeout=gateway_request_timeout(current_http_handler.path, request_body_bytes))
    try:
        gateway_connection_value.request(current_http_handler.command, current_http_handler.path,
                                         body=request_body_bytes, headers=request_header_values)
        gateway_response_value = gateway_connection_value.getresponse()
        response_payload_bytes = gateway_response_value.read()
    except TimeoutError as timeout_error:
        send_management_json_response(current_http_handler, 504, {
            'error': '게이트웨이 응답 대기 시간이 초과되었습니다. 조회는 다시 시도하고 저장 요청은 처리 결과를 먼저 확인하세요.',
            'detail': str(timeout_error),
        })
        return True
    except (OSError, http.client.HTTPException) as gateway_connection_error:
        # 접수 여부가 불명확한 명령을 재전송하면 중복 작업이 생긴다. 자동 재시도하지 않는다.
        send_management_json_response(current_http_handler, 502, {
            'error': f'독립 게이트웨이 연결 실패: {gateway_base_address}. 상태를 확인하세요.',
            'detail': str(gateway_connection_error),
        })
        return True
    finally:
        gateway_connection_value.close()
    current_http_handler.send_response(gateway_response_value.status)
    for header_field_name, header_field_value in gateway_response_value.getheaders():
        if header_field_name.lower() not in PROXY_REMOVED_HEADER_NAMES:
            current_http_handler.send_header(header_field_name, header_field_value)
    current_http_handler.send_header('Content-Length', str(len(response_payload_bytes)))
    current_http_handler.end_headers()
    try:
        current_http_handler.wfile.write(response_payload_bytes)
    except (BrokenPipeError, ConnectionResetError):
        pass
    return True
