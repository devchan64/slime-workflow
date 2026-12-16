"""독립 Hermes용 제한 조회 MCP. 운영 설정에 자동 등록하지 않는다."""
from mcp.server import MCPServer
from mcp.types import ToolAnnotations
import json
import socket

server = MCPServer('slime-hermes-readonly', instructions='SLIME 관리 정보의 조회만 제공합니다.')
readonly = ToolAnnotations(read_only_hint=True, destructive_hint=False,
                           idempotent_hint=True, open_world_hint=False)


def _query(command, payload):
    encoded = json.dumps({'command': command, 'payload': payload}, ensure_ascii=False,
                         separators=(',', ':'), allow_nan=False).encode('utf-8')
    if len(encoded) > 16384:
        raise ValueError('조회 요청이 너무 큽니다.')
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(30)
            connection.connect('/control/readonly/slime-readonly.sock')
            connection.sendall(encoded + b'\n')
            data = b''
            while b'\n' not in data and len(data) <= 2_000_000:
                chunk = connection.recv(min(65536, 2_000_001 - len(data)))
                if not chunk:
                    break
                data += chunk
        if len(data) > 2_000_001 or not data.endswith(b'\n') or data.count(b'\n') != 1:
            raise ValueError('조회 응답 오류')
        response = json.loads(data)
        if not isinstance(response, dict) or set(response) != {'result'} or not isinstance(response['result'], dict):
            raise ValueError('조회 응답 오류')
        return response['result']
    except (OSError, ValueError, TypeError):
        raise ValueError('관리 조회 결과를 확인할 수 없습니다.') from None


@server.tool(annotations=readonly)
def list_management_services() -> dict:
    """등록된 서비스와 명령을 조회한다. 등록 여부가 실행 권한을 뜻하지 않는다."""
    return _query('hermes-service-registration', {})


@server.tool(annotations=readonly)
def search_management_services(query: str = '', offset: int = 0, limit: int = 5) -> dict:
    """등록된 관리 서비스를 검색한다."""
    return _query('hermes-service-registration', {'query': query, 'offset': offset, 'limit': limit})


@server.tool(annotations=readonly)
def read_world_map(map_id: str | None = None) -> dict:
    """등록된 월드 맵의 연결을 조회한다."""
    return _query('hermes-world-map', {'map': map_id} if map_id is not None else {})


@server.tool(annotations=readonly)
def search_expression_presets(query: str = '', offset: int = 0, limit: int = 20,
                              snapshot: str | None = None) -> dict:
    """표정 프리셋을 조회한다. 후속 페이지에는 첫 응답의 snapshot을 사용한다."""
    payload = {'query': query, 'offset': offset, 'limit': limit}
    if snapshot is not None:
        payload['snapshot'] = snapshot
    return _query('hermes-expression-catalog', payload)


if __name__ == '__main__':
    server.run(transport='stdio')
