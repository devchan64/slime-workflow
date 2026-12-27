"""GUI의 동일 출처 API 중계. 작업 서비스를 가져오거나 실행하지 않는다."""
import http.client
import json
from urllib.parse import urlsplit

from workflow.common.management_health import GATEWAY_HEALTH_PATH
from workflow.common.map_palette_actions import PALETTE_PUBLICATION_ACTIONS
from workflow.common.management_environment import (
    GATEWAY_SERVER_HOST, validate_gateway_address, validate_loopback_request_host,
)

MANAGEMENT_COMMAND_PATH = '/management/command'
MAXIMUM_GATEWAY_BODY_BYTES = 90_000_000
GATEWAY_REQUEST_TIMEOUT_SECONDS = 30
# GUI는 시트·팔레트 저장 한도 90초에 응답 전달 시간 5초를 더해 기다린다.
PUBLICATION_TIMEOUT_SECONDS = 95
COMMAND_TIMEOUT_OVERRIDES = {
    ('story-editor', 'dialogue-workspace'): 60,
    ('character-animation', 'sheet-update'): PUBLICATION_TIMEOUT_SECONDS,
}
PALETTE_EDITOR_COMMAND = ('map-assets', 'palette-editor')
LEGACY_WRITER_PREFIX = '/writer-agent/'
LOCAL_PEER_HEADER = 'X-Slime-Local-Peer'
UNKNOWN_LOCAL_PEER = 'unknown'
FORWARDED_HEADER_PREFIX = 'x-forwarded-'
GATEWAY_CONTROL_ROUTE_PATHS = (
    MANAGEMENT_COMMAND_PATH, '/management/gpu-queue', '/management/gpu-status',
    '/management/record-folder/open', '/management/record-folder/inspect', '/management/history-summaries', '/management/history-tag', '/management/history-marker', GATEWAY_HEALTH_PATH,
)
PROXY_REMOVED_HEADER_NAMES = frozenset((
    'host', 'origin', LOCAL_PEER_HEADER.lower(), 'connection', 'transfer-encoding', 'content-length',
    'proxy-connection', 'keep-alive', 'te', 'trailer', 'upgrade',
))


def is_management_runtime_request(request_path_value):
    from workflow.common.management_gateway import MANAGEMENT_SERVICE_ROUTES
    request_route_path = urlsplit(request_path_value).path
    service_route_prefixes = tuple(service_route_value + '/' for service_route_value in MANAGEMENT_SERVICE_ROUTES.values()) + (LEGACY_WRITER_PREFIX,)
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


def gateway_request_timeout(path, body) -> int:
    """본문은 제한 시간 선택에만 사용한다. 명령 검증은 원본 바이트를 받는 게이트웨이가 담당한다."""
    if urlsplit(path).path != MANAGEMENT_COMMAND_PATH or not body:
        return GATEWAY_REQUEST_TIMEOUT_SECONDS
    try:
        command_request_record = json.loads(body)
    except (ValueError, RecursionError):
        return GATEWAY_REQUEST_TIMEOUT_SECONDS
    if not isinstance(command_request_record, dict):
        return GATEWAY_REQUEST_TIMEOUT_SECONDS

    requested_service_name = command_request_record.get('service')
    requested_command_name = command_request_record.get('command')
    if not isinstance(requested_service_name, str) or not isinstance(requested_command_name, str):
        return GATEWAY_REQUEST_TIMEOUT_SECONDS

    service_command_pair = (requested_service_name, requested_command_name)
    if service_command_pair == PALETTE_EDITOR_COMMAND:
        palette_request_payload = command_request_record.get('payload')
        if isinstance(palette_request_payload, dict) and palette_request_payload.get('action') in PALETTE_PUBLICATION_ACTIONS:
            return PUBLICATION_TIMEOUT_SECONDS
    return COMMAND_TIMEOUT_OVERRIDES.get(service_command_pair, GATEWAY_REQUEST_TIMEOUT_SECONDS)


def _build_gateway_headers(current_http_handler, gateway_base_address, gateway_authority_value):
    """브라우저가 보낸 중계 정보는 버리고 실제 GUI 연결에서 로컬 접속 정보를 만든다."""
    forwarded_request_headers = {}
    for header_field_name, header_field_value in current_http_handler.headers.items():
        normalized_header_name = header_field_name.lower()
        if normalized_header_name in PROXY_REMOVED_HEADER_NAMES or normalized_header_name.startswith(FORWARDED_HEADER_PREFIX):
            continue
        forwarded_request_headers[header_field_name] = header_field_value

    forwarded_request_headers['Host'] = gateway_authority_value
    if current_http_handler.command == 'POST':
        forwarded_request_headers['Origin'] = gateway_base_address
        client_socket_address = getattr(current_http_handler, 'client_address', None)
        local_peer_value = UNKNOWN_LOCAL_PEER
        if client_socket_address and client_socket_address[0] == GATEWAY_SERVER_HOST:
            local_peer_value = f'{client_socket_address[1]}:{current_http_handler.server.server_port}'
        forwarded_request_headers[LOCAL_PEER_HEADER] = local_peer_value
    return forwarded_request_headers


def _forward_gateway_response(current_http_handler, gateway_response_value, response_payload_bytes):
    """본문을 모두 받은 뒤 실제 길이를 보낸다. 같은 이름의 응답 헤더도 순서대로 유지한다."""
    current_http_handler.send_response(gateway_response_value.status)
    for header_field_name, header_field_value in gateway_response_value.getheaders():
        if header_field_name.lower() not in PROXY_REMOVED_HEADER_NAMES:
            current_http_handler.send_header(header_field_name, header_field_value)
    current_http_handler.send_header('Content-Length', str(len(response_payload_bytes)))
    current_http_handler.end_headers()
    try:
        current_http_handler.wfile.write(response_payload_bytes)
    except (BrokenPipeError, ConnectionResetError):
        # 이미 응답을 시작했으므로 연결이 끊겨도 오류 응답을 다시 쓰지 않는다.
        pass


def proxy_management_request(current_http_handler, gateway_base_address) -> bool:
    """관리 경로만 중계한다. 접수 여부가 불명확한 저장 요청은 자동 재전송하지 않는다."""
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
    forwarded_request_headers = _build_gateway_headers(current_http_handler, gateway_base_address, gateway_url_parts.netloc)
    gateway_connection_value = http.client.HTTPConnection(
        gateway_url_parts.hostname,
        gateway_url_parts.port,
        timeout=gateway_request_timeout(current_http_handler.path, request_body_bytes),
    )
    try:
        gateway_connection_value.request(
            current_http_handler.command, current_http_handler.path,
            body=request_body_bytes, headers=forwarded_request_headers,
        )
        gateway_response_value = gateway_connection_value.getresponse()
        response_payload_bytes = gateway_response_value.read()
    except TimeoutError as gateway_timeout_error:
        send_management_json_response(current_http_handler, 504, {
            'error': '게이트웨이 응답 대기 시간이 초과되었습니다. 조회는 다시 시도하고 저장 요청은 처리 결과를 먼저 확인하세요.',
            'detail': str(gateway_timeout_error),
        })
        return True
    except (OSError, http.client.HTTPException) as gateway_connection_error:
        send_management_json_response(current_http_handler, 502, {
            'error': f'독립 게이트웨이 연결 실패: {gateway_base_address}. 상태를 확인하세요.',
            'detail': str(gateway_connection_error),
        })
        return True
    finally:
        gateway_connection_value.close()

    _forward_gateway_response(current_http_handler, gateway_response_value, response_payload_bytes)
    return True
