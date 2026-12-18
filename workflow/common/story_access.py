"""로컬 관리도구의 스토리 화면과 비공개 자료에만 적용하는 요청 정책."""
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse


class StoryAccess:
    def __init__(self, app, port):
        self.app = app
        self.hosts = {f'{name}:{port}' for name in ('127.0.0.1', 'localhost')}

    def allowed(self, scope):
        headers = Headers(scope=scope)
        client = scope.get('client')
        hosts = headers.getlist('host')
        if (not client or client[0] != '127.0.0.1' or len(hosts) != 1
                or hosts[0].lower() not in self.hosts or scope['scheme'] != 'http'):
            return False
        origins = headers.getlist('origin')
        if origins and origins != ['http://' + hosts[0].lower()]:
            return False
        sites = headers.getlist('sec-fetch-site')
        if scope['method'] == 'POST':
            return bool(origins) and sites in ([], ['same-origin'])
        return scope['method'] in ('GET', 'HEAD') and sites in ([], ['same-origin'], ['none'])

    async def __call__(self, scope, receive, send):
        path = scope.get('path', '')
        page = path.rstrip('/') == '/management/frame/story-editor'
        if scope['type'] != 'http' or not (page or path.startswith('/management/assistant/story-')):
            return await self.app(scope, receive, send)

        async def protected_send(message):
            if message['type'] == 'http.response.start':
                headers = MutableHeaders(scope=message)
                headers['Cache-Control'] = 'private, no-store'
                headers['X-Content-Type-Options'] = 'nosniff'
                headers['Cross-Origin-Resource-Policy'] = 'same-origin'
                headers['X-Frame-Options'] = 'SAMEORIGIN'
                headers.append('Content-Security-Policy', (
                    "frame-ancestors 'self'; frame-src 'self'; script-src 'self'; "
                    "object-src 'none'; base-uri 'none'; form-action 'self'; "
                    "img-src 'self' blob: data:; media-src 'self' blob:; connect-src 'self' blob: data:"
                ))
                headers['Referrer-Policy'] = 'same-origin'
            await send(message)

        if not self.allowed(scope):
            response = JSONResponse({'error': '로컬 관리도구에서 요청하세요.'}, status_code=403)
            return await response(scope, receive, protected_send)
        await self.app(scope, receive, protected_send)
