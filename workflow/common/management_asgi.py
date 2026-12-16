"""추가 TCP 포트 없이 관리 화면과 기존 HTTP 계약을 같은 서버에서 제공한다."""
import asyncio
import importlib
import io
import os
from types import SimpleNamespace
from workflow.common.static_review_registry import retired_design_review
from urllib.parse import parse_qs
import json
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from starlette.responses import Response, RedirectResponse, JSONResponse, PlainTextResponse

LEGACY_MANAGEMENT_PATHS = {'/image-generation-21/': 'qwen-21-generator', '/image-generation-21-circular/': 'qwen-21-circular-generator', '/vegetation-generator/': 'vegetation-generator', '/prop-generator/': 'prop-generator', '/billboard-generator/': 'billboard-generator', '/building-generator/': 'building-generator', '/writer-agent/': 'writer-agent'}
GENERATOR_PAGE_PACKAGES = {'mannequin-generator': 'mannequin-generator', 'character-generator': 'character-generator', 'qwen-21-generator': 'qwen-21', 'qwen-21-circular-generator': 'qwen-21-circular', 'expression-generator': 'expression', 'vegetation-generator': 'vegetation-generator', 'prop-generator': 'prop-generator', 'billboard-generator': 'billboard-generator', 'building-generator': 'billboard-generator'}

def verify_history_reference_snapshots(directory, saved):
    """이력 복원은 참조마다 저장된 무결성 정보를 필수로 확인한다."""
    from workflow.domains.image.three_reference_generation import verify_reference_snapshots
    if not isinstance(saved, dict) or not isinstance(saved.get('reference_snapshots'), list):
        raise ValueError('참조 사본 무결성 기록이 없습니다.')
    verify_reference_snapshots(directory, saved)

def read_layered_history_input(saved_job_directory, saved_request_record, validate_layered_request):
    """과거 설정의 조회 가능 여부와 현재 입력폼의 복원 가능 여부를 분리한다."""
    import base64
    import hashlib
    from PIL import Image
    from workflow.domains.image.three_reference_generation import REFERENCE_IMAGE_LIMIT, decode_reference_image

    if not isinstance(saved_request_record, dict):
        raise ValueError('저장 요청이 객체가 아닙니다.')
    restore_field_names = ('action', 'prompt', 'engine', 'layers', 'seed', 'merge_edges', 'clean_background', 'steps')
    history_request = {field: saved_request_record[field] for field in (*restore_field_names, 'width', 'height', 'lightning') if field in saved_request_record}
    reference_path = saved_job_directory / 'reference-1.png'
    history_request['reference_status'] = 'unverified'
    if saved_request_record.get('references') == []:
        history_request['reference_status'] = 'not-recorded'
    elif saved_request_record.get('references') == ['reference-1.png'] and not reference_path.is_symlink():
        if not reference_path.is_file():
            history_request['reference_status'] = 'missing'
        else:
            try:
                verify_history_reference_snapshots(saved_job_directory, saved_request_record)
                snapshot_record = saved_request_record['reference_snapshots'][0]
                reference_descriptor = os.open(reference_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                with os.fdopen(reference_descriptor, 'rb') as reference_stream:
                    reference_bytes = reference_stream.read(REFERENCE_IMAGE_LIMIT + 1)
                if (len(reference_bytes) > REFERENCE_IMAGE_LIMIT or len(reference_bytes) != snapshot_record['bytes']
                        or hashlib.sha256(reference_bytes).hexdigest() != snapshot_record['sha256']):
                    raise ValueError('응답 참조 PNG와 무결성 기록이 다릅니다.')
                reference_base64 = base64.b64encode(reference_bytes).decode('ascii')
                decode_reference_image(reference_base64)
                history_request.update(images=[reference_base64], reference_status='verified')
            except (OSError, ValueError, KeyError, TypeError, Image.DecompressionBombError):
                pass

    restore_error = ''
    if history_request['reference_status'] != 'verified':
        restore_error = '확인된 참조 PNG가 없어 입력폼에 적용할 수 없습니다. 입력을 접고 다시 조회하거나 입력폼에서 원본 PNG를 선택하세요.'
    else:
        try:
            if not all(field in history_request for field in restore_field_names) or history_request.get('lightning') not in (None, False):
                raise ValueError('지원하지 않는 저장 설정')
            validate_layered_request({**{field: history_request[field] for field in restore_field_names}, 'images': history_request['images']})
        except (ValueError, OSError, Image.DecompressionBombError):
            restore_error = '저장 설정이 누락됐거나 현재 지원 범위와 다릅니다. 설정을 참고해 입력폼에서 직접 입력하세요.'
    return history_request, restore_error

def verify_fun_saved_pose(directory):
    """Fun Control의 저장 참조와 포즈 영상이 요청 기록과 일치하는지 확인한다."""
    from workflow.common.video_attachment_verification import verify_saved_video_attachments
    metadata = directory / 'request.json'
    if metadata.is_symlink() or not metadata.is_file():
        raise ValueError('저장 입력 기록이 없습니다.')
    saved = json.loads(metadata.read_bytes())
    if not isinstance(saved, dict) or saved.get('references') != ['reference-1.png']:
        raise ValueError('저장 참조 기록이 올바르지 않습니다.')
    verify_history_reference_snapshots(directory, saved)
    verify_saved_video_attachments(directory, saved, ('pose_video',), {'pose_video':'pose-input.mp4'})
    return saved

def saved_video_thumbnail(video):
    """저장 영상은 보존하고 크기가 제한된 첫 프레임을 반환한다."""
    import subprocess
    try:
        import imageio_ffmpeg
        result = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-nostdin', '-hide_banner', '-loglevel', 'error',
            '-i', str(video), '-map', '0:v:0', '-frames:v', '1',
            '-vf', 'scale=256:256:force_original_aspect_ratio=decrease', '-f', 'image2pipe', '-vcodec', 'png', 'pipe:1'],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15, check=True)
        if not result.stdout.startswith(b'\x89PNG\r\n\x1a\n') or len(result.stdout) > 1024 * 1024:
            raise ValueError('invalid thumbnail')
        return Response(result.stdout, media_type='image/png', headers={'Cache-Control':'private, max-age=3600'})
    except (ImportError, OSError, ValueError, subprocess.SubprocessError):
        return Response(status_code=422)

def execute_legacy_request(current_handler_class, current_root_path, current_request_scope, current_request_body):
    """기존 파일·게이트웨이 핸들러를 소켓 없이 호출한다."""
    current_path_bytes = current_request_scope.get('raw_path', current_request_scope['path'].encode())
    if current_request_scope.get('query_string'):
        current_path_bytes += b'?' + current_request_scope['query_string']
    current_header_bytes = b''.join(current_name + b': ' + current_value + b'\r\n' for current_name, current_value in current_request_scope['headers'] if current_name.lower() not in (b'content-length', b'transfer-encoding', b'connection'))
    current_request_bytes = current_request_scope['method'].encode() + b' ' + current_path_bytes + b' HTTP/1.0\r\n' + current_header_bytes + b'Content-Length: ' + str(len(current_request_body)).encode() + b'\r\n\r\n' + current_request_body
    current_handler_value = current_handler_class.__new__(current_handler_class)
    current_handler_value.rfile = io.BytesIO(current_request_bytes)
    current_handler_value.wfile = io.BytesIO()
    current_handler_value.client_address = current_request_scope.get('client') or ('127.0.0.1', 0)
    current_handler_value.server = SimpleNamespace(server_name='127.0.0.1', server_port=current_request_scope['server'][1])
    current_handler_value.directory = str(current_root_path)
    current_handler_value.close_connection = True
    current_handler_value.handle_one_request()
    current_response_bytes = current_handler_value.wfile.getvalue()
    current_header_block, current_response_body = current_response_bytes.split(b'\r\n\r\n', 1)
    current_header_lines = current_header_block.split(b'\r\n')
    current_response_status = int(current_header_lines[0].split()[1])
    current_response_headers = [tuple(current_line.split(b': ', 1)) for current_line in current_header_lines[1:]]
    current_response_value = Response(current_response_body, status_code=current_response_status)
    current_response_value.raw_headers = [(current_name.lower(), current_value) for current_name, current_value in current_response_headers if current_name.lower() not in (b'connection', b'transfer-encoding')]
    return current_response_value


