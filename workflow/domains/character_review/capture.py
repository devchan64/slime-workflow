"""공용 브라우저 렌더러로 캐릭터 검수 PNG와 설정을 기록한다."""
import base64
from datetime import datetime
import io
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import threading
import time
import traceback
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from PIL import Image
import yaml

WORKFLOW_ROOT_DIRECTORY=Path(__file__).resolve().parents[3]
CAPTURE_STORAGE_DIRECTORY=WORKFLOW_ROOT_DIRECTORY/'.tmp/test/character-review-capture'
CAPTURE_TIMEOUT_SECONDS=120
CAPTURE_INTERNAL_RESOLUTION_SCALE=2
CAPTURE_DEFAULT_SETTINGS={'ground':'paving','zoom':2.0,'column':1,'row':1,'rotation':0,'outline':True,'outline_width':1,'rim':True,'shadow':True,'shadow_profile':'contrast','contrast':'original','saturation_reduced':False,'brightness_reduced':False,'width':768,'height':576}


def validate_capture_settings(command_payload_value):
    if not isinstance(command_payload_value,dict) or set(command_payload_value)-set(CAPTURE_DEFAULT_SETTINGS):
        raise ValueError('알 수 없는 캡처 설정입니다.')
    current_setting_values=CAPTURE_DEFAULT_SETTINGS|command_payload_value
    for current_field_name,current_allowed_values in {'ground':('paving','grass','meadow-road'),'shadow_profile':('baseline','contrast','broad'),'contrast':('original','soft')}.items():
        if current_setting_values[current_field_name] not in current_allowed_values:raise ValueError('캡처 설정 오류: '+current_field_name)
    for current_field_name in ('outline','rim','shadow','saturation_reduced','brightness_reduced'):
        if type(current_setting_values[current_field_name]) is not bool:raise ValueError('참/거짓 설정 필요: '+current_field_name)
    for current_field_name,current_minimum_value,current_maximum_value in [('column',0,2),('row',0,2),('rotation',0,3),('width',256,1600),('height',256,1200)]:
        current_field_value=current_setting_values[current_field_name]
        if type(current_field_value) is not int or not current_minimum_value<=current_field_value<=current_maximum_value:raise ValueError('캡처 범위 오류: '+current_field_name)
    if type(current_setting_values['outline_width']) not in (int,float) or not 1<=current_setting_values['outline_width']<=4:raise ValueError('외곽선 폭은 1–4px입니다.')
    if type(current_setting_values['zoom']) not in (int,float) or not .05<=current_setting_values['zoom']<=4:raise ValueError('배율 범위는 0.05–4입니다.')
    return current_setting_values


def validate_capture_image(current_image_bytes,current_setting_values):
    """크기·형식과 함께 완전히 투명한 빈 캡처를 거절한다."""
    current_image_object=Image.open(io.BytesIO(current_image_bytes))
    if current_image_object.format!='PNG' or current_image_object.size!=(current_setting_values['width']*CAPTURE_INTERNAL_RESOLUTION_SCALE,current_setting_values['height']*CAPTURE_INTERNAL_RESOLUTION_SCALE):
        raise ValueError('PNG 캡처 크기 또는 형식 오류')
    if current_image_object.convert('RGBA').getchannel('A').getbbox() is None:
        raise ValueError('PNG 캡처가 비어 있습니다. 브라우저 렌더링을 확인하세요.')
    return current_image_object


def capture_character_review(command_payload_value):
    raise ValueError('캐릭터 표현 검수 캡처 명령은 폐기되었습니다.')


