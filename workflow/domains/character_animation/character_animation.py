"""캐릭터 애니메이션 GUI와 공용 명령 서비스의 HTTP 어댑터."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from gui.ui_assets import resolve_review_ui_asset
import json
import mimetypes
from urllib.parse import urlsplit, unquote
from workflow.domains.character_animation.character_animation_jobs import execute_animation_command
from workflow.common.management_gateway import identify_management_command

EDITOR_SCRIPT = 'sprite-editor.js'
HISTORY_SCRIPT_PATH = 'shared/saved-record-history.js'
EDITOR_ASSETS = {'sprite-editor': 'sprite-editor.html', EDITOR_SCRIPT: EDITOR_SCRIPT}
REVIEW_SOURCE_DIRECTORY=Path(__file__).resolve().parent

class CharacterAnimationManager:
    def handle(self,current_http_handler):
        request_route_path=unquote(urlsplit(current_http_handler.path).path)
        if not request_route_path.startswith('/character-animation/'):return False
        try:
            if current_http_handler.command=='GET' and request_route_path=='/character-animation/':
                response_payload_bytes=json.dumps({'error':'이전 워크플로 화면은 폐기되었습니다. /management/에서 워크플로 화면을 여세요.'},ensure_ascii=False).encode()
                current_http_handler.send_response(410);current_http_handler.send_header('Content-Type','application/json; charset=utf-8');current_http_handler.send_header('Content-Length',str(len(response_payload_bytes)));current_http_handler.end_headers();current_http_handler.wfile.write(response_payload_bytes);return True
            elif (command_route_record:=identify_management_command(current_http_handler.path,current_http_handler.command)):
                command_payload_value=json.loads(current_http_handler.rfile.read(int(current_http_handler.headers['Content-Length']))) if current_http_handler.command=='POST' else command_route_record[2]
                response_record_value=execute_animation_command(command_route_record[1],command_payload_value)
                response_payload_bytes=response_record_value.encode() if isinstance(response_record_value,str) else json.dumps(response_record_value,ensure_ascii=False).encode()
                response_content_type='text/plain' if isinstance(response_record_value,str) else 'application/json'
            elif current_http_handler.command=='GET':
                request_route_suffix=request_route_path.removeprefix('/character-animation/')
                if request_route_suffix in EDITOR_ASSETS:
                    response_file_path=resolve_review_ui_asset(EDITOR_ASSETS[request_route_suffix])
                    response_payload_bytes=response_file_path.read_bytes()
                    if request_route_suffix == EDITOR_SCRIPT:
                        history_script = response_file_path.parents[1] / HISTORY_SCRIPT_PATH
                        response_payload_bytes = history_script.read_bytes() + b'\n' + response_payload_bytes
                    response_content_type=mimetypes.guess_type(response_file_path)[0] or 'text/plain'
                elif request_route_suffix.startswith('sprite-sheet/'):
                    import re
                    from .sprite_editor import SPRITE_PROJECT_DIRECTORY
                    if not re.fullmatch(r'sprite-sheet/[0-9a-f]{24}/\d{8}T\d{6}-[0-9a-f]{8}\.png',request_route_suffix):raise ValueError('저장 시트 경로 오류')
                    response_file_path=(SPRITE_PROJECT_DIRECTORY/request_route_suffix.removeprefix('sprite-sheet/')).resolve()
                    if not response_file_path.is_relative_to(SPRITE_PROJECT_DIRECTORY.resolve()):raise ValueError('저장 시트 경로 이탈')
                    response_payload_bytes=response_file_path.read_bytes();response_content_type='image/png'
                else:raise ValueError('등록되지 않은 경로')
            else:raise ValueError('지원하지 않는 요청')
            current_http_handler.send_response(200)
        except (ValueError,KeyError,TypeError,OSError,IndexError) as request_error_value:
            response_payload_bytes=json.dumps({'error':str(request_error_value)},ensure_ascii=False).encode();response_content_type='application/json'
            current_http_handler.send_response(400)
        current_http_handler.send_header('Content-Type',response_content_type+'; charset=utf-8')
        current_http_handler.send_header('Content-Length',str(len(response_payload_bytes)))
        current_http_handler.end_headers();current_http_handler.wfile.write(response_payload_bytes)
        return True