def build_management_application(current_handler_class, current_root_path, current_source_path, current_review_port, current_static_routes):
    os.environ['SLIME_MANAGEMENT_MENU_SOURCE'] = str(current_source_path)
    current_root_application = FastAPI()

    @current_root_application.get('/management/assistant/hermes-media')
    def hermes_media(request: Request, path: str):
        from fastapi import HTTPException
        from starlette.responses import FileResponse
        from workflow.domains.hermes_agent.project_chat import require_local_peers

        if (not request.client or request.client.host != '127.0.0.1'
                or request.url.hostname not in ('localhost', '127.0.0.1')
                or request.headers.get('sec-fetch-site') not in (None, 'same-origin', 'none')):
            raise HTTPException(403, '로컬 대화에서만 열 수 있습니다.')
        try:
            require_local_peers([(request.client.port, request.scope['server'][1])])
        except (OSError, ValueError):
            raise HTTPException(403, '로컬 사용자 확인에 실패했습니다.') from None

        media_types = {
            '.png':'image/png', '.jpg':'image/jpeg', '.jpeg':'image/jpeg', '.webp':'image/webp',
            '.gif':'image/gif', '.avif':'image/avif', '.mp4':'video/mp4', '.webm':'video/webm',
            '.mp3':'audio/mpeg', '.wav':'audio/wav', '.ogg':'audio/ogg', '.m4a':'audio/mp4',
        }
        root = Path(__file__).resolve().parents[2] / '.tmp/test'
        file = Path(path)
        kind = media_types.get(file.suffix.lower())
        try:
            if (not kind or not file.is_relative_to(root) or '..' in file.parts
                    or file.resolve(strict=True) != file or not file.is_file()):
                raise ValueError
        except (OSError, RuntimeError, ValueError):
            raise HTTPException(404, '미디어를 찾을 수 없습니다.') from None
        return FileResponse(file, media_type=kind, filename=file.name, content_disposition_type='inline',
                            headers={'Cache-Control':'private, no-store', 'X-Content-Type-Options':'nosniff',
                                     'Cross-Origin-Resource-Policy':'same-origin', 'Content-Security-Policy':'sandbox'})

    @current_root_application.get('/management/assistant/hermes-image/{job}')
    def hermes_openai_image(job: str):
        from fastapi import HTTPException
        from starlette.responses import FileResponse
        from workflow.domains.hermes_agent.openai_image import JOB_PATTERN, image_status
        from workflow.domains.hermes_agent.service import HERMES_JOB_DIRECTORY
        if not JOB_PATTERN.fullmatch(job) or HERMES_JOB_DIRECTORY.is_symlink():
            raise HTTPException(404, '이미지를 찾을 수 없습니다.')
        directory = HERMES_JOB_DIRECTORY / job
        if directory.is_symlink() or not directory.is_dir():
            raise HTTPException(404, '이미지를 찾을 수 없습니다.')
        try:
            result = image_status(directory)
        except (OSError, ValueError, TypeError):
            raise HTTPException(404, '이미지를 찾을 수 없습니다.') from None
        if not result['image']:
            raise HTTPException(404, '완료된 이미지가 없습니다.')
        return FileResponse(directory / 'openai-image.png', media_type='image/png', headers={'Cache-Control':'no-store', 'X-Content-Type-Options':'nosniff'})

    @current_root_application.get('/management/minimax-policy')
    def minimax_policy():
        from workflow.common.minimax_policy import read_minimax_preference
        return JSONResponse({'minimax_preferred': read_minimax_preference()}, headers={'Cache-Control': 'no-store'})

    async def dispatch_management_request(current_request_scope, current_receive_call, current_send_call):
        current_request_path = current_request_scope['path']
        if current_request_scope['type'] == 'http' and current_request_scope.get('method') == 'GET' and current_request_path == '/management/gui-health':
            current_health_record = {'status': 'ok', 'role': 'management-gui', 'pid': os.getpid()}
            if os.environ.get('SLIME_MANAGEMENT_STACK_TOKEN'):
                current_health_record['launch_token'] = os.environ['SLIME_MANAGEMENT_STACK_TOKEN']
            return await JSONResponse(current_health_record, headers={'Cache-Control': 'no-store'})(current_request_scope, current_receive_call, current_send_call)
        if current_request_scope['type'] == 'websocket':
            return await current_send_call({'type': 'websocket.close', 'code': 1008})
        current_query_values = parse_qs(current_request_scope.get('query_string', b'').decode())
        if (current_request_scope.get('method') in ('GET', 'HEAD')
                and current_request_path.rstrip('/') in ('/management/frame/map-review', '/isloon-map-review/map-review.html')):
            kind = current_query_values.get('mapKind', [None])[0]
            if kind is None and current_query_values.get('map'):
                index = current_root_path / 'isloon-map-review' / 'block-map-index.json'
                if index.is_file():
                    import json
                    records = json.loads(index.read_text(encoding='utf-8'))
                    kind = next((row['kind'] for row in records if row['id'] == current_query_values['map'][0]), None)
            surface = {'battle': 'battlefield', 'town': 'town-map', 'field': 'field-map'}.get(kind or 'field')
            if surface is None:
                return await PlainTextResponse('지원하지 않는 지도 종류입니다.', status_code=400)(current_request_scope, current_receive_call, current_send_call)
            query = current_request_scope.get('query_string', b'').decode()
            target = '/management/assistant/' + surface + '/' + ('?' + query if query else '')
            return await RedirectResponse(target)(current_request_scope, current_receive_call, current_send_call)
        # Archived Qwen pages share read-only history, including the character and building aliases.
        archive_services = {**{name: name for name in GENERATOR_PAGE_PACKAGES},
                            'character-generator': 'qwen-21', 'building-generator': 'billboard-generator',
                            'expression-generator': 'expression', 'qwen-21-generator': 'qwen-21',
                            'qwen-21-circular-generator': 'qwen-21-circular'}
        path = current_request_path.rstrip('/')
        if path == '/management':
            page = (current_query_values.get('review') or current_query_values.get('tool') or [''])[0]
        else:
            page = path.removeprefix('/management/frame/') if path.startswith('/management/frame/') else LEGACY_MANAGEMENT_PATHS.get(path + '/', path.lstrip('/'))
        from workflow.domains.image.flux_profiles import ARCHIVED_FLUX_SERVICES
        service = 'flux-image' if path == '/management/assistant/flux-image' else page.removesuffix('-generator')
        if (page.endswith('-generator') or path == '/management/assistant/flux-image') and service in ARCHIVED_FLUX_SERVICES and current_request_scope['method'] in ('GET', 'HEAD'):
            from urllib.parse import urlencode
            parameters = {key: values[0] for key, values in current_query_values.items() if key in ('session', 'job')}
            parameters['service'] = service
            return await RedirectResponse('/management/frame/flux-image-history/?' + urlencode(parameters))(current_request_scope, current_receive_call, current_send_call)
        if page in archive_services and current_request_scope['method'] in ('GET', 'HEAD'):
            from urllib.parse import urlencode
            parameters = {key: values[0] for key, values in current_query_values.items() if key in ('session', 'job')}
            parameters['service'] = archive_services[page]
            return await RedirectResponse('/management/assistant/qwen-archive/?' + urlencode(parameters))(current_request_scope, current_receive_call, current_send_call)
        if current_request_path.startswith('/management/frame/') and current_request_path.split('/')[3] in archive_services:
            return await Response(status_code=404)(current_request_scope, current_receive_call, current_send_call)
        direct_path = '/management/frame/hermes-direct'
        if (current_request_path.rstrip('/') == direct_path or
                (current_request_path.rstrip('/') == '/management' and
                 (current_query_values.get('review') or current_query_values.get('tool')) == ['hermes-direct'])):
            if current_request_scope['method'] not in ('GET', 'HEAD'):
                return await Response(status_code=405)(current_request_scope, current_receive_call, current_send_call)
            from urllib.parse import urlencode
            parameters = {key: values[0] for key, values in current_query_values.items() if key in ('job', 'session', 'search')}
            parameters['panel'] = 'jobs' if 'job' in parameters else 'capabilities'
            return await RedirectResponse('/management/frame/hermes-agent/?' + urlencode(parameters))(current_request_scope, current_receive_call, current_send_call)
        if current_request_path.startswith(direct_path + '/'):
            return await Response(status_code=404)(current_request_scope, current_receive_call, current_send_call)
        history_path = '/management/frame/operations-history'
        if current_request_scope.get('method') in ('GET', 'HEAD') and (
            current_request_path.rstrip('/') == history_path or
            (current_request_path.rstrip('/') == '/management' and current_query_values.get('tool') == ['operations-history'])
        ):
            from urllib.parse import urlencode
            parameters = {'panel': 'jobs'}
            for key in ('session', 'job'):
                if current_query_values.get(key):
                    parameters[key] = current_query_values[key][0]
            return await RedirectResponse('/management/frame/hermes-agent/?' + urlencode(parameters))(current_request_scope, current_receive_call, current_send_call)
        if current_request_path.startswith(history_path + '/'):
            return await Response(status_code=404)(current_request_scope, current_receive_call, current_send_call)
        if current_request_path.rstrip('/') == '/management/frame/character-review' or current_request_path.startswith('/management/frame/character-review/') or 'character-review' in current_query_values.get('tool', []):
            return await PlainTextResponse('캐릭터 표현 검수 페이지는 폐기되었습니다.', status_code=410)(current_request_scope, current_receive_call, current_send_call)
        if current_request_scope.get('method') == 'GET' and current_request_path.rstrip('/') == '/management':
            from workflow.common.management_catalog import REACT_REVIEW_PATHS
            tool = current_query_values.get('tool', [''])[0]
            if not tool and set(current_query_values) <= {'session', 'category'}:
                tool = 'hermes-agent'
            default_map_alias = tool == 'map-review' and not ('map' in current_query_values or 'mapKind' in current_query_values)
            if tool in REACT_REVIEW_PATHS and not default_map_alias:
                from urllib.parse import urlencode
                omitted = {'tool'} if tool == 'hermes-agent' else {'tool', 'category'}
                query = urlencode({key: values for key, values in current_query_values.items() if key not in omitted}, doseq=True)
                target = REACT_REVIEW_PATHS[tool] + ('?' + query if query else '')
                return await RedirectResponse(target)(current_request_scope, current_receive_call, current_send_call)
        if current_request_path.rstrip('/') in ('/character-animation/sprite-editor-v2', '/management/frame/sprite-editor-v2') or current_request_path.startswith('/management/frame/sprite-editor-v2/'):
            current_retired_response = Response('스프라이트 정규화 편집기 v2는 폐기되었습니다.', status_code=410)
            return await current_retired_response(current_request_scope, current_receive_call, current_send_call)
        if current_request_path.rstrip('/') in ('/wan22-animate', '/wan22-animate-generator') or current_request_path.startswith(('/wan22-animate/', '/wan22-animate-generator/', '/management/frame/wan22-animate-generator')) or 'wan22-animate-generator' in current_query_values.get('tool', []):
            return await PlainTextResponse('Wan2.2 Animate 생성기·모델·결과는 폐기되었습니다.', status_code=410)(current_request_scope, current_receive_call, current_send_call)
        if current_request_path.rstrip('/') == '/hy-motion-generator' or current_request_path.startswith(('/hy-motion-generator/', '/management/frame/hy-motion-generator')) or 'hy-motion-generator' in current_query_values.get('tool', []):
            current_retired_response = Response('HY-Motion 생성기와 결과는 폐기되었습니다. Kimodo를 사용하세요.', status_code=410)
            return await current_retired_response(current_request_scope, current_receive_call, current_send_call)
        if current_request_path.rstrip('/') == '/anny-attributes' or current_request_path.startswith(('/anny-attributes/', '/management/frame/anny-attributes', '/management/frame/anny-attribute-renderer')) or any(current_tool_value in ('anny-attributes','anny-attribute-renderer') for current_tool_value in current_query_values.get('tool', [])):
            current_retired_response = Response('ANNY 속성 렌더러·모델·결과는 폐기되었습니다.', status_code=410)
            return await current_retired_response(current_request_scope, current_receive_call, current_send_call)
        if current_request_path.rstrip('/') == '/anny-landmarks' or current_request_path.startswith(('/anny-landmarks/', '/management/frame/anny-landmarks')) or 'anny-landmarks' in current_query_values.get('tool', []):
            current_retired_response = Response('ANNY 해부학 기준점 페이지와 기능은 폐기되었습니다.', status_code=410)
            return await current_retired_response(current_request_scope, current_receive_call, current_send_call)
        if current_request_path.rstrip('/') == '/animation-separation' or current_request_path.startswith(('/animation-separation/', '/management/frame/animation-separation')) or 'animation-separation' in current_query_values.get('tool', []):
            current_retired_response = Response('캐릭터 레퍼런스 복장 분리 생성기와 이력은 폐기되었습니다.', status_code=410)
            return await current_retired_response(current_request_scope, current_receive_call, current_send_call)
        if retired_design_review('', current_request_path) or (
            current_request_path.rstrip('/') in ('', '/management', '/management/frame/static-review')
            and any(retired_design_review(value, '') for key in ('review', 'tool') for value in current_query_values.get(key, []))
        ):
            return await PlainTextResponse('디자인 시스템 검수 도구는 폐기되었습니다.', status_code=410)(current_request_scope, current_receive_call, current_send_call)
        if current_request_path.rstrip('/') == '/outfit-transfer' or current_request_path.startswith(('/outfit-transfer/', '/management/frame/outfit-transfer-generator')) or 'outfit-transfer-generator' in current_query_values.get('tool', []):
            current_retired_response = Response('복장 착용 생성기와 이력은 폐기되었습니다.', status_code=410)
            return await current_retired_response(current_request_scope, current_receive_call, current_send_call)
        if current_request_path.rstrip('/') == '/pose-transfer' or current_request_path.startswith(('/pose-transfer/', '/management/frame/pose-transfer-generator')) or 'pose-transfer-generator' in current_query_values.get('tool', []):
            current_retired_response = Response('포즈 변환 생성기와 결과는 폐기되었습니다.', status_code=410)
            return await current_retired_response(current_request_scope, current_receive_call, current_send_call)
        if current_request_scope.get('method')=='GET' and (current_request_path.rstrip('/') in ('/management','/management/frame/static-review') or current_request_path.endswith('/anchors.html')) and current_source_path.is_file():
            from workflow.common.sprite_review_redirect import resolve_sprite_review_redirect
            import json
            current_sprite_redirect=resolve_sprite_review_redirect(current_request_path,current_query_values,json.loads(current_source_path.read_text()).get('pages',[]))
            if current_sprite_redirect:
                return await RedirectResponse(current_sprite_redirect)(current_request_scope,current_receive_call,current_send_call)
        if current_request_scope.get('method') in ('GET', 'HEAD'):
            from workflow.common.management_catalog import game_review_document_path
            document_path = game_review_document_path(current_request_path)
            menu = current_request_path.rstrip('/') in ('/management', '/management/frame/static-review')
            identifier = (current_query_values.get('review') or current_query_values.get('tool') or [''])[0]
            if document_path or (menu and identifier.startswith('ui-')):
                from workflow.common.static_review_registry import load_static_review_paths
                registered = load_static_review_paths(current_source_path) if current_source_path.is_file() else {}
                if menu:
                    document_path = game_review_document_path(registered.get(identifier, ''))
                    if document_path:
                        from urllib.parse import urlencode
                        parameters = parse_qs(current_request_scope['query_string'].decode(), keep_blank_values=True)
                        query = urlencode({key: values for key, values in parameters.items()
                                           if key in ('locale', 'session', 'field', 'overview')}, doseq=True)
                        return await RedirectResponse(document_path + ('?' + query if query else ''))(current_request_scope, current_receive_call, current_send_call)
                elif any(game_review_document_path(path) == document_path for path in registered.values()):
                    document = current_root_path / document_path.lstrip('/')
                    if document.is_file():
                        return await FileResponse(document)(current_request_scope, current_receive_call, current_send_call)
                    # Native v2 bundles ship a module entry for each review rather than a physical HTML file.
                    if (document.parent.parent / 'manifest.json').is_file():
                        from gui.ui_assets import native_game_review_document
                        title = '전투 레이아웃'
                        response = Response(native_game_review_document(title), media_type='text/html')
                        return await response(current_request_scope, current_receive_call, current_send_call)
                if not menu:
                    return await PlainTextResponse('게시된 게임 검수 문서를 찾을 수 없습니다.', status_code=404)(current_request_scope, current_receive_call, current_send_call)
        if current_request_scope.get('method') in ('GET', 'HEAD') and current_request_path.rstrip('/') == '/management':
            from urllib.parse import urlencode
            from workflow.common.management_catalog import LEGACY_PAGE_IDENTIFIER_VALUES, load_manager_page_records, resolve_management_page_path
            identifier = (current_query_values.get('review') or current_query_values.get('tool') or [''])[0]
            identifier = LEGACY_PAGE_IDENTIFIER_VALUES.get(identifier, identifier)
            records = load_manager_page_records(current_source_path, current_animation_catalog=True) if identifier and current_source_path.is_file() else []
            selected = next((row for row in records if row['id'] == identifier), None)
            target = resolve_management_page_path(selected) if selected else None
            if identifier and not target:
                return await PlainTextResponse('등록된 관리 도구를 찾을 수 없습니다.', status_code=404)(current_request_scope, current_receive_call, current_send_call)
            destination = urlsplit(target or '/management/frame/hermes-agent/')
            parameters = parse_qs(destination.query, keep_blank_values=True)
            for key, values in current_query_values.items():
                if key not in ('tool', 'review') and (key != 'category' or not target):
                    parameters[key] = values
            query = urlencode(parameters, doseq=True)
            return await RedirectResponse(destination.path + ('?' + query if query else ''))(current_request_scope, current_receive_call, current_send_call)
        if current_request_path.rstrip('/') == '/management/frame/static-review' or current_request_path.startswith('/management/frame/static-review/'):
            return await PlainTextResponse('등록된 검수 화면을 찾을 수 없습니다.', status_code=404)(current_request_scope, current_receive_call, current_send_call)
        if current_request_path in LEGACY_MANAGEMENT_PATHS:
            current_redirect_value = RedirectResponse('/management/frame/' + LEGACY_MANAGEMENT_PATHS[current_request_path] + '/?' + current_request_scope.get('query_string', b'').decode())
            return await current_redirect_value(current_request_scope, current_receive_call, current_send_call)
        if current_request_path.startswith('/management/frame/kimodo-generator/'):
            return await Response(status_code=404)(current_request_scope, current_receive_call, current_send_call)
        elif current_request_path == '/management' or current_request_path.startswith(('/management/config', '/management/gradio_api/', '/management/assets/', '/management/theme', '/management/favicon')) or current_request_path == '/management/':
            return await Response(status_code=404)(current_request_scope,current_receive_call,current_send_call)
        elif current_request_path == '/' and current_source_path.is_file():
            current_query_text = current_request_scope.get('query_string', b'').decode()
            current_redirect_value = RedirectResponse('/management/' + '?' + current_query_text if current_query_text else '/management/frame/hermes-agent/')
            return await current_redirect_value(current_request_scope, current_receive_call, current_send_call)
        elif current_request_path in current_static_routes and current_query_values.get('embedded') != ['static']:
            current_redirect_value = RedirectResponse('/management/?' + current_request_scope.get('query_string', b'').decode())
            return await current_redirect_value(current_request_scope, current_receive_call, current_send_call)
        current_request_body = bytearray()
        while True:
            current_request_message = await current_receive_call()
            if current_request_message['type'] == 'http.disconnect':
                return
            current_request_body.extend(current_request_message.get('body', b''))
            if not current_request_message.get('more_body'):
                break
        current_response_value = await asyncio.to_thread(execute_legacy_request, current_handler_class, current_root_path, current_request_scope, bytes(current_request_body))
        await current_response_value(current_request_scope, current_receive_call, current_send_call)

    from typing import Literal

    @current_root_application.api_route('/management/assistant/mock-jobs', methods=['GET', 'POST'])
    @current_root_application.api_route('/management/frame/mock-animate-validation', methods=['GET'])
    @current_root_application.api_route('/management/frame/mock-animate-validation/', methods=['GET'])
    @current_root_application.api_route('/management/frame/mock-dwpose-validation', methods=['GET'])
    @current_root_application.api_route('/management/frame/mock-dwpose-validation/', methods=['GET'])
    @current_root_application.api_route('/management/frame/mock-progress-validation', methods=['GET'])
    @current_root_application.api_route('/management/frame/mock-progress-validation/', methods=['GET'])
    def retired_mock_validation():
        from fastapi import HTTPException
        raise HTTPException(410, '모의 검수 기능은 폐기되었습니다.')

    def require_flux_page(service):
        from fastapi import HTTPException
        if service not in ('flux-image', 'flux-prop', 'flux-vegetation', 'flux-billboard', 'flux-mannequin', 'flux-building', 'flux-character', 'flux-seamless', 'flux-expression'):
            raise HTTPException(404, '등록되지 않은 생성기 화면입니다.')

    def flux_page_manager(service):
        if service == 'flux-expression':
            from workflow.domains.image.flux_expression_generation import FluxExpressionGenerationManager
            return FluxExpressionGenerationManager()
        from workflow.domains.image.flux_image_generation import FluxImageGenerationManager
        return FluxImageGenerationManager(service)

    @current_root_application.get('/management/assistant/flux-expression-face')
    def flux_expression_face():
        return FileResponse(Path(__file__).resolve().parents[2] / 'baseline/player/default/default-face-front-v1.png')

    @current_root_application.get('/management/assistant/flux-defaults/{service}')
    def flux_page_defaults(service: str):
        from workflow.domains.image.flux_profiles import FLUX_IMAGE_PROFILE_RECORDS
        require_flux_page(service)
        if service == 'flux-expression':
            from workflow.domains.image.expression_generation import load_expression_configuration
            from workflow.domains.image.flux_expression_generation import FLUX_PROMPT_BASE_TEXT
            expressions = [dict(id=item['id'], label=item['label_ko'], text=FLUX_PROMPT_BASE_TEXT.format(expression=item['movement_prompt']))
                           for item in load_expression_configuration()['expressions']]
            return dict(label='표정', description='얼굴 참조 한 장과 표정을 선택하세요.', width=768, height=512,
                        minimum=1, prompt=expressions[0]['id'], expressions=expressions)
        label, description, width, height, minimum = FLUX_IMAGE_PROFILE_RECORDS[service]
        prompt = 'Top-down repeatable ground texture with even lighting. Material: ' if service == 'flux-seamless' else ''
        if service in ('flux-prop', 'flux-vegetation'):
            source = service.removeprefix('flux-') + '-qwen-prompt.txt'
            prompt = (Path(__file__).resolve().parents[2] / 'generators/image/config' / source).read_text().strip().replace('transparent background', 'plain background')
        guide = {}
        if service == 'flux-billboard':
            from workflow.domains.image.billboard_guide_prompt import BILLBOARD_LAYOUT_PROFILES, BILLBOARD_DEFAULT_SUBJECT
            guide = dict(layouts=BILLBOARD_LAYOUT_PROFILES, subject=BILLBOARD_DEFAULT_SUBJECT)
        if service == 'flux-character':
            body = importlib.import_module('generators.character-generator.body_references')
            guide = dict(guides=body.load_body_reference_catalog(), rolePrompt=body.BODY_REFERENCE_ROLE_PROMPT)
        if service == 'flux-building':
            from workflow.domains.image.building_prompt import BUILDING_STRUCTURE_RECORDS, describe_building_structure_label
            guide = {'guides': [dict(id=name, label=describe_building_structure_label(name),
                                       roof=row['roof'], entrance=row['entrance'])
                                   for name, row in BUILDING_STRUCTURE_RECORDS.items()]}
        if service == 'flux-mannequin':
            presets = importlib.import_module('generators.mannequin-generator.page.interface').MANNEQUIN_PRESET_RECORDS
            guide = {'stages': [{'id': key, 'label': row[0]} for key, row in presets.items()]}
        return dict(**guide, label=label, description=description, width=width, height=height, prompt=prompt, minimum=minimum)

    @current_root_application.get('/management/assistant/flux-building-guide/{name}')
    @current_root_application.get('/management/assistant/flux-character-guide/{name}')
    def flux_reference_guide(request: Request, name: str, thumbnail: bool = False):
        from fastapi import HTTPException
        from PIL import Image
        from workflow.domains.image.building_prompt import load_building_layout_preset
        try:
            load = load_building_layout_preset
            if request.url.path.startswith('/management/assistant/flux-character-guide/'):
                load = importlib.import_module('generators.character-generator.body_references').load_body_reference_image
            with load(name) as image, io.BytesIO() as output:
                if thumbnail:
                    image.thumbnail((320, 320), Image.Resampling.LANCZOS)
                image.save(output, format='PNG')
                return Response(output.getvalue(), media_type='image/png')
        except ValueError as error:
            raise HTTPException(404, str(error)) from error

    @current_root_application.get('/management/assistant/mannequin-stages')
    def mannequin_stages():
        presets = importlib.import_module('generators.mannequin-generator.page.interface').MANNEQUIN_PRESET_RECORDS
        return {'stages': [{'id': key, 'label': row[0]} for key, row in presets.items()]}

    @current_root_application.get('/management/assistant/mannequin-stage/{stage}')
    @current_root_application.get('/management/assistant/flux-mannequin-stage/{stage}')
    def flux_mannequin_stage(stage: str):
        import base64
        from fastapi import HTTPException
        presets = importlib.import_module('generators.mannequin-generator.page.interface')
        if stage not in presets.MANNEQUIN_PRESET_RECORDS:
            raise HTTPException(404, '등록되지 않은 마네킨 제작 단계입니다.')
        prompt, first, second = presets.load_mannequin_preset(stage)
        images = []
        for image in (first, second):
            if image is not None:
                with image, io.BytesIO() as output:
                    image.save(output, format='PNG')
                    images.append(base64.b64encode(output.getvalue()).decode('ascii'))
        width, height = (1024, 1024) if stage == 'face' else (768, 1152)
        return dict(prompt=prompt, images=images, width=width, height=height)

    @current_root_application.post('/management/assistant/flux-billboard-guide')
    def flux_billboard_guide(payload: dict):
        import io
        import base64
        from fastapi import HTTPException
        from workflow.domains.image.billboard_guide_prompt import compose_billboard_guide_prompt, load_billboard_guide_image
        layout = payload.get('layout')
        try:
            prompt = compose_billboard_guide_prompt(layout, payload.get('subject')).replace('transparent background', 'plain background')
            with load_billboard_guide_image(layout) as image, io.BytesIO() as output:
                image.save(output, format='PNG')
                return {'prompt': prompt, 'image': base64.b64encode(output.getvalue()).decode('ascii')}
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @current_root_application.get('/management/assistant/flux-seamless-comparison/{job}')
    def flux_seamless_comparison(job: str):
        from fastapi import HTTPException
        from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier
        from workflow.domains.image.flux_image_generation import FluxImageGenerationManager
        if not validate_service_job_identifier('flux-seamless', job):
            raise HTTPException(404, '생성 ID를 확인하세요.')
        directory = FluxImageGenerationManager('flux-seamless').job_storage_root / job
        metadata = directory / 'request.json'
        if directory.is_symlink() or metadata.is_symlink() or not metadata.is_file():
            raise HTTPException(404, '저장된 요청을 찾을 수 없습니다.')
        method = json.loads(metadata.read_text()).get('seamless_method', 'edge-blend')
        files = [('3×3 반복 검수', 'tiled-preview.png')]
        if method in ('edge-blend', 'circular-vae'):
            files.insert(0, ('일반 VAE 생성 원본', 'raw-result.png'))
        if method == 'circular-vae':
            files.append(('동일 잠재값 · 경계 보간 3×3', 'blend-preview.png'))
        return {'method': method, 'images': [
            {'label': label, 'url': f'/flux-seamless-generator/jobs/{job}/{name}'}
            for label, name in files if (directory / name).is_file() and not (directory / name).is_symlink()
        ]}

    @current_root_application.get('/management/assistant/qwen-circular-comparison/{job}')
    def qwen_circular_comparison(job: str):
        from fastapi import HTTPException
        from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier
        from workflow.domains.image.qwen_circular_generation import QwenCircularGenerationManager
        if not validate_service_job_identifier('qwen-21-circular',job):
            raise HTTPException(404,'생성 ID를 확인하세요.')
        root=QwenCircularGenerationManager().job_storage_root
        directory=root/job
        if root.is_symlink() or directory.is_symlink() or not directory.is_dir():
            raise HTTPException(404,'저장된 작업을 찾을 수 없습니다.')
        files=(('순환 결과','result.png'),('3×3 반복','tiled-preview.png'),('일반 VAE 기준','baseline.png'),('기준 3×3 반복','baseline-preview.png'))
        return {'images':[{'label':label,'url':f'/image-generation-21-circular/jobs/{job}/{name}'}
                          for label,name in files if not (directory/name).is_symlink() and (directory/name).is_file()]}

    @current_root_application.get('/management/assistant/flux-image-input/{job}')
    def flux_image_saved_input(job: str, service: str = "flux-image"):
        require_flux_page(service)
        import base64
        import io
        import json
        from fastapi import HTTPException
        from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier
        from workflow.domains.image.flux_image_generation import FluxImageGenerationManager
        from workflow.domains.image.flux_input_restore import restore_flux_image_inputs

        if not validate_service_job_identifier(service, job):
            raise HTTPException(404, '생성 ID를 확인하세요.')
        root = flux_page_manager(service).job_storage_root
        directory = root / job
        path = directory / 'request.json'
        if directory.is_symlink() or path.is_symlink() or not path.is_file():
            raise HTTPException(404, '저장된 입력을 찾을 수 없습니다.')
        try:
            record = {'id': job, 'request': json.loads(path.read_text())}
            if service == 'flux-expression':
                from workflow.domains.image.flux_expression_generation import restore_flux_expression_inputs
                first, prompt, width, height, seed, tag, translation = restore_flux_expression_inputs(record, root)
                second, steps = None, 16
            else:
                restored = restore_flux_image_inputs(record, service, root)
                prompt, first, second, width, height, steps, seed, tag = restored[:8]
                translation = restored[8] if service != 'flux-building' else ''
            if not isinstance(prompt, str) or not isinstance(translation, str):
                raise ValueError('저장된 번역 입력을 확인하세요.')
            images = []
            for reference in (first, second):
                if reference is not None:
                    with io.BytesIO() as output:
                        reference.save(output, format='PNG')
                        images.append(base64.b64encode(output.getvalue()).decode('ascii'))
        except (ValueError, OSError) as error:
            raise HTTPException(422, str(error)) from error
        return {'id': job, 'request': dict(prompt=prompt, width=width, height=height, seed=seed, tag=tag,
                                           translation_source_ko=translation, steps=steps), 'images': images}

    @current_root_application.post('/management/assistant/flux-image-preview')
    def flux_image_preview(payload: dict, service: str = "flux-image"):
        require_flux_page(service)
        from fastapi import HTTPException
        from workflow.domains.image.flux_image_generation import FluxImageGenerationManager
        if payload.get('action') != 'generate':
            raise HTTPException(422, '이미지 생성 입력을 확인하세요.')
        try:
            request = flux_page_manager(service).validate_generation_request(payload)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        return {'prompt': request['prompt'], 'translation': request.get('translation_source_ko') or request.get('building_design_ko')}

    @current_root_application.get('/management/assistant/kimodo-defaults')
    def kimodo_defaults():
        from generators.kimodo.contracts import KIMODO_DEFAULT_SETTINGS
        return {key: KIMODO_DEFAULT_SETTINGS[key] for key in ("prompt", "frames", "steps", "seed")}

    @current_root_application.get('/management/assistant/kimodo-generation-template')
    def kimodo_generation_template():
        from generators.kimodo.contracts import KIMODO_DEFAULT_SETTINGS, KIMODO_DIRECTION_RECORDS
        inputs = {key: value for key, value in KIMODO_DEFAULT_SETTINGS.items() if key != "schema_version"}
        return {"inputs": {**inputs, "camera_elevation_degrees": 0}, "directions": KIMODO_DIRECTION_RECORDS}

    @current_root_application.get('/management/assistant/kimodo-input/{job}')
    def kimodo_saved_input(job: str):
        import base64
        import json
        from PIL import Image
        from fastapi import HTTPException
        from generators.kimodo.contracts import KIMODO_JOB_STORAGE
        from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier
        from workflow.domains.kimodo.keyframe_storage import hash_kimodo_keyframe_source, validate_kimodo_job_keyframe_snapshots

        directory = KIMODO_JOB_STORAGE / job
        path = directory / "request.json"
        if not validate_service_job_identifier("kimodo", job) or directory.is_symlink() or path.is_symlink() or not path.is_file():
            raise HTTPException(404, "저장된 입력을 찾을 수 없습니다.")
        try:
            saved = json.loads(path.read_text())
            if not isinstance(saved, dict) or not isinstance(saved.get('references', []), list) or not isinstance(saved.get('keyframes', []), list):
                raise ValueError('저장된 Kimodo 입력 형식을 확인하세요.')
            template = kimodo_generation_template()
            inputs = {key: saved.get(key, default) for key, default in template["inputs"].items()}
            if saved.get("action") == "reference-analysis":
                inputs.update(prompt="", directions=template["inputs"]["directions"])
            else:
                inputs.update(directions=saved.get("directions", ["front_left"]), openpose_scale_percent=saved.get("openpose_scale_percent", 100))
            references = []
            for index, name in enumerate(saved.get("references", []), 1):
                if index > 8 or name != f"reference-{index}.png":
                    raise ValueError("참조 PNG 기록을 확인하세요.")
                image = directory / name
                if image.is_symlink() or not image.is_file() or image.stat().st_size > 3000000:
                    raise ValueError("참조 PNG 사본을 확인하세요.")
                image_bytes = image.read_bytes()
                try:
                    with Image.open(io.BytesIO(image_bytes)) as decoded:
                        if decoded.format != 'PNG':
                            raise ValueError('참조 PNG 사본을 확인하세요.')
                        decoded.load()
                except Image.DecompressionBombError as error:
                    raise ValueError('참조 PNG의 크기가 너무 큽니다.') from error
                references.append({"name": name, "data": base64.b64encode(image_bytes).decode("ascii")})
            rows = saved.get("keyframes", [])
            hashes = {}
            if rows:
                validate_kimodo_job_keyframe_snapshots(directory, saved)
                hashes = {row["id"]: hash_kimodo_keyframe_source(row["source"]["files"]) for row in saved["keyframe_snapshots"]}
            elif saved.get("endpoint_pose_id") == "relaxed-standing-v1":
                rows = [{"id": "b0000000000000000000000000000004", "frame": frame} for frame in (1, inputs["frames"])]
            elif saved.get("endpoint_pose_id"):
                raise ValueError("이전 기준 자세를 확인하세요.")
            attachments = {field: json.dumps(saved[field], ensure_ascii=False, allow_nan=False)
                           for field in ("proportion_reviewed_multiview", "proportion_face_anchor_calibration", "proportion_joint_edits")
                           if saved.get(field)}
            return {**template, "inputs": inputs, "references": references, "attachments": attachments,
                    "rows": rows, "hashes": hashes, "segments": saved.get("segment_frames", []),
                    "angles": saved.get("proportion_multiview_angles", []), "hip": saved.get("proportion_projected_hip", False)}
        except (KeyError, OSError, ValueError, TypeError) as error:
            raise HTTPException(422, str(error)) from error

    @current_root_application.post('/management/assistant/kimodo-generation-review')
    def review_kimodo_generation(inputs: dict, serialized: bool = False):
        import json
        from fastapi import HTTPException
        from generators.kimodo.contracts import validate_kimodo_request
        if inputs.keys() - {"proportion_joint_edits", "keyframes", "keyframe_source_hashes", "segment_frames", "proportion_images", "proportion_multiview_angles",
                            "proportion_reviewed_multiview", "proportion_projected_hip", "proportion_face_anchor_calibration"} != kimodo_generation_template()["inputs"].keys():
            raise HTTPException(422, "생성 폼의 입력 항목을 확인하세요.")
        request = {**inputs, "action": "generate"}
        try:
            for field in ("proportion_reviewed_multiview", "proportion_face_anchor_calibration", "proportion_joint_edits"):
                if isinstance(request.get(field), str):
                    request[field] = json.loads(request[field])
            validated = validate_kimodo_request(request)
            if "proportion_images" in request:
                request["proportion_images"] = validated["images"]
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        if serialized:
            return {"request_json": json.dumps(request, ensure_ascii=False, separators=(",", ":"), allow_nan=False)}
        return {"request": request}

    @current_root_application.post('/management/assistant/kimodo-multiview-report')
    def review_kimodo_observations(inputs: dict):
        from fastapi import HTTPException
        from generators.kimodo.multiview_review_report import build_multiview_review_report
        import base64
        import io
        from generators.kimodo.reference_review import render_bound_review_overlay, select_multiview_review_rows
        try:
            # Preserve Python numeric representations used by the observation digest.
            import json
            for key in ("observations", "skeleton", "heldout"):
                if isinstance(inputs.get(key), str):
                    inputs[key] = json.loads(inputs[key])
            report = build_multiview_review_report(inputs["observations"], inputs["skeleton"], inputs.get("heldout"))
            preview = {}
            if "image" in inputs:
                from PIL import Image
                raw = base64.b64decode(inputs["image"], validate=True)
                overlay, _ = render_bound_review_overlay(raw, inputs["skeleton"], report)
                from generators.kimodo.multiview_reviewed_bundle import REVIEWED_BUNDLE_SCHEMA_VERSION, validate_reviewed_multiview_bundle
                from workflow.domains.image.three_reference_generation import decode_reference_image
                import hashlib
                candidate = {"schema": REVIEWED_BUNDLE_SCHEMA_VERSION, "reference_observations": inputs["observations"],
                             "skeleton": inputs["skeleton"]}
                try:
                    png = decode_reference_image(inputs["image"], composite_transparent_background=True)
                    checked = validate_reviewed_multiview_bundle(candidate, [hashlib.sha256(png).hexdigest()])
                    preview["bundle_json"] = json.dumps(checked, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                except (KeyError, TypeError, ValueError) as error:
                    preview["bundle_error"] = str(error)
                with io.BytesIO() as output:
                    overlay.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
                    overlay.save(output, "PNG")
                    preview["joint_weights"] = inputs["skeleton"]["joint_weight_table"]
                    preview["overlay_png"] = base64.b64encode(output.getvalue()).decode("ascii")
            return {**preview, "views": [{"angle": view["fitted_yaw_degrees"],
                               "rows": select_multiview_review_rows(report, view["observation"])}
                              for view in report["views"]], "limitations": report["limitations"]}
        except (KeyError, IndexError, AttributeError, TypeError, ValueError, OSError) as error:
            raise HTTPException(422, f"검수 입력 오류 · {error}") from error

    @current_root_application.post('/management/assistant/kimodo-joint-weights')
    def review_kimodo_weights(weights: dict):
        from fastapi import HTTPException
        from generators.kimodo.multiview_joint_weights import validate_multiview_joint_weights
        try:
            validate_multiview_joint_weights(weights)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        return weights

    @current_root_application.get('/management/assistant/kimodo-prompt-examples')
    def kimodo_prompt_examples():
        from generators.kimodo.form_inputs import load_kimodo_examples
        return [{key: example[key] for key in ("id", "label", "prompt")}
                for example in load_kimodo_examples().values()]

    @current_root_application.get('/management/assistant/kimodo-reference-examples')
    def kimodo_reference_examples():
        from generators.kimodo.form_inputs import load_proportion_examples
        return [{"id": key, "label": example["label"]} for key, example in load_proportion_examples().items()]

    @current_root_application.get('/management/assistant/kimodo-reference-examples/{identifier}')
    def kimodo_reference_example(identifier: str):
        import base64
        from fastapi import HTTPException
        from generators.kimodo.form_inputs import load_proportion_examples
        example = load_proportion_examples().get(identifier)
        if example is None:
            raise HTTPException(404, "신체 비율 예시를 찾을 수 없습니다.")
        return [{"name": Path(filename).name, "data": base64.b64encode(Path(filename).read_bytes()).decode("ascii")}
                for filename in example["images"]]

    @current_root_application.get('/management/assistant/kimodo-prompt-examples/{identifier}')
    def kimodo_prompt_example(identifier: str):
        from fastapi import HTTPException
        from generators.kimodo.form_inputs import load_kimodo_examples
        example = load_kimodo_examples().get(identifier)
        if example is None:
            raise HTTPException(404, "동작 예시를 찾을 수 없습니다.")
        references = kimodo_reference_example(example["reference_example"]) if example.get("reference_example") else []
        return {**example, "references": references}

    @current_root_application.post('/management/assistant/kimodo-proposal-review')
    def review_kimodo_proposal(inputs: dict):
        from fastapi import HTTPException
        from workflow.domains.hermes_agent.delegation_proposal import validate_kimodo_proposal_inputs
        try:
            return {"request": validate_kimodo_proposal_inputs(inputs)}
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @current_root_application.get('/management/assistant/heartmula-examples')
    def heartmula_examples():
        from generators.music.examples import load_music_examples
        return load_music_examples('music-heartmula')

    def register_audio_input_routes(prefix, service):
        music = service == 'music-heartmula'

        @current_root_application.get(prefix)
        def sound_effect_defaults():
            from generators.music.contracts import load_music_defaults
            defaults = load_music_defaults(service)
            return {key: defaults[key] for key in ('prompt', 'seed', 'loop_request')} | {'tag': ''} | (dict(lyrics='', duration_seconds=defaults['duration_seconds']) if music else {})

        @current_root_application.get(prefix + '/{job}')
        def sound_effect_saved_input(job: str):
            from fastapi import HTTPException
            from generators.music.contracts import read_music_record, validate_music_request
            from workflow.domains.music.generation import MusicGenerationManager
            try:
                directory = MusicGenerationManager(service).resolve_music_job(job)
            except ValueError as error:
                raise HTTPException(404, '오디오 작업을 찾을 수 없습니다.') from error
            path = directory / 'request.json'
            if path.is_symlink() or not path.is_file():
                raise HTTPException(404, '저장된 입력을 찾을 수 없습니다.')
            try:
                saved = read_music_record(path)
                if saved['action'] != 'generate':
                    raise ValueError('모델 준비 작업에는 생성 입력이 없습니다.')
                fields = ('prompt', 'duration_seconds', 'seed', 'loop_request', 'tag') + (('lyrics',) if music else ())
                inputs = validate_music_request(service, {key: saved[key] for key in fields})
            except (KeyError, TypeError, ValueError, OSError) as error:
                raise HTTPException(422, '저장된 오디오 생성 입력을 확인하세요.') from error
            return {'id': job, 'request': {key: inputs[key] for key in ('prompt', 'seed', 'loop_request', 'tag') + (('lyrics','duration_seconds') if music else ())}}

        @current_root_application.post(prefix)
        def sound_effect_preview(payload: dict):
            from generators.music.contracts import build_music_request
            from fastapi import HTTPException
            if payload.get('action') != 'generate':
                raise HTTPException(422, '오디오 생성 입력을 확인하세요.')
            try:
                request = build_music_request(service, payload)
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
            return {'final_prompt': request['final_prompt']}

    register_audio_input_routes('/management/assistant/sfx-input', 'sfx-dasheng-audiogen')
    register_audio_input_routes('/management/assistant/heartmula-input', 'music-heartmula')

    @current_root_application.post('/management/assistant/animate-video-info')
    async def animate_video_info(request: Request):
        import tempfile
        from generators.wan_animate2.contracts import ANIMATE_MAXIMUM_BYTES, inspect_animate_video
        with tempfile.NamedTemporaryFile(suffix='.mp4') as video:
            async for chunk in request.stream():
                if video.tell() + len(chunk) > ANIMATE_MAXIMUM_BYTES:
                    return JSONResponse({'error':'MP4는 32MiB 이하여야 합니다.'},status_code=413)
                video.write(chunk)
            video.flush()
            video.seek(0)
            if video.read(8)[4:8] != b'ftyp':
                return JSONResponse({'error':'MP4 영상을 선택하세요.'},status_code=422)
            try:
                return await asyncio.to_thread(inspect_animate_video,video.name)
            except (ValueError,OSError) as problem:
                return JSONResponse({'error':str(problem)},status_code=422)

    @current_root_application.get('/management/assistant/animate-input/{job}/{part}')
    def animate_input(job: str, part: Literal["request", "reference", "motion", "motion-thumbnail"]):
        from generators.wan_animate2.contracts import ANIMATE_JOB_STORAGE
        from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier
        from workflow.common.video_attachment_verification import verify_saved_video_attachments
        if not validate_service_job_identifier('wan22-animate2', job):
            return Response(status_code=404)
        directory = ANIMATE_JOB_STORAGE / job
        names = {"request": "request.json", "reference": "reference-1.png", "motion": "driving.mp4"}
        if directory.is_symlink() or any((directory / name).is_symlink() or not (directory / name).is_file() for name in names.values()):
            return Response(status_code=404)
        try:
            request = json.loads((directory / names['request']).read_bytes())
            fields = {key:request[key] for key in ("prompt", "frames", "steps", "seed")}
            fields['lora_mode'] = request.get('lora_mode', 'none')
            if request["references"] != [names["reference"]] or not isinstance(fields["prompt"], str) or any(type(fields[key]) is not int for key in ("frames","steps","seed")):
                raise ValueError("입력 기록 오류")
            if fields['lora_mode'] not in ('none', 'lightx2v'):
                raise ValueError('LoRA 기록 오류')
            verify_history_reference_snapshots(directory, request)
            verify_saved_video_attachments(directory, request, ('driving_video',))
        except (KeyError, TypeError, ValueError, OSError):
            return Response(status_code=422)
        if part == "motion-thumbnail":
            return saved_video_thumbnail(directory / names['motion'])
        if part != "request":
            return FileResponse(directory / names[part], media_type={"reference":"image/png", "motion":"video/mp4"}[part])
        prefix = "/management/assistant/animate-input/" + job
        return {"id":job, "request":fields, "reference":prefix+"/reference", "motion":prefix+"/motion"}

    @current_root_application.get('/management/assistant/vace-input/{job}/{part}')
    def vace_input(job: str, part: str):
        from generators.wan_vace.contracts import VACE_JOB_STORAGE, VACE_DEFAULT_SETTINGS
        from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier
        from workflow.common.video_attachment_verification import verify_saved_video_attachments
        if not validate_service_job_identifier('wan22-vace', job):
            return Response(status_code=404)
        directory = VACE_JOB_STORAGE / job
        metadata = directory / 'request.json'
        if directory.is_symlink() or metadata.is_symlink() or not metadata.is_file():
            return Response(status_code=404)
        try:
            request = json.loads(metadata.read_bytes())
            if not isinstance(request, dict):
                raise ValueError('입력 기록 오류')
            fields = {key:request.get(key, value) for key,value in VACE_DEFAULT_SETTINGS.items()}
            fields['model_profile'] = request.get('model_profile', 'official-bf16-resident-v1')
            if 'fighting_strength' in request:
                fields['fighting_strength'] = request['fighting_strength']
            fields.update({key: request[key] for key in ('prompt', 'negative_prompt')})
            mode = fields['mode']
            if mode not in ('text', 'reference', 'first_frame', 'pose', 'video_edit', 'video_condition'):
                raise ValueError('입력 모드 오류')
            names = {} if mode == 'text' else {'reference':'reference-1.png'}
            if mode == 'pose':
                names['pose_video'] = 'pose-video.mp4'
            if mode in ('video_edit','video_condition'):
                names['edit_video'] = 'edit-video.mp4'
            if mode == 'video_edit':
                names['edit_mask'] = 'edit-mask.mp4'
            if request['references'] != ([names['reference']] if 'reference' in names else []):
                raise ValueError('참조 사본 불일치')
            if 'reference' in names:
                verify_history_reference_snapshots(directory, request)
            verify_saved_video_attachments(directory, request, tuple(key for key in names if key != 'reference'))
        except (ValueError, OSError, TypeError, KeyError):
            return Response(status_code=422)
        if any((directory/name).is_symlink() or not (directory/name).is_file() for name in names.values()):
            return Response(status_code=404)
        if part == 'request':
            return {'id':job, 'request':fields, 'attachments':list(names)}
        if part.endswith('-thumbnail'):
            video_part = part.removesuffix('-thumbnail')
            if video_part not in ('pose_video', 'edit_video', 'edit_mask') or video_part not in names:
                return Response(status_code=404)
            return saved_video_thumbnail(directory / names[video_part])
        if part not in names:
            return Response(status_code=404)
        return FileResponse(directory/names[part], media_type='image/png' if part=='reference' else 'video/mp4')

    @current_root_application.post('/management/assistant/story-preview')
    async def preview_story_document(request: Request):
        from workflow.common.story_preview import request_story_preview
        from workflow.common.management_gateway import parse_management_request_json
        if request.headers.get('content-type', '').split(';')[0] != 'application/json':
            return JSONResponse({'error': 'JSON 요청이 필요합니다.'}, status_code=415)
        current_request_data = bytearray()
        async for current_request_chunk in request.stream():
            if len(current_request_data) + len(current_request_chunk) > 500000:
                return JSONResponse({'error': '검수 요청은 500KB 이하여야 합니다.'}, status_code=413)
            current_request_data.extend(current_request_chunk)
        try:
            current_request_payload = parse_management_request_json(current_request_data.decode('utf-8'))
            return await asyncio.to_thread(request_story_preview, payload=current_request_payload)
        except (ValueError, RuntimeError, OSError) as current_request_error:
            return JSONResponse({'error': str(current_request_error)}, status_code=422)

    @current_root_application.get('/management/assistant/story-music/{asset}')
    def preview_story_music(asset: str):
        from starlette.responses import FileResponse
        from workflow.common.story_preview import resolve_story_music
        try:
            return FileResponse(resolve_story_music(asset), media_type='audio/mpeg')
        except (KeyError, ValueError, OSError):
            return Response(status_code=404)

    @current_root_application.get('/management/assistant/story-image/{asset}')
    def preview_story_illustration(asset: str):
        from workflow.common.story_preview import request_story_preview
        try:
            return Response(request_story_preview(asset=asset), media_type='image/webp', headers={'Cache-Control': 'private, max-age=300'})
        except (ValueError, RuntimeError, OSError):
            return Response(status_code=404)

    @current_root_application.post('/management/assistant/billboard-registration-review')
    async def billboard_registration_review(request: Request):
        from workflow.common.management_gateway import parse_management_request_json
        from workflow.domains.map_assets.registration import validate_billboard_registration
        content = bytearray()
        async for chunk in request.stream():
            if len(content) + len(chunk) > 2_000_000:
                return JSONResponse({'error': '등록 요청 JSON은 2MB 이하여야 합니다.'}, status_code=413)
            content.extend(chunk)
        try:
            payload = parse_management_request_json(content.decode('utf-8'))
            await asyncio.to_thread(validate_billboard_registration, payload)
        except (ValueError, KeyError, TypeError, OSError) as error:
            return JSONResponse({'error': str(error)}, status_code=422)
        return JSONResponse(payload)

    @current_root_application.get('/management/assistant/field-renderer.mjs')
    def assistant_field_renderer():
        import yaml
        manifest = Path(__file__).resolve().parents[2] / 'gui/ui/map/vendor/field-renderer/manifest.yaml'
        version = yaml.safe_load(manifest.read_text())['version']
        return RedirectResponse(f'/isloon-map-review/vendor/field-renderer/{version}/field-renderer.mjs')

    @current_root_application.get('/management/assistant/building-image/{texture}')
    def building_image(texture: str):
        import re
        from workflow.common.map_tile_assets import load_registered_tiles, resolve_registered_asset
        if not re.fullmatch(r'town-[a-z0-9-]+-v[1-9][0-9]*|ward-tower-v1', texture):
            return Response(status_code=404)
        root, records = load_registered_tiles()
        relative = 'assets/buildings/' + texture + '.png'
        if relative not in records:
            return Response(status_code=404)
        path, _ = resolve_registered_asset(relative, root, records, 'assets/buildings')
        return FileResponse(path, media_type='image/png')

    @current_root_application.get('/management/assistant/fun-template')
    def fun_template():
        from generators.wan_fun.contracts import FUN_DEFAULT_SETTINGS, FUN_MAX_FRAME_COUNT, FUN_MAX_SEED_VALUE
        from generators.wan_fun.page.examples import FUN_MODEL_CHOICES, load_fun_example_catalog
        return {'defaults': dict(FUN_DEFAULT_SETTINGS, model_profile='wan22-14b'),
                'maximum_frames': FUN_MAX_FRAME_COUNT, 'maximum_seed': FUN_MAX_SEED_VALUE,
                'models': [{'id': key, 'label': label} for label, key in FUN_MODEL_CHOICES],
                'examples': [{'id': key, 'label': label} for key, label in load_fun_example_catalog().items()]}

    @current_root_application.get('/management/assistant/fun-example/{identifier}')
    def fun_example(identifier: str):
        from generators.wan_fun.page.examples import load_fun_example_catalog, read_fun_example_request
        if identifier not in load_fun_example_catalog():
            return Response(status_code=404)
        from generators.wan_fun.page.examples import FUN_EXAMPLE_STORAGE_ROOT
        from generators.wan_fun.video_input import inspect_fun_pose_video
        maximum, summary = inspect_fun_pose_video(FUN_EXAMPLE_STORAGE_ROOT / identifier / 'pose-input.mp4')
        return {'id': identifier, 'request': read_fun_example_request(identifier),
                'video': {'maximum_frames': maximum, 'summary': summary}}

    @current_root_application.post('/management/assistant/fun-video-info')
    async def fun_video_info(request: Request):
        import tempfile
        from generators.wan_fun.video_input import FUN_VIDEO_MAXIMUM_BYTES, inspect_fun_pose_video
        with tempfile.NamedTemporaryFile(suffix='.mp4') as video:
            async for chunk in request.stream():
                if video.tell() + len(chunk) > FUN_VIDEO_MAXIMUM_BYTES:
                    return JSONResponse({'summary': 'MP4 최대 크기는 32MiB입니다.'}, status_code=413)
                video.write(chunk)
            video.flush()
            maximum, summary = await asyncio.to_thread(inspect_fun_pose_video, video.name)
        return JSONResponse({'maximum_frames': maximum, 'summary': summary}, status_code=200 if maximum else 422)

    @current_root_application.get('/management/assistant/fun-input/{job}')
    def fun_saved_input(job: str):
        import base64
        import hashlib
        from generators.wan_fun.contracts import validate_fun_request, reject_retired_rgb_input
        from generators.wan_fun.video_input import inspect_fun_pose_video
        from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier
        from workflow.domains.hermes_agent.video_operations import make_hermes_video_source_manager
        if not validate_service_job_identifier('wan22-fun-control', job):
            return Response(status_code=404)
        root = Path(make_hermes_video_source_manager('wan22-fun-control').job_storage_root)
        directory = root / job
        metadata = directory / 'request.json'
        if root.is_symlink() or directory.is_symlink() or metadata.is_symlink() or not metadata.is_file():
            return Response(status_code=404)
        try:
            saved = verify_fun_saved_pose(directory)
            reject_retired_rgb_input(saved)
            if saved.get('pose_video_file') != 'pose-input.mp4' or saved.get('references') != ['reference-1.png']:
                raise ValueError('처리된 포즈 MP4와 참조 이미지가 있는 작업만 복원할 수 있습니다.')
            video = directory / 'pose-input.mp4'
            image = directory / 'reference-1.png'
            if video.is_symlink() or image.is_symlink():
                raise ValueError('입력 사본 경로 오류')
            data = video.read_bytes()
            if saved.get('pose_video_sha256') and hashlib.sha256(data).hexdigest() != saved['pose_video_sha256']:
                raise ValueError('입력 포즈 영상 사본이 변경되었습니다.')
            fields = ('action', 'prompt', 'negative_prompt', 'control_type', 'width', 'height',
                      'frames', 'steps', 'seed', 'flow_shift', 'guidance_scale', 'switch_ratio')
            draft = {key: saved[key] for key in fields}
            draft.update(model_profile=saved.get('model_profile', 'wan22-14b'),
                         images=[base64.b64encode(image.read_bytes()).decode()],
                         pose_video=base64.b64encode(data).decode())
            validate_fun_request(draft)
            maximum, summary = inspect_fun_pose_video(video)
        except (OSError, KeyError, TypeError, ValueError):
            return JSONResponse({'detail': '저장된 참조 이미지 또는 포즈 영상으로 입력을 복원할 수 없습니다.'}, status_code=422)
        return JSONResponse({'id': job, 'request': draft, 'video': {'maximum_frames': maximum, 'summary': summary}},
                            headers={'Cache-Control': 'no-store'})

    @current_root_application.get('/management/assistant/fun-pose/{job}')
    def fun_pose_input(job: str):
        from workflow.domains.hermes_agent.video_operations import make_hermes_video_source_manager
        from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier
        if not validate_service_job_identifier('wan22-fun-control', job):
            return Response(status_code=404)
        root = Path(make_hermes_video_source_manager('wan22-fun-control').job_storage_root)
        directory = root / job
        path = directory / 'pose-input.mp4'
        if root.is_symlink() or directory.is_symlink() or path.is_symlink() or not path.is_file():
            return Response(status_code=404)
        try:
            verify_fun_saved_pose(directory)
        except (OSError, KeyError, TypeError, ValueError):
            return Response(status_code=422)
        return FileResponse(path, media_type='video/mp4', headers={'Cache-Control':'no-store'})

    @current_root_application.get('/management/assistant/fun-pose-thumbnail/{job}')
    def fun_pose_thumbnail(job: str):
        from workflow.domains.hermes_agent.video_operations import make_hermes_video_source_manager
        from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier
        if not validate_service_job_identifier('wan22-fun-control', job):
            return Response(status_code=404)
        root = Path(make_hermes_video_source_manager('wan22-fun-control').job_storage_root)
        directory = root / job
        path = directory / 'pose-input.mp4'
        if root.is_symlink() or directory.is_symlink() or path.is_symlink() or not path.is_file():
            return Response(status_code=404)
        try:
            verify_fun_saved_pose(directory)
        except (OSError, KeyError, TypeError, ValueError):
            return Response(status_code=422)
        return saved_video_thumbnail(path)

    @current_root_application.get('/management/assistant/minimax-h3-ref2va-input/{job}/preview')
    async def minimax_h3_ref2va_preview(job: str):
        from workflow.generators.minimax_h3_ref2va.contracts import JOB_STORAGE
        from workflow.domains.minimax_h3_ref2va.input_restore import load_saved_input
        import subprocess
        def render():
            try:
                load_saved_input(JOB_STORAGE, job)
                import imageio_ffmpeg
                result = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-nostdin', '-hide_banner', '-loglevel', 'error',
                    '-i', str(JOB_STORAGE / job / 'edit-video.mp4'), '-map', '0:v:0', '-an', '-c:v', 'libx264',
                    '-pix_fmt', 'yuv420p', '-movflags', 'frag_keyframe+empty_moov', '-f', 'mp4', 'pipe:1'],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=45, check=True)
                if len(result.stdout) > 32 * 1024 * 1024 or result.stdout[4:8] != b'ftyp':
                    raise ValueError('미리보기 변환 실패')
                return Response(result.stdout, media_type='video/mp4', headers={'Cache-Control':'private, max-age=3600'})
            except (ImportError, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
                return Response(status_code=422)
        return await asyncio.to_thread(render)

    @current_root_application.get('/management/assistant/minimax-h3-ref2va-input/{job}')
    async def minimax_h3_ref2va_input(job: str):
        from workflow.generators.minimax_h3_ref2va.contracts import JOB_STORAGE
        from workflow.domains.minimax_h3_ref2va.input_restore import load_saved_input
        try:
            return JSONResponse(await asyncio.to_thread(load_saved_input, JOB_STORAGE, job), headers={'Cache-Control':'no-store'})
        except (ValueError, OSError, KeyError, TypeError):
            return JSONResponse({'detail':'저장된 입력 또는 영상 사본을 확인할 수 없습니다.'}, status_code=422)

    @current_root_application.get('/management/assistant/minimax-h3-image-input/{job}')
    def minimax_h3_image_input(job: str):
        from generators.minimax_h3_image.contracts import STORAGE
        from workflow.domains.minimax_h3_image.input_restore import load_saved_input
        try:
            return JSONResponse(load_saved_input(STORAGE, job), headers={'Cache-Control':'no-store'})
        except (ValueError, OSError, KeyError, TypeError):
            return JSONResponse({'detail':'저장된 입력 또는 참조 이미지를 확인할 수 없습니다.'}, status_code=422)

    @current_root_application.get('/management/assistant/minimax-h3-i2v-input/{job}')
    def minimax_h3_i2v_input(job: str):
        from generators.minimax_h3.contracts import JOB_STORAGE
        from workflow.domains.minimax_h3.input_restore import load_saved_input
        try:
            return JSONResponse(load_saved_input(JOB_STORAGE, job), headers={'Cache-Control':'no-store'})
        except (ValueError, OSError, KeyError, TypeError):
            return JSONResponse({'detail':'저장된 입력 또는 참조 이미지를 확인할 수 없습니다.'}, status_code=422)

    @current_root_application.get('/management/assistant/wan22-i2v-input/{job}')
    def wan22_i2v_input(job: str):
        from generators.wan_i2v.contracts import JOB_STORAGE
        from workflow.domains.wan_i2v.input_restore import load_saved_input
        try:
            return JSONResponse(load_saved_input(JOB_STORAGE, job), headers={'Cache-Control':'no-store'})
        except (ValueError, OSError, KeyError, TypeError):
            return JSONResponse({'detail':'저장된 입력 또는 참조 이미지를 확인할 수 없습니다. 이력을 확인한 뒤 다시 시도하세요.'}, status_code=422)

    @current_root_application.get('/management/assistant/wan21-i2v-input/{job}')
    def wan21_i2v_input(job: str):
        from generators.wan21_i2v.worker import JOB_STORAGE
        from workflow.domains.wan21_i2v.input_restore import load_saved_input
        try:
            return JSONResponse(load_saved_input(JOB_STORAGE, job), headers={'Cache-Control':'no-store'})
        except (ValueError, OSError, KeyError, TypeError):
            return JSONResponse({'detail':'저장된 입력 또는 참조 이미지를 확인할 수 없습니다. 이력을 확인한 뒤 다시 시도하세요.'}, status_code=422)

    @current_root_application.get('/management/assistant/vace-template')
    def vace_template():
        from generators.wan_vace.contracts import VACE_DEFAULT_SETTINGS, VACE_MAXIMUM_SEED_VALUE
        from generators.wan_vace.page.inputs import VACE_INPUT_CHOICES, VACE_MODE_HELP_TEXT
        return {"defaults": VACE_DEFAULT_SETTINGS, "maximum_seed": VACE_MAXIMUM_SEED_VALUE,
                "modes": [{"id": mode, "label": label, "help": VACE_MODE_HELP_TEXT[mode]}
                          for label, mode in VACE_INPUT_CHOICES]}

    @current_root_application.get('/management/assistant/layered-output/{job}/{attempt}/{index}')
    def layered_output(job: str, attempt: str, index: int):
        import re
        from workflow.generators.qwen_image_layered.assets import JOBS
        if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2}-[a-f0-9]{8}', job) or not re.fullmatch('[a-f0-9]{32}', attempt) or not 0 <= index < 16:
            return Response(status_code=404)
        path = JOBS / job / 'attempts' / attempt / f'output-{index:03d}.png'
        if not path.resolve().is_relative_to(JOBS.resolve()) or not path.is_file():
            return Response(status_code=404)
        return FileResponse(path, media_type='image/png')

    @current_root_application.get('/management/assistant/layered-input-preview/{job}')
    def layered_input_preview(job: str):
        from PIL import Image
        from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier
        from workflow.generators.qwen_image_layered.assets import JOBS
        from workflow.generators.qwen_image_layered.preview import thumbnail_png
        if not validate_service_job_identifier('qwen-image-layered', job):
            return Response(status_code=404)
        directory = JOBS / job
        path = directory / 'reference-1.png'
        if directory.is_symlink() or path.is_symlink() or not path.is_file():
            return Response(status_code=404)
        try:
            with Image.open(path, formats=['PNG']) as image:
                png = thumbnail_png(image)
        except (ValueError, OSError, Image.DecompressionBombError):
            return Response(status_code=404)
        return Response(png, media_type='image/png', headers={'Cache-Control': 'private, no-cache'})

    @current_root_application.post('/management/assistant/layered-ordered/{job}/{attempt}')
    def layered_ordered(job: str, attempt: str, payload: dict, request: Request):
        import re
        from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier
        from workflow.generators.qwen_image_layered.assets import JOBS
        from workflow.generators.qwen_image_layered.ordered_composites import create_ordered_candidates
        if request.headers.get('origin') != str(request.base_url).rstrip('/') or request.headers.get('content-type','').split(';')[0] != 'application/json': return Response(status_code=403)
        if payload != {} or not validate_service_job_identifier('qwen-image-layered',job) or not re.fullmatch('[a-f0-9]{32}',attempt): return Response(status_code=400)
        directory=JOBS/job; target=directory/'attempts'/attempt
        try:
            if directory.is_symlink() or target.resolve()!=JOBS.resolve()/job/'attempts'/attempt or (directory/'status.json').is_symlink(): return Response(status_code=404)
            state=json.loads((directory/'status.json').read_bytes())
            if state.get('status')!='completed' or state.get('attempt')!=attempt: return Response(status_code=409)
            return JSONResponse({'candidates':create_ordered_candidates(target)},headers={'Cache-Control':'no-store'})
        except (ValueError,OSError,KeyError,TypeError): return JSONResponse({'detail':'순차 병합 후보를 만들 수 없습니다.'},status_code=422)

    @current_root_application.post('/management/assistant/layered-choice/{job}/{attempt}')
    def layered_choice(job: str, attempt: str, payload: dict, request: Request):
        import re
        from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier
        from workflow.generators.qwen_image_layered.assets import JOBS
        from workflow.generators.qwen_image_layered.quality import layer_quality
        if request.headers.get('origin') != str(request.base_url).rstrip('/') or request.headers.get('content-type','').split(';')[0] != 'application/json':
            return Response(status_code=403)
        if not validate_service_job_identifier('qwen-image-layered', job) or not re.fullmatch('[a-f0-9]{32}', attempt) or set(payload) != {'index'}:
            return Response(status_code=400)
        directory = JOBS / job
        status = directory / 'status.json'
        if directory.is_symlink() or status.is_symlink():
            return Response(status_code=404)
        try:
            current = json.loads(status.read_bytes())
            if current.get('status') != 'completed' or current.get('attempt') != attempt:
                return Response(status_code=409)
            return layer_quality(directory / 'attempts' / attempt, payload['index'], save=True)
        except (ValueError, OSError, KeyError, TypeError):
            return Response(status_code=422)

    @current_root_application.get('/management/assistant/layered-preview/{job}/{attempt}')
    def layered_preview(job: str, attempt: str):
        import re
        from PIL import Image
        from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier
        from workflow.generators.qwen_image_layered.assets import JOBS
        from workflow.generators.qwen_image_layered.preview import history_preview
        if not validate_service_job_identifier('qwen-image-layered', job) or not re.fullmatch('[a-f0-9]{32}', attempt):
            return Response(status_code=404)
        directory = JOBS / job / 'attempts' / attempt
        if directory.resolve() != JOBS.resolve() / job / 'attempts' / attempt:
            return Response(status_code=404)
        try:
            png = history_preview(directory)
        except (KeyError, TypeError, ValueError, OSError, Image.DecompressionBombError):
            return Response(status_code=404, headers={'Cache-Control': 'no-store'})
        return Response(png, media_type='image/png', headers={'Cache-Control': 'private, no-cache'})

    @current_root_application.get('/management/assistant/layered-input/{job}')
    def layered_input(job: str, view: str = ''):
        import base64
        from workflow.generators.qwen_image_layered.assets import JOBS
        from workflow.generators.qwen_image_layered.service import validate_request
        from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier
        if not validate_service_job_identifier('qwen-image-layered', job):
            return Response(status_code=404)
        directory = JOBS / job
        metadata = directory / 'request.json'
        if directory.is_symlink() or metadata.is_symlink() or not metadata.is_file():
            return Response(status_code=404)
        try:
            saved = json.loads(metadata.read_bytes())
            if view == 'history':
                history_request, restore_error = read_layered_history_input(directory, saved, validate_request)
                return JSONResponse({'id': job, 'request': history_request, 'restore_error': restore_error}, headers={'Cache-Control':'no-store'})
            if saved['references'] != ['reference-1.png']:
                raise ValueError('참조 이미지 기록 오류')
            verify_history_reference_snapshots(directory, saved)
            image = base64.b64encode((directory / 'reference-1.png').read_bytes()).decode('ascii')
            args = {k: saved[k] for k in ('action','prompt','engine','layers','seed','merge_edges','clean_background') if k in saved}
            args['steps'] = 50 if saved.get('lightning') else saved.get('steps', 50)
            request = validate_request({**args, 'images': [image]})
            if saved.get('lightning') is True:
                request.update(lightning=True, steps=4)
        except (OSError, ValueError, KeyError, TypeError):
            return Response(status_code=422)
        return JSONResponse({'id': job, 'request': request}, headers={'Cache-Control':'no-store'})

    @current_root_application.get('/management/assistant/dwpose-input/{job}')
    def dwpose_input(job: str):
        from generators.dwpose.contracts import DWPOSE_JOB_STORAGE
        from workflow.domains.hermes_agent.delegation_store import validate_service_job_identifier
        if not validate_service_job_identifier('dwpose', job):
            return Response(status_code=404)
        directory = DWPOSE_JOB_STORAGE / job
        metadata = directory / 'request.json'
        reference = directory / 'reference-1.png'
        if directory.is_symlink() or any(path.is_symlink() or not path.is_file() for path in (metadata, reference)):
            return Response(status_code=404)
        try:
            request = json.loads(metadata.read_bytes())
            if not isinstance(request, dict):
                raise ValueError('작업 요청 형식 오류')
            if request.get('references') != ['reference-1.png']:
                raise ValueError('포즈 참조 기록 오류')
            verify_history_reference_snapshots(directory, request)
            options = [request.get(key, False) for key in ('pose_include_hands', 'pose_include_face')]
            if any(type(value) is not bool for value in options):
                raise ValueError('포즈 옵션 형식 오류')
            image = reference.read_bytes()
        except (ValueError, OSError):
            return Response(status_code=422)
        return Response(image, media_type='image/png', headers={
            'Cache-Control': 'no-store', 'X-Pose-Hands': json.dumps(options[0]), 'X-Pose-Face': json.dumps(options[1]),
        })

    @current_root_application.get('/management/assistant/history-services')
    def history_services():
        from workflow.common.management_catalog import REACT_REVIEW_PATHS
        from workflow.common.source_history_catalog import SOURCE_HISTORY_AUDIO_SERVICES, SOURCE_HISTORY_GENERATOR_SERVICES, SOURCE_HISTORY_VIDEO_SERVICES, SOURCE_HISTORY_ARCHIVED_IMAGE_SERVICES
        from generators.music.service_constants import RETIRED_AUDIO_SERVICE_NAMES
        from workflow.domains.image.flux_profiles import FLUX_IMAGE_PROFILE_RECORDS
        from workflow.domains.hermes_agent.image_source_operations import IMAGE_SOURCE_SERVICES
        kinds = {
            **dict.fromkeys(SOURCE_HISTORY_AUDIO_SERVICES, 'audio'),
            **dict.fromkeys(SOURCE_HISTORY_VIDEO_SERVICES, 'video'),
            **dict.fromkeys((*FLUX_IMAGE_PROFILE_RECORDS, 'flux-expression'), 'flux'),
            **dict.fromkeys(IMAGE_SOURCE_SERVICES, 'image'),
            'character-animation': 'character',
        }
        return [
            {'service': service, 'command': 'hermes-audio-source-history' if service in SOURCE_HISTORY_AUDIO_SERVICES else 'hermes-generator-source-history'}
            | {'video_result': service in SOURCE_HISTORY_VIDEO_SERVICES, 'result_kind': kinds.get(service),
               'archived': service in SOURCE_HISTORY_ARCHIVED_IMAGE_SERVICES or service in RETIRED_AUDIO_SERVICE_NAMES or service in ('floor-tile', 'character-animation')}
            | ({'result_path': path} if (path := REACT_REVIEW_PATHS.get(service) or REACT_REVIEW_PATHS.get(service + '-generator')) else {})
            for service in sorted(set(SOURCE_HISTORY_GENERATOR_SERVICES) | set(SOURCE_HISTORY_AUDIO_SERVICES))
        ]

    @current_root_application.get('/management/assistant/capabilities')
    def assistant_capabilities():
        from workflow.common.management_client import execute_remote_management_command
        from workflow.common.hermes_capability_table import format_capability_table
        catalog = execute_remote_management_command('hermes-agent', 'hermes-capabilities', {})
        rows, summary = format_capability_table(catalog)
        return {'rows': rows, 'summary': summary}

    @current_root_application.get('/management/assistant/operations-priority-receipt/{identifier}')
    def operations_priority_receipt(identifier: str):
        from workflow.common.management_client import execute_remote_management_command
        from workflow.common.operations_history import read_operations_priority_request
        return {'notice': read_operations_priority_request(identifier, execute_remote_management_command)}

    @current_root_application.post('/management/assistant/operations-priority-review')
    def operations_priority_review(target: dict):
        from workflow.common.management_client import execute_remote_management_command
        from workflow.common.operations_history import prepare_operations_priority_request
        request, notice, identifier = prepare_operations_priority_request(target, execute_remote_management_command)
        return dict(request=request, notice=notice, identifier=identifier)

    @current_root_application.post('/management/assistant/operations-recovery-review')
    def operations_recovery_review(target: dict):
        from workflow.common.management_client import execute_remote_management_command
        from workflow.common.operations_history import prepare_operations_reservation_recovery
        request, notice, identifier = prepare_operations_reservation_recovery(target, execute_remote_management_command)
        return dict(request=request, notice=notice, identifier=identifier)

    @current_root_application.get('/management/assistant/operations-recovery-receipt/{identifier}')
    def operations_recovery_receipt(identifier: str):
        from workflow.common.management_client import execute_remote_management_command
        from workflow.common.operations_history import read_operations_reservation_recovery_receipt
        return {'notice': read_operations_reservation_recovery_receipt(identifier, execute_remote_management_command)}

    @current_root_application.post('/management/assistant/operations-reservation-inspect')
    def operations_reservation_inspect(target: dict):
        from workflow.common.management_client import execute_remote_management_command
        from workflow.common.operations_history import inspect_operations_reservation_target
        return {'notice': inspect_operations_reservation_target(target, execute_remote_management_command)}

    @current_root_application.post('/management/assistant/operations-capture-status')
    def operations_capture_status(payload: dict):
        from workflow.common.management_client import execute_remote_management_command
        from workflow.common.operations_history import read_operations_capture_status
        return {'notice': read_operations_capture_status(payload.get('row'), execute_remote_management_command)}

    @current_root_application.get('/management/assistant/operations-gpu')
    def operations_gpu():
        from workflow.common.management_client import execute_remote_management_command
        from workflow.common.operations_history import summarize_operations_queue_snapshot, summarize_operations_reservation_snapshot, reservation_inspection_target
        try:
            snapshot = execute_remote_management_command('hermes-agent', 'hermes-management-status', {})
        except (OSError, RuntimeError, ValueError):
            snapshot = None
        jobs, counts, queue_notice = summarize_operations_queue_snapshot(snapshot)
        index, _, reservations, reservation_notice = summarize_operations_reservation_snapshot(snapshot)
        return [
            dict(title='GPU 대기열', columns=['순서', '대기열', '작업 ID', '원 서비스', '캡처 접수 ID'],
                 rows=jobs, summary=queue_notice, available=counts is not None),
            dict(title='GPU 예약', columns=['상태', '서비스', '작업 ID', '메모리(MiB)', '리더 상태', '원 서비스'],
                 rows=reservations, summary=reservation_notice, available=index is not None,
                 inspection_targets=[reservation_inspection_target(reservations, i)[0] for i in range(len(reservations))]),
        ]

    @current_root_application.post('/management/assistant/operations-diff')
    def operations_diff(payload: dict):
        from fastapi import HTTPException
        from workflow.common.management_client import execute_remote_management_command
        from workflow.common.operations_history import read_hermes_diff_page
        try:
            text, notice, cursor = read_hermes_diff_page(payload.get('id'), payload.get('cursor'), command=execute_remote_management_command)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        return dict(text=text, notice=notice, cursor=cursor)

    @current_root_application.post('/management/assistant/operations-jobs')
    def operations_jobs(payload: dict):
        from fastapi import HTTPException
        from workflow.common.operations_history import read_operations_job_history_page, OPERATIONS_HISTORY_STATUS_LABELS
        from workflow.common.management_client import execute_remote_management_command
        query = payload.get('query', '')
        if not isinstance(query, str):
            raise HTTPException(422, '검색어를 확인하세요.')
        rows, summary, page = read_operations_job_history_page(query, payload.get('status', '전체'), payload.get('page'),
            payload.get('direction', 'first'), command=execute_remote_management_command)
        return dict(rows=rows, summary=summary, page=page, statuses=OPERATIONS_HISTORY_STATUS_LABELS)

    @current_root_application.get('/management/assistant/tools')
    def assistant_tools():
        from workflow.domains.hermes_agent.workflow_catalog import WORKFLOW_GENERATOR_COMMANDS
        generator_pages = {name: name for name in WORKFLOW_GENERATOR_COMMANDS}
        generator_pages.update({name + '-generator': name for name in WORKFLOW_GENERATOR_COMMANDS})
        from workflow.common.management_catalog import CATEGORY_LABEL_VALUES, resolve_management_page_path, load_manager_page_records
        return [
            {key: record[key] for key in ('id', 'label', 'category', 'description')}
            | {'workflow_generator': generator_pages.get(record['id']), 'review_path': resolve_management_page_path(record), 'category_label': CATEGORY_LABEL_VALUES.get(record['category'], record['category'])}
            for record in load_manager_page_records(current_source_path)
            if record['id'] != 'hermes-agent'
        ]

    from starlette.responses import FileResponse
    assistant_root = Path(__file__).resolve().parents[2] / 'gui'

    @current_root_application.get('/management/frame/prompt-translation')
    @current_root_application.get('/management/frame/prompt-translation/')
    @current_root_application.get('/management/frame/model-management')
    @current_root_application.get('/management/frame/model-management/')
    @current_root_application.get('/management/assistant/models/')
    @current_root_application.get('/management/frame/hermes-agent/documents')
    @current_root_application.get('/management/frame/hermes-agent/documents/')
    @current_root_application.get('/management/frame/writer-agent')
    @current_root_application.get('/management/frame/writer-agent/')
    @current_root_application.get('/management/frame/wan22-animate2-history')
    @current_root_application.get('/management/frame/wan22-animate2-history/')
    @current_root_application.get('/management/frame/wan22-animate2-generator')
    @current_root_application.get('/management/frame/wan22-animate2-generator/')
    @current_root_application.get('/management/frame/dwpose-history')
    @current_root_application.get('/management/frame/dwpose-history/')
    @current_root_application.get('/management/frame/qwen-image-layered-generator')
    @current_root_application.get('/management/frame/qwen-image-layered-generator/')
    @current_root_application.get('/management/frame/dwpose-generator')
    @current_root_application.get('/management/frame/dwpose-generator/')
    @current_root_application.get('/management/frame/audio-history')
    @current_root_application.get('/management/frame/audio-history/')
    @current_root_application.get('/management/frame/sfx-dasheng-audiogen')
    @current_root_application.get('/management/frame/sfx-dasheng-audiogen/')
    @current_root_application.get('/management/frame/music-heartmula')
    @current_root_application.get('/management/frame/music-heartmula/')
    @current_root_application.get('/management/frame/flux-image-history')
    @current_root_application.get('/management/frame/flux-image-history/')
    @current_root_application.get('/management/assistant/heartmula/')
    @current_root_application.get('/management/assistant/sound-effect/')
    @current_root_application.get('/management/frame/wan22-vace-history')
    @current_root_application.get('/management/frame/wan22-vace-history/')
    @current_root_application.get('/management/frame/wan22-vace-generator')
    @current_root_application.get('/management/frame/wan22-vace-generator/')
    @current_root_application.get('/management/frame/minimax-h3-mannequin-generator')
    @current_root_application.get('/management/frame/minimax-h3-mannequin-generator/')
    @current_root_application.get('/management/frame/minimax-h3-character-generator')
    @current_root_application.get('/management/frame/minimax-h3-character-generator/')
    @current_root_application.get('/management/frame/minimax-h3-expression-generator')
    @current_root_application.get('/management/frame/minimax-h3-expression-generator/')
    @current_root_application.get('/management/frame/minimax-h3-prop-generator')
    @current_root_application.get('/management/frame/minimax-h3-prop-generator/')
    @current_root_application.get('/management/frame/minimax-h3-vegetation-generator')
    @current_root_application.get('/management/frame/minimax-h3-vegetation-generator/')
    @current_root_application.get('/management/frame/minimax-h3-billboard-generator')
    @current_root_application.get('/management/frame/minimax-h3-billboard-generator/')
    @current_root_application.get('/management/frame/minimax-h3-seamless-generator')
    @current_root_application.get('/management/frame/minimax-h3-seamless-generator/')
    @current_root_application.get('/management/frame/minimax-h3-building-generator')
    @current_root_application.get('/management/frame/minimax-h3-building-generator/')
    @current_root_application.get('/management/frame/minimax-h3-image-history')
    @current_root_application.get('/management/frame/minimax-h3-image-history/')
    @current_root_application.get('/management/frame/minimax-h3-image-generator')
    @current_root_application.get('/management/frame/minimax-h3-image-generator/')
    @current_root_application.get('/management/frame/kimodo-history')
    @current_root_application.get('/management/frame/kimodo-history/')
    @current_root_application.get('/management/frame/minimax-h3-video-history')
    @current_root_application.get('/management/frame/minimax-h3-video-history/')
    @current_root_application.get('/management/frame/minimax-h3-i2v-generator')
    @current_root_application.get('/management/frame/minimax-h3-i2v-generator/')
    @current_root_application.get('/management/frame/minimax-h3-ref2va-generator')
    @current_root_application.get('/management/frame/minimax-h3-ref2va-generator/')
    @current_root_application.get('/management/frame/wan-video-history')
    @current_root_application.get('/management/frame/wan-video-history/')
    @current_root_application.get('/management/frame/wan22-i2v-history')
    @current_root_application.get('/management/frame/wan22-i2v-history/')
    @current_root_application.get('/management/frame/wan22-i2v-generator')
    @current_root_application.get('/management/frame/wan22-i2v-generator/')
    @current_root_application.get('/management/frame/wan21-t2v-generator')
    @current_root_application.get('/management/frame/wan21-t2v-generator/')
    @current_root_application.get('/management/frame/wan21-i2v-generator')
    @current_root_application.get('/management/frame/wan21-i2v-generator/')
    @current_root_application.get('/management/frame/wan22-fun-control-history')
    @current_root_application.get('/management/frame/wan22-fun-control-history/')
    @current_root_application.get('/management/frame/wan22-fun-control-generator')
    @current_root_application.get('/management/frame/wan22-fun-control-generator/')
    @current_root_application.get('/management/frame/building-editor')
    @current_root_application.get('/management/frame/building-editor/')
    @current_root_application.get('/management/frame/effect-editor')
    @current_root_application.get('/management/frame/effect-editor/')
    @current_root_application.get('/management/frame/story-editor')
    @current_root_application.get('/management/frame/story-editor/')
    @current_root_application.get('/management/frame/sprite-sheet-editor')
    @current_root_application.get('/management/frame/sprite-sheet-editor/')
    @current_root_application.get('/management/assistant/sprite-sheets/')
    @current_root_application.get('/management/assistant/effects/')
    @current_root_application.get('/management/frame/asset-editor')
    @current_root_application.get('/management/frame/asset-editor/')
    @current_root_application.get('/management/assistant/billboards/')
    @current_root_application.get('/management/assistant/buildings/')
    @current_root_application.get('/management/assistant/field-map/')
    @current_root_application.get('/management/assistant/town-map/')
    @current_root_application.get('/management/assistant/battlefield/')
    @current_root_application.get('/management/assistant/fun-control/')
    @current_root_application.get('/management/assistant/qwen-archive/')
    @current_root_application.get('/management/frame/kimodo-generator')
    @current_root_application.get('/management/frame/kimodo-generator/')
    @current_root_application.get('/management/assistant/kimodo/')
    @current_root_application.get('/management/assistant/vace/')
    @current_root_application.get('/management/assistant/dwpose/')
    @current_root_application.get('/management/assistant/translation/')
    @current_root_application.get('/management/frame/world-map')
    @current_root_application.get('/management/frame/world-map/')
    @current_root_application.get('/management/frame/agent-hub')
    @current_root_application.get('/management/frame/agent-hub/')
    @current_root_application.get('/management/frame/hermes-agent')
    @current_root_application.get('/management/frame/hermes-agent/')
    @current_root_application.get('/management/assistant/')
    def assistant_page():
        return FileResponse(assistant_root / 'index.html', headers={'Cache-Control': 'no-cache'})

    @current_root_application.get('/management/assistant/usage/{generator}')
    def assistant_usage(generator: str):
        from workflow.common.generator_usage import GENERATOR_USAGE_PATHS, read_generator_usage
        if generator not in GENERATOR_USAGE_PATHS:
            return Response(status_code=404)
        try:
            return {'content': read_generator_usage(generator)}
        except OSError as error:
            return JSONResponse(status_code=503, content={'error': str(error)})

    @current_root_application.get('/management/assistant/changelog/{generator}')
    def assistant_changelog(generator: str, page: int = 0):
        from workflow.common.generator_changelog import GENERATOR_CHANGELOG_PATHS, read_changelog_page
        if generator not in GENERATOR_CHANGELOG_PATHS:
            return Response(status_code=404)
        return read_changelog_page(generator, page)

    @current_root_application.get('/management/assistant/model-downloads/{service}')
    def model_download_progress(service: str):
        from workflow.common.management_client import execute_remote_management_command
        from workflow.common.model_download_progress import MODEL_DOWNLOAD_PREFIXES, format_model_download_status
        if service not in MODEL_DOWNLOAD_PREFIXES:
            return Response(status_code=404)
        records = execute_remote_management_command('model-downloads', 'download-status', {})['records']
        lines = format_model_download_status(records, service).splitlines()
        from workflow.common.model_download_progress import matches_model_download
        active = any(isinstance(record,dict) and matches_model_download(service, record.get('model')) and record.get('status') == 'running'
                     for record in records)
        return {'lines': [line.removeprefix('- ') for line in lines], 'active': active}

    @current_root_application.get('/management/assistant/model-readiness/{service}')
    def model_readiness(service: str):
        from workflow.common.management_client import execute_remote_management_command
        from workflow.common.management_gateway import MANAGEMENT_SERVICE_COMMANDS, inspect_registered_model_operation
        from workflow.common.model_management_catalog import MODEL_PREPARATION_SERVICES
        from workflow.common.model_preparation_controls import execute_model_preparation_command, execute_wan13_model_command
        if service in {identifier for _, identifier in MODEL_PREPARATION_SERVICES}:
            status = execute_model_preparation_command(service, 'model-status', {}, execute_remote_management_command)
            command = inspect_registered_model_operation(service, MANAGEMENT_SERVICE_COMMANDS.get(service, ()), 'prepare')
            request = {'service':service, 'command':command, 'payload':{'action':'prepare'} if command == 'prepare' else {}} if command else None
        else:
            return Response(status_code=404)
        return {**status, 'prepare_request':request}

    @current_root_application.get('/management/assistant/model-services')
    def model_services():
        from workflow.common.model_management_catalog import MODEL_PREPARATION_SERVICES
        return [
            {'label': label, 'id': service}
            for label, service in sorted(MODEL_PREPARATION_SERVICES, key=lambda item: item[0].casefold())
        ]

    @current_root_application.get('/management/assistant/{asset}')
    def assistant_asset(asset: str):
        files = {'app.js': 'dist/app.js', 'app.css': 'dist/app.css', 'app.js.LEGAL.txt': 'dist/app.js.LEGAL.txt', 'style.css': 'style.css'}
        if asset not in files:
            return Response(status_code=404)
        return FileResponse(assistant_root / files[asset], headers={'Cache-Control': 'no-cache'})

    current_root_application.mount('/', dispatch_management_request)
    return current_root_application