def execute_review_capture(current_setting_values, current_map_capture=False):
    if not current_map_capture:
        raise ValueError('캐릭터 표현 검수 캡처 명령은 폐기되었습니다.')
    current_browser_path=shutil.which('google-chrome') or shutil.which('chromium')
    if not current_browser_path:raise ValueError('PNG 캡처에 필요한 Chrome 또는 Chromium이 없습니다.')
    current_output_directory=CAPTURE_STORAGE_DIRECTORY/datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y-%m-%d_%H-%M-%S_%f')
    current_output_directory.mkdir(parents=True,exist_ok=False)
    current_result_record={'status':'running','settings':current_setting_values,'directory':str(current_output_directory)}
    current_record_path=current_output_directory/'result.yaml'
    current_stop_event=threading.Event()
    current_capture_payload={}
    current_capture_token=secrets.token_urlsafe(24)
    current_browser_process=None
    current_active_path=current_output_directory/'active-token'
    current_response_path=current_output_directory/'capture-response.json'
    def write_capture_trace(current_stage_name,current_message_text):
        current_trace_line=f'{datetime.now().isoformat()}/review-capture/{current_stage_name} {current_message_text}'
        with (current_output_directory/'worker.log').open('a') as current_log_stream:
            current_log_stream.write(current_trace_line+'\n')
        print(current_trace_line,flush=True)
    def emit_capture_heartbeat():
        while not current_stop_event.wait(5):write_capture_trace('heartbeat','캡처 준비·브라우저 렌더링 진행 중')
    threading.Thread(target=emit_capture_heartbeat,daemon=True).start()
    try:
        write_capture_trace('start',f'output={current_output_directory} settings={current_setting_values}')
        from workflow.build_block_map_review import build_block_map_review
        current_bundle_directory=build_block_map_review(current_output_directory/'web',character_review_only=False)
        write_capture_trace('bundle-ready','공용 렌더러·에셋 준비 완료')
        current_active_path.write_text(current_capture_token)
        current_capture_address=f'http://127.0.0.1:8770/management/capture/{current_output_directory.name}/{current_capture_token}/'
        current_setting_document=current_setting_values|{'token':current_capture_token}
        (current_bundle_directory/'capture-settings.json').write_text(json.dumps(current_setting_document))
        from workflow.domains.map_review.capture import build_map_capture_document
        (current_bundle_directory/'capture.html').write_text(build_map_capture_document())
        from urllib.request import urlopen
        try:
            with urlopen(current_capture_address+'capture-settings.json',timeout=5) as current_probe_response:
                if json.load(current_probe_response).get('token')!=current_capture_token:raise ValueError('캡처 경로 응답 불일치')
        except OSError as current_connection_error:
            raise ValueError('8770 관리도구를 실행한 뒤 캡처하세요.') from current_connection_error
        current_browser_arguments=[current_browser_path,'--headless=new','--disable-dev-shm-usage','--no-first-run','--no-default-browser-check',f'--user-data-dir={current_output_directory}/browser-profile',current_capture_address+'capture.html?map='+current_setting_values['map']]
        write_capture_trace('render','헤드리스 Chrome 렌더링 시작')
        with (current_output_directory/'browser.log').open('w') as current_browser_log:
            current_browser_process=subprocess.Popen(current_browser_arguments,stdout=current_browser_log,stderr=current_browser_log)
            current_deadline_time=time.monotonic()+CAPTURE_TIMEOUT_SECONDS
            while not current_response_path.exists():
                time.sleep(1)
                if current_browser_process.poll() is not None:raise ValueError('캡처 브라우저 종료: browser.log를 확인하세요.')
                if time.monotonic()>current_deadline_time:raise ValueError('렌더링 완료 대기 시간 초과: worker.log·browser.log를 확인하세요.')
        current_capture_payload=json.loads(current_response_path.read_text())
        if 'error' in current_capture_payload:raise ValueError('브라우저 렌더 오류: '+str(current_capture_payload['error']))
        from workflow.domains.map_review.capture import save_map_capture_result
        current_result_record.update(status='completed',images=save_map_capture_result(current_capture_payload,current_output_directory))
        write_capture_trace('completed','전체 맵 PNG 저장 완료')
        return current_result_record
    except Exception as current_capture_error:
        current_result_record.update(status='failed',error=str(current_capture_error));write_capture_trace('failed',traceback.format_exc());raise
    finally:
        if current_browser_process and current_browser_process.poll() is None:
            current_browser_process.terminate()
            try:current_browser_process.wait(timeout=5)
            except subprocess.TimeoutExpired:current_browser_process.kill();current_browser_process.wait()
        current_active_path.unlink(missing_ok=True)
        current_stop_event.set()
        current_record_path.write_text(yaml.safe_dump(current_result_record,allow_unicode=True,sort_keys=False))
        shutil.rmtree(current_output_directory/'browser-profile',ignore_errors=True)


