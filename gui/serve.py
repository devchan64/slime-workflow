"""워크플로우 실행 결과·제작 자산의 로컬 읽기 전용 공통 검수 서버."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gui.ui_assets import resolve_review_ui_asset
from datetime import datetime
from zoneinfo import ZoneInfo
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, urlsplit, parse_qs
import argparse
import fcntl
import errno
import os
from workflow.common.management_environment import DEFAULT_GATEWAY_ADDRESS, validate_gateway_address
from workflow.common.management_transport import proxy_management_request
import io
import http.client
import hashlib
import json
import shutil
import stat
import subprocess
import threading
import time
import traceback
import signal
import socket
import tempfile

REVIEW_SERVER_HOST = '127.0.0.1'
REVIEW_SERVER_PORT = 8770
DEFAULT_FRONTEND_REPOSITORY = Path(__file__).resolve().parents[2]/'slime-frontend'
REVIEW_ALLOWED_SUFFIXES = {'.html', '.png', '.jpg', '.jpeg', '.webp', '.gif', '.json', '.js', '.mjs', '.css', '.mp4', '.svg', '.woff', '.woff2'}
REVIEW_HEARTBEAT_SECONDS = 5
REVIEW_SERVER_RETRY_SECONDS = 3
REVIEW_WATCH_POLL_SECONDS = 0.5
REVIEW_WATCH_SETTLE_SECONDS = 1.0
REVIEW_SERVER_SHUTDOWN_SECONDS = 30
REVIEW_LIVE_RELOAD_PATH = '/__review_live_reload__'
REVIEW_LIVE_RELOAD_SCRIPT = b'''<script id="review-live-reload">(()=>{let instanceId;const poll=async()=>{try{const response=await fetch('/__review_live_reload__',{cache:'no-store'});if(!response.ok)throw new Error('watch unavailable');const nextInstanceId=(await response.json()).instanceId;if(instanceId&&instanceId!==nextInstanceId){location.reload();return}instanceId=nextInstanceId}catch(_error){}finally{setTimeout(poll,5000)}};poll()})()</script>'''

def is_review_live_reload_request(request_path):
    return urlsplit(request_path).path == REVIEW_LIVE_RELOAD_PATH


def write_review_trace_line(current_log_path, current_trace_text):
    """표준 출력 연결이 끊겨도 요청 처리와 파일 로그를 유지한다."""
    with current_log_path.open('a') as current_log_stream:
        current_log_stream.write(current_trace_text + '\n')
    try:
        print(current_trace_text, flush=True)
    except (BrokenPipeError, ConnectionResetError):
        pass


def load_static_review_route_identifiers(manager_source_path):
    """기존 정적 검수 HTML 경로와 식별자를 읽는다."""
    if not manager_source_path.is_file():return {}
    from workflow.common.static_review_registry import load_static_review_paths
    static_review_routes={}
    for current_identifier_value,current_page_path in load_static_review_paths(manager_source_path).items():
        current_request_path='/'+urlsplit(current_page_path).path.lstrip('/')
        static_review_routes[current_request_path]=current_identifier_value
    return static_review_routes

def read_review_document_content(review_root_directory, requested_document_path):
    """과거 허브 게시본도 원본 파일을 바꾸지 않고 현재 메뉴 연결문으로 제공한다."""
    manager_source_path = review_root_directory/'manager-source.json'
    if requested_document_path != review_root_directory/'preview.html' or not manager_source_path.is_file():
        return requested_document_path.read_bytes()
    manager_source_record = json.loads(manager_source_path.read_text())
    current_page_records = manager_source_record.get('pages')
    if not isinstance(current_page_records, list) or any(
        not isinstance(current_page_record, dict)
        or not isinstance(current_page_record.get('id'), str)
        or not current_page_record['id']
        for current_page_record in current_page_records
    ):
        raise ValueError('관리 메뉴 게시 목록 형식 오류')
    current_page_payload = json.dumps(current_page_records, ensure_ascii=False).replace('<', '\\u003c')
    current_document_text = resolve_review_ui_asset('frame-manager.html').read_text()
    return current_document_text.replace('__MANAGER_PAGES__', current_page_payload).encode()


def inject_review_live_reload(html_content):
    if b'id="review-live-reload"' in html_content:
        return html_content
    closing_body_index = html_content.lower().rfind(b'</body>')
    if closing_body_index == -1:
        return html_content + REVIEW_LIVE_RELOAD_SCRIPT
    return html_content[:closing_body_index] + REVIEW_LIVE_RELOAD_SCRIPT + html_content[closing_body_index:]


def resolve_review_request(review_root_directory, requested_url_path, review_entry_path="preview.html"):
    decoded_request_path = unquote(urlsplit(requested_url_path).path)
    if decoded_request_path == '/': decoded_request_path = '/'+review_entry_path
    relative_request_parts = Path(decoded_request_path.lstrip('/')).parts
    if any(path_part_value.startswith('.') for path_part_value in relative_request_parts):
        raise ValueError('숨김 파일 또는 경로 이동 요청은 허용하지 않습니다.')
    resolved_asset_path = (review_root_directory/decoded_request_path.lstrip('/')).resolve()
    if not resolved_asset_path.is_relative_to(review_root_directory) or not resolved_asset_path.is_file() or resolved_asset_path.suffix.lower() not in REVIEW_ALLOWED_SUFFIXES:
        raise ValueError('허용된 검수 파일이 아닙니다.')
    return resolved_asset_path

def parse_review_arguments(command_argument_values=None):
    argument_value_parser=argparse.ArgumentParser(description=__doc__)
    source_argument_group=argument_value_parser.add_mutually_exclusive_group()
    source_argument_group.add_argument('--frontend-repo',type=Path,help='프론트엔드 저장소 (기본: 워크플로우 옆 slime-frontend)' )
    source_argument_group.add_argument('--root',type=Path,help='기존 검수 또는 관리도구 폴더')
    source_argument_group.add_argument('--walking',type=Path,help='관리도구에 묶을 걷기 검수 폴더')
    argument_value_parser.add_argument('--standing',type=Path,help='관리도구에 묶을 스탠딩 검수 폴더 (--walking과 함께 사용)')
    argument_value_parser.add_argument('--entry',default='preview.html',help='--root 폴더 기준 HTML 진입 페이지')
    argument_value_parser.add_argument('--port',type=int,default=REVIEW_SERVER_PORT,help='관리도구 고정 포트 (8770만 허용)')
    argument_value_parser.add_argument('--ui-bundle',type=Path,help='프론트엔드에서 전달한 UI 검수 빌드 폴더')
    argument_value_parser.add_argument('--gateway-url',default=os.environ.get('SLIME_MANAGEMENT_GATEWAY_URL',DEFAULT_GATEWAY_ADDRESS),type=validate_gateway_address,help='독립 명령 게이트웨이 주소 (기본: 127.0.0.1:8771)')
    argument_value_parser.add_argument('--watch',action='store_true',help='소스 변경 시 GUI만 재시작 (독립 게이트웨이·GPU 작업 유지)')
    argument_value_parser.add_argument('--no-takeover',action='store_true',help='포트가 점유되어 있으면 기존 프로세스를 종료하지 않고 실패')
    parsed_argument_values=argument_value_parser.parse_args(command_argument_values)
    if not any((parsed_argument_values.root, parsed_argument_values.walking, parsed_argument_values.frontend_repo, parsed_argument_values.standing)):
        parsed_argument_values.frontend_repo=DEFAULT_FRONTEND_REPOSITORY
    if parsed_argument_values.ui_bundle and not parsed_argument_values.frontend_repo:
        argument_value_parser.error('--ui-bundle은 프론트엔드 관리도구 생성 모드에서 사용하세요.')
    if bool(parsed_argument_values.walking) != bool(parsed_argument_values.standing):
        argument_value_parser.error('--walking과 --standing을 함께 지정하세요.')
    if (parsed_argument_values.walking or parsed_argument_values.frontend_repo) and parsed_argument_values.entry != 'preview.html':
        argument_value_parser.error('관리도구 생성 모드에서는 --entry를 변경할 수 없습니다.')
    if parsed_argument_values.port != REVIEW_SERVER_PORT:
        argument_value_parser.error('검수 GUI는 8770 관리도구로 통일합니다. 별도 포트는 지원하지 않습니다.')
    if parsed_argument_values.port == urlsplit(parsed_argument_values.gateway_url).port:
        argument_value_parser.error('GUI 포트와 게이트웨이 포트는 달라야 합니다.')
    return parsed_argument_values

def collect_review_watch_paths(parsed_argument_values):
    workflow_repo_root = Path(__file__).resolve().parents[1]
    watch_paths = [Path(__file__).resolve(), workflow_repo_root/'gui/ui']
    watch_paths.extend(workflow_repo_root/'gui'/name for name in ('index.html', 'style.css', 'dist'))
    watch_paths.extend(current_page_directory for current_page_directory in (workflow_repo_root/'generators').glob('*/page') if current_page_directory.is_dir())
    watch_paths.extend(current_config_directory for current_config_directory in (workflow_repo_root/'generators').rglob('config') if current_config_directory.is_dir())
    watch_paths.append(workflow_repo_root/'workflow/domains/hermes_agent/documents')
    watch_paths.extend((workflow_repo_root/'workflow').glob('build_*.py'))
    watch_paths.append(workflow_repo_root/'workflow/domains/map_assets')
    watch_paths.extend((workflow_repo_root/'workflow/common').glob('map_*.py'))
    watch_paths.extend(workflow_repo_root/'workflow/common'/current_file_name for current_file_name in ('sprite_display_properties.py', 'game_render_metrics.py'))
    watch_paths.extend(workflow_repo_root/'workflow/common'/current_file_name for current_file_name in ('management_asgi.py','management_catalog.py','management_client.py','management_transport.py','management_environment.py','gpu_status.py'))
    if parsed_argument_values.frontend_repo:
        current_frontend_root=Path(parsed_argument_values.frontend_repo).resolve()
        watch_paths.extend(current_frontend_root/current_relative_path for current_relative_path in ('src','review','packages','package.json','package-lock.json','scripts'))
    # 맵·타일·등록부는 HTTP 요청마다 검증해 읽는다. 에셋 변경으로 GUI를 재시작하지 않는다.
    if parsed_argument_values.root:
        watch_paths.append(Path(parsed_argument_values.root).resolve())
    if parsed_argument_values.walking:
        watch_paths.extend([Path(parsed_argument_values.walking).resolve(), Path(parsed_argument_values.standing).resolve()])
    return tuple(path for path in watch_paths if path.exists())

def snapshot_review_watch_paths(watch_paths):
    watched_file_records = []
    for current_root_path in watch_paths:
        current_file_paths = [current_root_path] if current_root_path.is_file() else current_root_path.rglob('*')
        for current_file_path in current_file_paths:
            if not current_file_path.is_file() or current_file_path.suffix.lower() not in {'.py', '.html', '.css', '.js', '.mjs', '.ts', '.tsx', '.sh', '.json', '.yaml', '.yml', '.png', '.jpg', '.jpeg', '.webp'}:
                continue
            if any(current_path_part.startswith('.') for current_path_part in current_file_path.relative_to(current_root_path if current_root_path.is_dir() else current_root_path.parent).parts):
                continue
            watched_file_records.append((str(current_file_path), current_file_path.stat().st_mtime_ns, current_file_path.stat().st_size))
    return tuple(sorted(watched_file_records))

def collect_changed_review_paths(previous_source_snapshot,current_source_snapshot):
    previous_file_records={current_record[0]:current_record[1:] for current_record in previous_source_snapshot}
    current_file_records={current_record[0]:current_record[1:] for current_record in current_source_snapshot}
    return sorted(current_file_path for current_file_path in previous_file_records.keys()|current_file_records.keys() if previous_file_records.get(current_file_path)!=current_file_records.get(current_file_path))


def can_reuse_review_directory(current_changed_paths):
    current_workflow_root=Path(__file__).resolve().parents[1]
    current_common_root=current_workflow_root/'workflow/common'
    assistant_root=current_workflow_root/'gui'
    served_assets={assistant_root/name for name in ('index.html','style.css','dist/app.js','dist/app.css','dist/app.js.LEGAL.txt')}
    return bool(current_changed_paths) and all(
        Path(current_file_path) in served_assets or
        (Path(current_file_path).parent==current_common_root and Path(current_file_path).name in ('management_asgi.py','management_catalog.py') and Path(current_file_path).suffix=='.py')
        for current_file_path in current_changed_paths)


def settle_review_watch_snapshot(current_watch_paths,current_source_snapshot):
    current_stable_start=time.monotonic()
    while time.monotonic()-current_stable_start<REVIEW_WATCH_SETTLE_SECONDS:
        time.sleep(REVIEW_WATCH_POLL_SECONDS)
        current_next_snapshot=snapshot_review_watch_paths(current_watch_paths)
        if current_next_snapshot!=current_source_snapshot:
            current_source_snapshot=current_next_snapshot
            current_stable_start=time.monotonic()
    return current_source_snapshot


def stop_review_watch_server(review_server_process):
    if review_server_process.poll() is not None:
        return
    review_server_process.terminate()
    try:
        review_server_process.wait(timeout=REVIEW_SERVER_SHUTDOWN_SECONDS)
    except subprocess.TimeoutExpired:
        print(f'{datetime.now().isoformat()}/asset-review-server/stop 서버 종료 대기 시간 초과 · 강제 종료 후 계속합니다.', flush=True)
        review_server_process.kill()
        review_server_process.wait()
    except KeyboardInterrupt:
        review_server_process.kill()
        review_server_process.wait()
        raise


def refresh_live_review(args, changed, prepared):
    """프론트엔드 변경은 기존 HTTP 서버가 계속 요청을 처리하는 동안 빌드한다."""
    if not args.frontend_repo or not prepared.is_file() or not changed:
        return False
    root = Path(args.frontend_repo).resolve()
    if not all(Path(path).is_relative_to(root) for path in changed):
        return False
    try:
        from workflow.common.management_environment import resolve_management_ui_environment
        python = resolve_management_ui_environment() / 'bin/python'
        command = [str(python), str(Path(__file__).resolve()), '--frontend-repo', str(root)]
        if args.ui_bundle:
            command.extend(['--ui-bundle', str(args.ui_bundle)])
        subprocess.run(command, check=True, env=dict(os.environ, SLIME_REVIEW_BUILD_ONLY='1',
                                                      SLIME_MANAGEMENT_GATEWAY_URL=args.gateway_url))
    except Exception:
        print(f'{datetime.now().isoformat()}/asset-review-server/rebuild 이전 화면 유지', flush=True)
        traceback.print_exc()
    else:
        print(f'{datetime.now().isoformat()}/asset-review-server/rebuild 서버 유지 · 빌드 완료', flush=True)
    return True


def run_review_watch_mode(parsed_argument_values):
    gui_directory = Path(__file__).resolve().parents[1]/'gui'
    npm_path = shutil.which('npm')
    if not npm_path:
        raise RuntimeError('GUI 소스 감시에는 Node.js와 npm이 필요합니다.')
    if not (gui_directory/'node_modules/.bin/esbuild').is_file():
        print('GUI 의존성을 설치합니다 (npm ci).', flush=True)
        subprocess.run([npm_path, 'ci', '--no-audit', '--no-fund'], cwd=gui_directory, check=True)
    # 시작 시 빌드 실패를 즉시 알리고 이전 번들을 최신 소스로 오인하지 않는다.
    subprocess.run([npm_path, 'run', 'build'], cwd=gui_directory, check=True)
    gui_build_process = subprocess.Popen([npm_path, 'run', 'build', '--', '--watch=forever'], cwd=gui_directory, start_new_session=True)
    watch_paths = collect_review_watch_paths(parsed_argument_values)
    previous_watch_snapshot = snapshot_review_watch_paths(watch_paths)
    watch_command_arguments = [current_argument for current_argument in sys.argv[1:] if current_argument != '--watch']
    current_watch_session=tempfile.TemporaryDirectory(prefix='slime-review-watch-')
    current_prepared_record=Path(current_watch_session.name)/'prepared.json'
    current_reuse_directory=False
    try:
        while True:
            if not current_reuse_directory:current_prepared_record.unlink(missing_ok=True)
            current_child_environment=dict(os.environ,SLIME_REVIEW_PREPARED_RECORD=str(current_prepared_record),SLIME_REVIEW_REUSE_PREPARED='1' if current_reuse_directory else '0')
            review_server_process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), *watch_command_arguments],env=current_child_environment)
            try:
                while review_server_process.poll() is None:
                    time.sleep(REVIEW_WATCH_POLL_SECONDS)
                    if gui_build_process.poll() is not None:
                        raise RuntimeError(f'GUI 빌드 감시가 종료되었습니다 (종료 코드 {gui_build_process.returncode}).')
                    current_watch_snapshot = snapshot_review_watch_paths(watch_paths)
                    if current_watch_snapshot != previous_watch_snapshot:
                        current_watch_snapshot=settle_review_watch_snapshot(watch_paths,current_watch_snapshot)
                        current_changed_paths=collect_changed_review_paths(previous_watch_snapshot,current_watch_snapshot)
                        current_reuse_directory=can_reuse_review_directory(current_changed_paths) and current_prepared_record.is_file()
                        print(f'{datetime.now().isoformat()}/asset-review-server/watch 변경 {len(current_changed_paths)}개 · 산출물 재사용={current_reuse_directory} · {current_changed_paths}',flush=True)
                        if refresh_live_review(parsed_argument_values, current_changed_paths, current_prepared_record):
                            previous_watch_snapshot=current_watch_snapshot
                            continue
                        stop_review_watch_server(review_server_process)
                        previous_watch_snapshot=current_watch_snapshot
                        break
                else:
                    if review_server_process.returncode != 0:
                        current_reuse_directory=False
                        print(f'{datetime.now().isoformat()}/asset-review-server/retry 서버가 종료 코드 {review_server_process.returncode}로 끝났습니다. {REVIEW_SERVER_RETRY_SECONDS}초 후 다시 시작합니다.', flush=True)
                        for retry_interval_index in range(REVIEW_SERVER_RETRY_SECONDS * 2):
                            time.sleep(0.5)
                            current_watch_snapshot = snapshot_review_watch_paths(watch_paths)
                            if current_watch_snapshot != previous_watch_snapshot:
                                print(f'{datetime.now().isoformat()}/asset-review-server/watch 재시도 대기 중 변경 감지', flush=True)
                                previous_watch_snapshot = current_watch_snapshot
                                break
                        continue
                    return
            finally:
                stop_review_watch_server(review_server_process)
            time.sleep(0.2)
    except KeyboardInterrupt:
        if 'review_server_process' in locals() and review_server_process.poll() is None:
            stop_review_watch_server(review_server_process)
        print(f'{datetime.now().isoformat()}/asset-review-server/stop 감시 종료', flush=True)
    finally:
        if gui_build_process.poll() is None:
            os.killpg(gui_build_process.pid, signal.SIGTERM)
            gui_build_process.wait(timeout=5)
        current_watch_session.cleanup()


def calculate_frontend_review_source_hash(frontend_repository_path):
    frontend_repository_path = Path(frontend_repository_path).resolve()
    source_file_paths = [frontend_repository_path/current_file_name for current_file_name in
                         ('package.json', 'package-lock.json', 'map-assets.lock.yaml',
                          'sprite-assets.lock.yaml', 'ui-assets.lock.yaml')]
    # 검수 번들이 공용 렌더러와 빌드 플러그인을 함께 포함하므로 변경을 캐시에 반영한다.
    for current_source_directory in ('src', 'review', 'packages', 'scripts'):
        source_file_paths.extend(sorted((frontend_repository_path/current_source_directory).rglob('*')))
    digest_builder = hashlib.sha256()
    for source_file_path in source_file_paths:
        if source_file_path.is_file():
            digest_builder.update(source_file_path.relative_to(frontend_repository_path).as_posix().encode())
            digest_builder.update(source_file_path.read_bytes())
    return digest_builder.hexdigest()

def ensure_frontend_ui_review_bundle(frontend_repository_path):
    ui_review_snapshot_root = Path(__file__).resolve().parents[1]/'.tmp/ui-review'
    ui_review_snapshot_root.mkdir(parents=True, exist_ok=True)
    with (ui_review_snapshot_root/'.build.lock').open('a') as current_build_lock:
        fcntl.flock(current_build_lock, fcntl.LOCK_EX)
        return prepare_locked_review_bundle(Path(frontend_repository_path).resolve(), ui_review_snapshot_root)


def publish_latest_review_record(ui_review_snapshot_root, current_source_record):
    with tempfile.NamedTemporaryFile(mode='w', dir=ui_review_snapshot_root, delete=False) as current_record_file:
        json.dump(current_source_record, current_record_file, ensure_ascii=False, indent=2)
    os.replace(current_record_file.name, ui_review_snapshot_root/'latest.json')


def snapshot_review_bundle(source, destination):
    """검증한 불변 에셋만 공유하고 출처와 수정 가능한 파일은 독립적으로 저장한다."""
    from workflow.import_ui_bundle import load_ui_bundle
    _, files, manifest = load_ui_bundle(source)
    destination.mkdir()
    for name, content in files.items():
        original = source/name
        target = destination/name
        target.parent.mkdir(parents=True, exist_ok=True)
        mode = original.lstat().st_mode
        if name.startswith('assets/') and stat.S_ISREG(mode) and stat.S_IMODE(mode) == 0o444:
            try:
                os.link(original, target, follow_symlinks=False)
                continue
            except OSError as error:
                if error.errno not in (errno.EXDEV, errno.EMLINK, errno.EPERM, errno.EOPNOTSUPP):
                    raise
        target.write_bytes(content)
    (destination/'manifest.json').write_bytes(manifest)


def prepare_locked_review_bundle(frontend_repository_path, ui_review_snapshot_root):
    from workflow.import_ui_bundle import load_ui_bundle
    source_hash_value = calculate_frontend_review_source_hash(frontend_repository_path)
    for current_bundle_path in sorted(ui_review_snapshot_root.glob('*/ui-review'), reverse=True):
        source_hash_path = current_bundle_path.parent/'ui-review-source.json'
        if not source_hash_path.is_file():
            continue
        try:
            source_hash_record = json.loads(source_hash_path.read_text())
            if (not isinstance(source_hash_record, dict) or source_hash_record.get('sourceHash') != source_hash_value
                    or source_hash_record.get('sourceRepository') != str(frontend_repository_path)
                    or source_hash_record.get('snapshotBundle') != str(current_bundle_path)):
                continue
            cached_source_path = Path(source_hash_record['sourceBundle'])
            if cached_source_path.parent.parent != frontend_repository_path/'.tmp' or cached_source_path.name != 'ui-review':
                continue
            if (cached_source_path/'manifest.json').read_bytes() != (current_bundle_path/'manifest.json').read_bytes():
                continue
            load_ui_bundle(current_bundle_path)
            load_ui_bundle(cached_source_path)
        except (OSError, ValueError, KeyError, TypeError) as current_validation_error:
            print(f'{datetime.now().isoformat()}/asset-review-server/ui-cache-invalid {current_bundle_path}: {current_validation_error}', flush=True)
            continue
        publish_latest_review_record(ui_review_snapshot_root, source_hash_record)
        return current_bundle_path
    print(f'{datetime.now().isoformat()}/asset-review-server/ui-build 프론트엔드 UI 검수 빌드를 생성합니다.', flush=True)
    # 재사용된 번들은 최신 경로가 아닐 수 있으므로 이 실행의 완료 로그만 사용한다.
    current_build_result = subprocess.run(['npm', 'run', 'build:review'], cwd=frontend_repository_path,
                                          stdout=subprocess.PIPE, text=True)
    print(current_build_result.stdout, end='', flush=True)
    current_build_result.check_returncode()
    completed_bundle_paths = [Path(current_output_line.split('/ui-review/complete ', 1)[1])
                              for current_output_line in current_build_result.stdout.splitlines()
                              if '/ui-review/complete ' in current_output_line]
    if len(completed_bundle_paths) != 1:
        raise ValueError('npm run build:review 완료 경로를 확인할 수 없습니다.')
    source_bundle_path = completed_bundle_paths[0]
    if (source_bundle_path.parent.parent != frontend_repository_path/'.tmp' or source_bundle_path.name != 'ui-review'
            or source_bundle_path.resolve() != source_bundle_path):
        raise ValueError('검수 빌드 경로가 올바르지 않습니다.')
    snapshot_directory = ui_review_snapshot_root/(datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y-%m-%d_%H-%M-%S')+'-'+source_hash_value[:12])
    snapshot_directory.mkdir(parents=True, exist_ok=False)
    destination_bundle_path = snapshot_directory/'ui-review'
    snapshot_review_bundle(source_bundle_path, destination_bundle_path)
    load_ui_bundle(destination_bundle_path)
    source_record = {'sourceHash': source_hash_value, 'sourceRepository': str(frontend_repository_path), 'sourceBundle': str(source_bundle_path), 'snapshotBundle': str(destination_bundle_path)}
    (snapshot_directory/'ui-review-source.json').write_text(json.dumps(source_record, ensure_ascii=False, indent=2))
    publish_latest_review_record(ui_review_snapshot_root, source_record)
    return destination_bundle_path


def prepare_review_directory(parsed_argument_values):
    if parsed_argument_values.frontend_repo:
        from workflow.build_frontend_review import build_frontend_review
        selected_ui_bundle_path = parsed_argument_values.ui_bundle or ensure_frontend_ui_review_bundle(parsed_argument_values.frontend_repo)
        return build_frontend_review(parsed_argument_values.frontend_repo, ui_bundle_directory=selected_ui_bundle_path)
    if parsed_argument_values.walking:
        from workflow.build_frame_manager import build_frame_manager
        return build_frame_manager(parsed_argument_values)
    return parsed_argument_values.root.resolve()


def prepare_watched_review_directory(parsed_argument_values):
    current_prepared_record=os.environ.get('SLIME_REVIEW_PREPARED_RECORD')
    if os.environ.get('SLIME_REVIEW_REUSE_PREPARED')=='1':
        current_prepared_document=json.loads(Path(current_prepared_record).read_text())
        review_root_directory=Path(current_prepared_document['root'])
        if not review_root_directory.is_dir():raise ValueError('재사용할 검수 산출물 폴더가 없습니다.')
        current_prepare_mode='reuse'
    else:
        review_root_directory = prepare_review_directory(parsed_argument_values)
        current_prepare_mode='build'
    return review_root_directory,current_prepare_mode,current_prepared_record


def run_review_server(parsed_argument_values, listener=None):
    os.environ['SLIME_MANAGEMENT_GATEWAY_URL'] = parsed_argument_values.gateway_url
    current_startup_time=time.monotonic()
    review_root_directory,current_prepare_mode,current_prepared_record=prepare_watched_review_directory(parsed_argument_values)
    print(f'{datetime.now().isoformat()}/asset-review-server/prepare mode={current_prepare_mode} elapsed={time.monotonic()-current_startup_time:.3f}s',flush=True)
    workflow_repo_root = Path(__file__).resolve().parents[1]
    allowed_review_roots = [(workflow_repo_root/current_root_name).resolve() for current_root_name in ('.tmp','.result','baseline')]
    if not any(review_root_directory.is_relative_to(allowed_root_path) and review_root_directory != allowed_root_path for allowed_root_path in allowed_review_roots):
        raise ValueError('워크플로우 .tmp, .result 또는 baseline 아래 개별 검수 폴더를 지정하세요.')
    if Path(parsed_argument_values.entry).is_absolute() or Path(parsed_argument_values.entry).suffix.lower() != '.html':
        raise ValueError('진입 페이지는 검수 폴더 기준 상대 HTML 경로여야 합니다.')
    resolve_review_request(review_root_directory,'/'+parsed_argument_values.entry)
    if not 1024 <= parsed_argument_values.port <= 65535: raise ValueError('포트는 1024~65535여야 합니다.')
    # 관리도구 빌드는 review_root_directory 자체를 교체할 수 있으므로 서버 로그는 별도 안정 경로에 둔다.
    server_log_directory = workflow_repo_root/'.tmp'/'review-server-logs'/(datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y-%m-%d_%H-%M-%S-%f')+f'-{os.getpid()}')
    server_log_directory.mkdir(parents=True,exist_ok=False)
    server_log_path = server_log_directory/'review-server.log'
    trace_write_lock = threading.Lock()
    server_stop_event = threading.Event()
    request_counter_value = [0]
    review_server_instance_id = f'{time.time_ns():x}'
    manager_source_path = review_root_directory/'manager-source.json'
    static_review_route_identifiers=load_static_review_route_identifiers(manager_source_path)
    def emit_server_trace(trace_stage_name, trace_message_text):
        trace_line_text = f'{datetime.now().isoformat()}/asset-review-server/{trace_stage_name} {trace_message_text}'
        with trace_write_lock:
            write_review_trace_line(server_log_path, trace_line_text)
    class ReviewRequestHandler(SimpleHTTPRequestHandler):
        def __init__(self,*request_handler_arguments,**request_handler_options):
            super().__init__(*request_handler_arguments,directory=str(review_root_directory),**request_handler_options)
        def reject_retired_generator(self):
            current_pose_request = urlsplit(self.path)
            if current_pose_request.path.rstrip('/') == '/pose-transfer' or current_pose_request.path.startswith(('/pose-transfer/', '/management/frame/pose-transfer-generator')) or 'pose-transfer-generator' in parse_qs(current_pose_request.query).get('tool', []):
                self.send_error(410, 'Pose transfer has been retired.')
                return True
            current_hymotion_request = urlsplit(self.path)
            if current_hymotion_request.path.rstrip('/') == '/hy-motion-generator' or current_hymotion_request.path.startswith(('/hy-motion-generator/', '/management/frame/hy-motion-generator')) or 'hy-motion-generator' in parse_qs(current_hymotion_request.query).get('tool', []):
                self.send_error(410, 'HY-Motion has been retired. Use Kimodo.')
                return True
            current_momask_request = urlsplit(self.path)
            if current_momask_request.path.rstrip('/') == '/momask-generator' or current_momask_request.path.startswith(('/momask-generator/', '/management/frame/momask-generator')) or 'momask-generator' in parse_qs(current_momask_request.query).get('tool', []):
                self.send_error(410, 'MoMask has been retired. Use Kimodo.')
                return True
            current_retired_request = urlsplit(self.path)
            if current_retired_request.path.rstrip('/') in ('/character-animation', '/management/frame/character-animation') or current_retired_request.path.startswith('/management/frame/character-animation/') or 'character-animation' in parse_qs(current_retired_request.query).get('tool', []):
                self.send_error(410, 'This animation generator has been retired. Use VNCCS pose transfer.')
                return True
            current_request_parts = urlsplit(self.path)
            current_tool_values = parse_qs(current_request_parts.query).get('tool', [])
            if current_request_parts.path.rstrip('/') == '/management/frame/character-review' or current_request_parts.path.startswith('/management/frame/character-review/') or 'character-review' in current_tool_values:
                self.send_error(410, 'Character review page has been retired.')
                return True
            if 'sprite-editor' in current_tool_values or current_request_parts.path.rstrip('/') in ('/character-animation/sprite-editor', '/management/frame/sprite-editor'):
                self.send_error(410, 'This editor has been retired.')
                return True
            if any(value in ('image-generator', 'three-reference-generator', 'floor-tile-generator', 'seamless-tile-generator') for value in current_tool_values) or current_request_parts.path.startswith(('/management/frame/image-generator/', '/management/frame/three-reference-generator/', '/management/frame/floor-tile-generator/', '/management/frame/seamless-tile-generator/')) or current_request_parts.path in ('/image-generation/', '/image-generation-2511/', '/floor-tile-generator/', '/seamless-tile-generator/'):
                self.send_error(410, 'This generator has been retired.')
                return True
            return False

        def do_GET(self):
            from workflow.domains.map_review.renderer import handle_capture_asset_request
            if handle_capture_asset_request(self):return
            if self.reject_retired_generator():return
            current_asset_request_path = urlsplit(self.path).path
            if current_asset_request_path.startswith('/ui-'):
                from workflow.common.ui_bundle_cache import read_cached_review_asset
                current_relative_asset = unquote(current_asset_request_path).lstrip('/')
                current_published_asset = review_root_directory/current_relative_asset
                if not current_published_asset.is_file():
                    current_cached_asset = read_cached_review_asset(current_asset_request_path,
                        Path(__file__).resolve().parents[1]/'.tmp/ui-review')
                    if current_cached_asset is not None:
                        current_asset_bytes,current_asset_type = current_cached_asset
                        self.send_response(200);self.send_header('Content-Type',current_asset_type);self.send_header('Content-Length',str(len(current_asset_bytes)));self.end_headers();self.wfile.write(current_asset_bytes)
                        return
            if current_asset_request_path.startswith('/management/map-assets/'):
                from workflow.common.map_asset_http import read_map_asset_response
                try:
                    response_content,response_content_type = read_map_asset_response(current_asset_request_path)
                except (ValueError,KeyError,OSError) as current_asset_error:
                    current_error_content=json.dumps({'error':str(current_asset_error)},ensure_ascii=False).encode('utf-8')
                    self.send_response(422);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(current_error_content)));self.end_headers();self.wfile.write(current_error_content);return
                self.send_response(200)
                self.send_header('Content-Type', response_content_type)
                self.send_header('Content-Length', str(len(response_content)))
                self.end_headers(cache_card=current_asset_request_path.startswith('/management/map-assets/sprite-cards/'))
                self.wfile.write(response_content)
                return
            if urlsplit(self.path).path=='/management/gpu-queue-confirmation.js':
                response_content=(Path(__file__).parent/'ui/shared/gpu-queue-confirmation.js').read_bytes()
                self.send_response(200);self.send_header('Content-Type','text/javascript');self.send_header('Content-Length',str(len(response_content)));self.end_headers();self.wfile.write(response_content)
                return
            if urlsplit(self.path).path=='/management/gpu-status.js':
                response_content=(Path(__file__).parent/'ui/shared/gpu-status.js').read_bytes()
                self.send_response(200);self.send_header('Content-Type','text/javascript');self.send_header('Content-Length',str(len(response_content)));self.end_headers();self.wfile.write(response_content)
                return
            if urlsplit(self.path).path in ('/management/style.css','/management/studio.css'):
                response_content=resolve_review_ui_asset('management.css').read_bytes()
                self.send_response(200)
                self.send_header('Content-Type','text/css; charset=utf-8')
                self.send_header('Content-Length',str(len(response_content)))
                self.send_header('Cache-Control','no-store')
                self.end_headers()
                self.wfile.write(response_content)
                return
            if urlsplit(self.path).path=='/management/workflow-ui.js':
                response_content=resolve_review_ui_asset('management-workflow.js').read_bytes()
                self.send_response(200);self.send_header('Content-Type','text/javascript; charset=utf-8');self.send_header('Content-Length',str(len(response_content)));self.end_headers();self.wfile.write(response_content)
                return
            if is_review_live_reload_request(self.path):
                encoded_record = json.dumps({'instanceId': review_server_instance_id}).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(encoded_record)))
                self.end_headers()
                self.wfile.write(encoded_record)
                return
            if proxy_management_request(self, parsed_argument_values.gateway_url):return
            super().do_GET()
        def do_POST(self):
            from workflow.domains.map_review.renderer import handle_capture_asset_request
            if handle_capture_asset_request(self):return
            if self.reject_retired_generator():return
            if proxy_management_request(self, parsed_argument_values.gateway_url):return
            self.send_error(404, '지원하지 않는 작업 경로')
        def send_head(self):
            try:
                validated_request_path = resolve_review_request(review_root_directory,self.path,parsed_argument_values.entry)
            except ValueError:
                self.send_error(404,'Review asset not found')
                return None
            self.path = '/'+validated_request_path.relative_to(review_root_directory).as_posix()
            if validated_request_path.suffix.lower() == '.html':
                try:
                    response_content = inject_review_live_reload(read_review_document_content(review_root_directory, validated_request_path))
                except (ValueError, OSError) as current_document_error:
                    self.send_error(500, str(current_document_error))
                    return None
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(response_content)))
                self.end_headers()
                return io.BytesIO(response_content)
            return super().send_head()
        def list_directory(self,requested_directory_path):
            self.send_error(403,'Directory listing disabled')
            return None
        def end_headers(self, *, cache_card=False):
            self.send_header('Cache-Control', 'private, max-age=31536000, immutable' if cache_card else 'no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Cross-Origin-Resource-Policy','same-origin')
            super().end_headers()
        def log_message(self,request_message_format,*request_message_arguments):
            # 자동 새로고침 상태 확인은 각 검수 문서에서 반복되므로 서버 로그·요청 수에서 제외한다.
            if is_review_live_reload_request(self.path):
                return
            request_counter_value[0]+=1
            emit_server_trace('request',(request_message_format % request_message_arguments).replace('\n',' '))
    def emit_server_heartbeat():
        while not server_stop_event.wait(REVIEW_HEARTBEAT_SECONDS):
            try: log_size_value=server_log_path.stat().st_size
            except FileNotFoundError: log_size_value=0
            emit_server_trace('heartbeat',f'requests={request_counter_value[0]} root={review_root_directory.name} log_bytes={log_size_value}')
    termination_requested = False
    def terminate_review_server(current_signal_number,current_stack_frame):
        nonlocal termination_requested
        termination_requested = True
        raise KeyboardInterrupt
    previous_termination_handler=signal.signal(signal.SIGTERM,terminate_review_server)
    try:
        from workflow.common.management_asgi import build_management_application
        import uvicorn
        current_management_app = build_management_application(ReviewRequestHandler, review_root_directory, manager_source_path, parsed_argument_values.port, static_review_route_identifiers)
        if current_prepared_record:
            prepared_path = Path(current_prepared_record)
            try:
                prepared_path.write_text(json.dumps({'root': str(review_root_directory)}))
            except OSError as error:
                if error.errno not in (errno.EDQUOT, errno.ENOSPC):
                    raise
                prepared_path.unlink(missing_ok=True)
                emit_server_trace('cache', f'준비 캐시 저장 공간 부족. 다음 변경 시 전체 빌드: {error}')
        emit_server_trace('ready', f'단일 포트 {parsed_argument_values.port} · 화면별 내부 포트 없음')
        heartbeat_worker_thread = threading.Thread(target=emit_server_heartbeat,daemon=True)
        heartbeat_worker_thread.start()
        try:
            config = uvicorn.Config(current_management_app, host=REVIEW_SERVER_HOST, port=parsed_argument_values.port,
                                    timeout_graceful_shutdown=2)
            uvicorn.Server(config).run(sockets=[listener] if listener is not None else None)
        finally:
            server_stop_event.set()
            heartbeat_worker_thread.join(timeout=1)
    except KeyboardInterrupt:
        if not termination_requested:
            raise
        emit_server_trace('shutdown', '종료 신호를 받아 서버를 정상 종료했습니다.')
    except Exception:
        emit_server_trace('failure',traceback.format_exc())
        print('\n'.join(server_log_path.read_text().splitlines()[-20:]),flush=True)
        raise
    finally:
        signal.signal(signal.SIGTERM,previous_termination_handler)

if __name__ == '__main__':
    parsed_argument_values = parse_review_arguments()
    if os.environ.pop('SLIME_REVIEW_BUILD_ONLY', None) == '1':
        prepare_review_directory(parsed_argument_values)
        sys.exit(0)
    if not parsed_argument_values.no_takeover and not os.environ.get('SLIME_REVIEW_PREPARED_RECORD'):
        from workflow.common.review_server_takeover import release_review_server_port
        release_review_server_port(parsed_argument_values.port, Path(__file__))
    if parsed_argument_values.watch:
        run_review_watch_mode(parsed_argument_values)
    else:
        from workflow.common.management_environment import resolve_management_ui_environment
        current_management_python = resolve_management_ui_environment()/'bin/python'
        if Path(sys.prefix) != current_management_python.parent.parent:
            os.execv(str(current_management_python), [str(current_management_python), *sys.argv])
        # 검수 폴더는 모든 실행이 공유한다. 포트를 확보하기 전에는 기존 산출물을 건드리지 않는다.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            waiting = False
            while True:
                try:
                    listener.bind((REVIEW_SERVER_HOST, parsed_argument_values.port))
                    listener.listen()
                    break
                except OSError as error:
                    if error.errno != errno.EADDRINUSE or not os.environ.get('SLIME_REVIEW_PREPARED_RECORD'):
                        raise
                    if not waiting:
                        print(f'검수 포트 {parsed_argument_values.port} 사용 중. 기존 서버 종료까지 빌드를 대기합니다.', flush=True)
                        waiting = True
                    time.sleep(3)
            run_review_server(parsed_argument_values, listener)
