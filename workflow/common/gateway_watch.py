"""게이트웨이 소스 변경 감시. GUI·실행 기록은 제외하고 기존 프로세스 실행기를 사용한다."""
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

from workflow.common.management_environment import WORKFLOW_ROOT_DIRECTORY
from workflow.common.management_process import ManagementLaunchLogger, run_logged_management_command

MISSING_GENERATOR_EXIT = 75
BINDING_CHECK_MODULE = 'workflow.common.gateway_watch'
BINDING_CHECK_TIMEOUT_SECONDS = 15
BINDING_CHECK_LOG_EVENT = 'preflight'
GATEWAY_WATCH_SETTLE_SECONDS = .5
GATEWAY_WATCH_SOURCE_SUFFIXES = frozenset(('.py', '.yaml', '.yml', '.json'))
GATEWAY_WATCH_IGNORED_DIRECTORIES = frozenset(('__pycache__', 'node_modules', 'ui', 'tests'))
GATEWAY_WATCH_IGNORED_MODULES = frozenset((
    'gateway_watch.py', 'management_launcher.py', 'management_process.py', 'management_setup.py', 'management_client.py',
))


def collect_gateway_watch_paths(writer_workspace_config=None):
    return (
        WORKFLOW_ROOT_DIRECTORY/'gateway/server.py',
        WORKFLOW_ROOT_DIRECTORY/'mcp',
        WORKFLOW_ROOT_DIRECTORY/'workflow/build_block_map_review.py',
        WORKFLOW_ROOT_DIRECTORY/'workflow/common',
        WORKFLOW_ROOT_DIRECTORY/'workflow/domains',
        WORKFLOW_ROOT_DIRECTORY/'workflow/generators',
        WORKFLOW_ROOT_DIRECTORY/'generators',
        Path(writer_workspace_config) if writer_workspace_config is not None else WORKFLOW_ROOT_DIRECTORY/'.local/writer-agent/workspace.yaml',
    )


def snapshot_gateway_watch_paths(watched_source_paths):
    source_snapshot_records = []
    for watched_source_path in watched_source_paths:
        if watched_source_path.is_dir():
            selected_source_files = []
            for current_directory_path, child_directory_names, child_file_names in os.walk(watched_source_path):
                child_directory_names[:] = [directory_name_value for directory_name_value in child_directory_names if not directory_name_value.startswith('.') and directory_name_value not in GATEWAY_WATCH_IGNORED_DIRECTORIES]
                selected_source_files.extend(Path(current_directory_path)/file_name_value for file_name_value in child_file_names)
        else:
            selected_source_files = [watched_source_path]
        for selected_source_path in selected_source_files:
            if selected_source_path.suffix not in GATEWAY_WATCH_SOURCE_SUFFIXES or selected_source_path.name.startswith('.') or selected_source_path.name in GATEWAY_WATCH_IGNORED_MODULES:
                continue
            try:
                selected_source_stat = selected_source_path.stat()
            except FileNotFoundError:
                # 편집기의 원자적 교체·새 파일 생성은 다음 스냅샷과 비교한다.
                continue
            if selected_source_path.is_file():
                source_snapshot_records.append((str(selected_source_path), selected_source_stat.st_mtime_ns, selected_source_stat.st_size))
    return tuple(sorted(source_snapshot_records))


def validate_gateway_bindings(writer_workspace_config=None):
    """실제 등록 경로를 사용하되 HTTP 서버, 채팅 디스패처와 GPU 스케줄러는 시작하지 않는다."""
    from workflow.common import management_runtime
    from workflow.domains.hermes_agent.documents.management import HermesDocumentManager
    from workflow.domains.hermes_agent.service import HermesServiceManager

    documents = HermesDocumentManager(writer_workspace_config) if writer_workspace_config else HermesDocumentManager()
    bindings = management_runtime._bind_generation_services(documents)
    hermes = HermesServiceManager(document_service=documents)
    management_runtime._bind_runtime_services(bindings, hermes)
    management_runtime.ManagementServiceRuntime(bindings, documents.handle_writer_request, documents.close_writer_worker)


def gateway_binding_error(writer_workspace_config):
    """감시기 모듈 캐시와 분리해 변경본을 검사한다. 검사 실패는 기존 자식의 종료 사유가 아니다."""
    command = [sys.executable, '-B', '-m', BINDING_CHECK_MODULE]
    if writer_workspace_config is not None:
        command.append(str(Path(writer_workspace_config).absolute()))
    try:
        result = subprocess.run(
            command, cwd=WORKFLOW_ROOT_DIRECTORY, capture_output=True,
            text=True, errors='replace', timeout=BINDING_CHECK_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return str(error)
    if result.returncode:
        detail = result.stderr.strip()
        return detail.splitlines()[-1] if detail else f'exit={result.returncode}'
    return None


def run_gateway_watch_mode(server_port_number, writer_workspace_config=None, minimax_preferred=False):
    gateway_command_values = [sys.executable, str(WORKFLOW_ROOT_DIRECTORY/'gateway/server.py'), '--port', str(server_port_number)]
    if minimax_preferred:
        gateway_command_values.append('--minimax')
    if writer_workspace_config is not None:
        gateway_command_values.extend(['--writer-agent-config', str(Path(writer_workspace_config).absolute())])
    watched_source_paths = collect_gateway_watch_paths(writer_workspace_config)
    launcher_trace_logger = ManagementLaunchLogger('gateway-watch')
    try:
        launcher_trace_logger.emit_launch_trace('start', f'port={server_port_number} paths={[str(source_path_value) for source_path_value in watched_source_paths]} log={launcher_trace_logger.output_log_path}')
        while True:
            previous_source_snapshot = snapshot_gateway_watch_paths(watched_source_paths)
            pending_change_time = None

            def check_gateway_changes():
                nonlocal previous_source_snapshot, pending_change_time
                current_source_snapshot = snapshot_gateway_watch_paths(watched_source_paths)
                if current_source_snapshot != previous_source_snapshot:
                    previous_source_snapshot = current_source_snapshot
                    pending_change_time = time.monotonic()
                if pending_change_time is None or time.monotonic() - pending_change_time < GATEWAY_WATCH_SETTLE_SECONDS:
                    return False
                # 실패한 입력은 한 번만 기록하고 검사 도중 편집된 경우 다음 변경 감지를 기다린다.
                pending_change_time = None
                binding_error = gateway_binding_error(writer_workspace_config)
                if binding_error is not None:
                    launcher_trace_logger.emit_launch_trace(BINDING_CHECK_LOG_EVENT, f'재시작 보류 · {binding_error}')
                    return False
                return snapshot_gateway_watch_paths(watched_source_paths) == current_source_snapshot

            try:
                if not run_logged_management_command(gateway_command_values, launcher_trace_logger, check_gateway_changes):
                    return
            except subprocess.CalledProcessError as error:
                if error.returncode != MISSING_GENERATOR_EXIT:
                    raise
                launcher_trace_logger.emit_launch_trace('wait', '생성기 모듈 누락 · 소스 변경 후 게이트웨이를 다시 시작합니다.')
                try:
                    while not check_gateway_changes():
                        time.sleep(GATEWAY_WATCH_SETTLE_SECONDS)
                except KeyboardInterrupt:
                    return
    except Exception:
        launcher_trace_logger.emit_launch_trace('failure', traceback.format_exc())
        print('최근 실행 로그:\n' + '\n'.join(launcher_trace_logger.recent_output_lines), file=sys.stderr, flush=True)
        raise
    finally:
        launcher_trace_logger.close_launch_log()


if __name__ == '__main__':
    validate_gateway_bindings(*sys.argv[1:])
