"""폐기 URL은 기존 처리기를 호출하지 않고 410을 반환해야 한다."""
import asyncio
from http.server import SimpleHTTPRequestHandler
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from workflow.common.management_asgi import build_management_application


async def asgi_status(app, method, url):
    request = urlsplit(url)
    messages = []

    async def receive():
        return {'type': 'http.request', 'body': b'', 'more_body': False}

    async def send(message):
        messages.append(message)

    await app({
        'type': 'http', 'asgi': {'version': '3.0'}, 'http_version': '1.1',
        'method': method, 'scheme': 'http', 'path': request.path, 'raw_path': request.path.encode(),
        'query_string': request.query.encode(), 'root_path': '', 'headers': [],
        'server': ('localhost', 8770), 'client': ('127.0.0.1', 1000),
    }, receive, send)
    return messages[0]['status']


def check_retired_routes(case, paths, *, get_only=(), direct_asgi=False):
    requests = [(method, path) for path in paths for method in ('GET', 'POST')]
    requests.extend(('GET', path) for path in get_only)
    with TemporaryDirectory() as directory, patch('workflow.common.management_asgi.execute_legacy_request') as legacy:
        root = Path(directory)
        app = build_management_application(SimpleHTTPRequestHandler, root, root / 'missing.json', 8770, [])
        if direct_asgi:
            async def check():
                for method, path in requests:
                    case.assertEqual(await asgi_status(app, method, path), 410, (method, path))

            asyncio.run(check())
        else:
            with TestClient(app) as client:
                for method, path in requests:
                    case.assertEqual(client.request(method, path).status_code, 410, (method, path))
        legacy.assert_not_called()