def handle_character_capture_request(current_http_handler):
    from workflow.common.management_transport import send_management_json_response
    if current_http_handler.command!='POST' or urlsplit(current_http_handler.path).path!='/character-review/capture':return False
    try:
        current_request_payload=json.loads(current_http_handler.rfile.read(int(current_http_handler.headers['Content-Length'])))
        send_management_json_response(current_http_handler,200,capture_character_review(current_request_payload))
    except Exception as current_capture_error:
        send_management_json_response(current_http_handler,400,{'error':str(current_capture_error)})
    return True


def handle_capture_asset_request(current_http_handler):
    """캡처 전용 서버 대신 8770에서 활성 작업의 파일과 결과만 제공한다."""
    from urllib.parse import unquote
    import mimetypes
    current_request_path=unquote(urlsplit(current_http_handler.path).path)
    current_route_prefix='/management/capture/'
    if not current_request_path.startswith(current_route_prefix):return False
    try:
        current_path_parts=current_request_path[len(current_route_prefix):].split('/')
        if len(current_path_parts)<3 or any(not current_path_part or current_path_part.startswith('.') or '\\' in current_path_part for current_path_part in current_path_parts):
            raise ValueError('잘못된 캡처 경로')
        current_output_directory=(CAPTURE_STORAGE_DIRECTORY/current_path_parts[0]).resolve()
        if current_output_directory.parent!=CAPTURE_STORAGE_DIRECTORY.resolve():raise ValueError('캡처 경로 이탈')
        current_capture_token=(current_output_directory/'active-token').read_text()
        if not secrets.compare_digest(current_path_parts[1],current_capture_token):raise ValueError('캡처 토큰 오류')
        current_relative_path='/'.join(current_path_parts[2:])
        if current_http_handler.command=='POST':
            if current_relative_path!='capture-result' or current_http_handler.headers.get('X-Capture-Token')!=current_capture_token:raise ValueError('캡처 응답 인증 오류')
            current_body_length=int(current_http_handler.headers.get('Content-Length','0'))
            if not 0<current_body_length<30_000_000:raise ValueError('캡처 응답 크기 오류')
            current_response_record=json.loads(current_http_handler.rfile.read(current_body_length))
            if not isinstance(current_response_record,dict) or set(current_response_record) not in ({'baseline','adjusted'},{'map'},{'error'}):raise ValueError('캡처 응답 형식 오류')
            # 완성된 파일만 작업 프로세스에 보인다. 중복 제출은 거절한다.
            current_pending_path=current_output_directory/'capture-response.pending'
            with current_pending_path.open('x') as current_output_stream:json.dump(current_response_record,current_output_stream)
            current_response_path=current_output_directory/'capture-response.json'
            if current_response_path.exists():raise ValueError('이미 접수한 캡처 응답')
            current_pending_path.rename(current_response_path)
            current_content_bytes=b'{}';current_content_type='application/json'
        elif current_http_handler.command=='GET':
            current_bundle_directory=(current_output_directory/'web').resolve()
            current_asset_path=(current_bundle_directory/current_relative_path).resolve()
            if not current_asset_path.is_relative_to(current_bundle_directory) or not current_asset_path.is_file():raise ValueError('허용되지 않은 캡처 파일')
            current_content_bytes=current_asset_path.read_bytes()
            current_content_type=mimetypes.guess_type(current_asset_path.name)[0] or 'application/octet-stream'
        else:raise ValueError('지원하지 않는 캡처 요청')
        current_http_handler.send_response(200)
        current_http_handler.send_header('Content-Type',current_content_type)
        current_http_handler.send_header('Cache-Control','no-store')
        current_http_handler.send_header('Content-Length',str(len(current_content_bytes)))
        current_http_handler.end_headers();current_http_handler.wfile.write(current_content_bytes)
    except (ValueError,OSError,TypeError) as current_request_error:
        current_http_handler.send_error(400,'Invalid capture request')
    return True
