"""공용 GPU 예약 내에서 격리된 Hermes 운영·코드 작업을 실행한다."""
from functools import partial
import errno
import json
import hashlib
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import select
import signal
import socket
import subprocess
import sys
import threading
from tempfile import TemporaryDirectory
import time
import urllib.error
import urllib.request

WORKFLOW_ROOT_DIRECTORY = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(WORKFLOW_ROOT_DIRECTORY))
from generators.writer_agent.prepare import RUNTIME_INSTALL_ROOT, RUNTIME_SERVER_PATH, calculate_file_digest
from workflow.common.generation_records import write_record_atomically
from workflow.domains.hermes_agent.job_records import HERMES_SERVICE_NAME, WORKER_FAILED_STATE, WORKER_STATUS_FILENAME
from workflow.common.hermes_model_routing import COMPLEX_MODEL, LEGACY_MODEL, OPENAI_MODELS, saved_model_profile
from workflow.common.hermes_model_download import HERMES_MODEL_FILENAME, current_hermes_model_directory, verify_hermes_model_integrity
from workflow.domains.hermes_agent.runtime_integrity import chat_runtime_mounts
from workflow.domains.hermes_agent.verification import validate_hermes_verification_modules
from workflow.domains.hermes_agent.workspace_config import resolve_workspace
from workflow.domains.hermes_agent.workspace_snapshot import WORKFLOW_REPOSITORY_NAME, WORKSPACE_RULES_FILENAME
from workflow.domains.hermes_agent.direct_workspace import (
    DIRECT_WORKSPACE_SCOPE, collect_direct_diff, direct_mounts, prepare_direct_workspace,
)
from workflow.domains.hermes_agent.management_bridge import serve_hermes_observer_connections
from workflow.domains.hermes_agent.task_guide_catalog import build_task_guide_catalog
from workflow.domains.hermes_agent.workflow_skills import SKILL_ROOT, select_workflow_skills
from workflow.domains.hermes_agent.progress_watch import ProgressWatch, wait_for_progress

HERMES_SANDBOX_CLIENT = Path(__file__).with_name('sandbox_client.py')
HERMES_CONTEXT_RUNTIME = Path(__file__).with_name('context_runtime.py')
HERMES_LIVE_LAUNCHER = Path(__file__).with_name('live_instruction_launcher.py')
HERMES_LIVE_RUNTIME = Path(__file__).with_name('live_instruction_runtime.py')
HERMES_LIVE_SITECUSTOMIZE = Path(__file__).with_name('live_instruction_sitecustomize.py')
HERMES_LIVE_WORKER_ADAPTER = Path(__file__).with_name('live_instruction_worker_adapter.py')
HERMES_OBSERVER_CLIENT = Path(__file__).with_name('management_status_client.py')
HERMES_FORM_CLIENT = Path(__file__).with_name('minimax_form_client.py')
HERMES_WRITER_DIRECT_CLIENT = Path(__file__).with_name('writer_direct_client.py')
HERMES_GIT_WORKSPACE_CLIENT = Path(__file__).with_name('git_workspace_client.py')


def writer_session_for_request(request, *, resident=False):
    """작성 도구와 상주 작업 모두 보고 세션을 우선하고 없으면 문맥 세션을 사용한다."""
    worker_session_id = request.get(WORKER_REPORT_SESSION_KEY) or (
        request.get(WORKER_CONTEXT_KEY) or {}
    ).get(WORKER_CONTEXT_SESSION_KEY)
    if resident and not worker_session_id:
        raise ValueError('상주 모델의 대화 세션을 확인할 수 없습니다.')
    return worker_session_id


CONTROL_SCRIPTS_DIRECTORY = 'control-scripts'
CONTROL_SCRIPT_CHANGED_MESSAGE = 'Hermes 제어 스크립트가 준비 중 변경되었습니다. 다시 접수하세요.'


def _open_control_script(control_script_path: str, requested_open_flags: int) -> int:
    """열기 직전에 파일이 링크로 바뀌어도 링크 대상을 읽지 않는다."""
    try:
        return os.open(control_script_path, requested_open_flags | os.O_NOFOLLOW)
    except OSError as script_open_error:
        if script_open_error.errno == errno.ELOOP:
            raise RuntimeError(CONTROL_SCRIPT_CHANGED_MESSAGE) from script_open_error
        raise


def _read_control_script(control_script_path: Path) -> bytes:
    with open(control_script_path, 'rb', opener=_open_control_script) as control_script_stream:
        return control_script_stream.read()


def _verified_control_scripts() -> dict[str, bytes]:
    """모든 원본을 한 차례 읽은 뒤 다시 대조해 준비 중 내용이 바뀐 작업을 거부한다."""
    control_script_paths = (
        HERMES_SANDBOX_CLIENT,
        HERMES_CONTEXT_RUNTIME,
        HERMES_OBSERVER_CLIENT,
        HERMES_FORM_CLIENT,
        HERMES_WRITER_DIRECT_CLIENT,
        HERMES_LIVE_LAUNCHER,
        HERMES_LIVE_RUNTIME,
        HERMES_LIVE_SITECUSTOMIZE,
        HERMES_LIVE_WORKER_ADAPTER,
        HERMES_GIT_WORKSPACE_CLIENT,
    )
    control_script_contents = {
        control_script_path.name: _read_control_script(control_script_path)
        for control_script_path in control_script_paths
    }
    for control_script_path in control_script_paths:
        if _read_control_script(control_script_path) != control_script_contents[control_script_path.name]:
            raise RuntimeError(CONTROL_SCRIPT_CHANGED_MESSAGE)
    return control_script_contents


def snapshot_control_scripts(job_directory: str | Path) -> Path:
    """검증 후에만 작업별 폴더를 만든다. 저장 중 실패하면 일부 사본이 남고 기존 폴더는 재사용하지 않는다."""
    control_script_contents = _verified_control_scripts()
    control_script_directory = Path(job_directory) / CONTROL_SCRIPTS_DIRECTORY
    control_script_directory.mkdir(mode=0o700)
    for control_script_name, control_script_bytes in control_script_contents.items():
        (control_script_directory / control_script_name).write_bytes(control_script_bytes)
    return control_script_directory


def build_hermes_sandbox_environment():
    """호스트 인증정보를 PID 네임스페이스 안에 상속하지 않는다."""
    return {'PATH':'/usr/local/bin:/usr/bin:/bin', 'HOME':'/tmp', 'LANG':'C.UTF-8', 'PYTHONSAFEPATH':'1', 'PYTHONDONTWRITEBYTECODE':'1', 'PYTHONUNBUFFERED':'1'}


CONTEXT_MODE_KEY = 'context_mode'
CODING_CONTEXT_MODE = 'coding'
CONTEXT_THRESHOLD_KEY = 'threshold_tokens'
CONTEXT_MESSAGES_KEY = 'messages'
CONTEXT_DIGEST_KEY = 'messages_digest'
CONTEXT_AUTOMATIC_KEY = 'automatic'
CONTEXT_FORCE_KEY = 'force'
CONTEXT_ONLY_KEY = 'only'
CONTEXT_BOOLEAN_KEYS = (CONTEXT_AUTOMATIC_KEY, CONTEXT_FORCE_KEY, CONTEXT_ONLY_KEY)
REQUIRED_CONTEXT_KEYS = frozenset({
    'session_id', 'count', 'digest', 'expected_checkpoint',
    CONTEXT_DIGEST_KEY, CONTEXT_MESSAGES_KEY, *CONTEXT_BOOLEAN_KEYS,
})
ALLOWED_CONTEXT_KEYS = REQUIRED_CONTEXT_KEYS | {CONTEXT_MODE_KEY, CONTEXT_THRESHOLD_KEY}
CONTEXT_EXCHANGE_DIRECTORY = 'context-exchange'
CONTEXT_INPUT_FILENAME = 'input.json'
INVALID_CONTEXT_MESSAGE = '대화 문맥 작업 형식 오류'


def _validate_context_request(worker_context_record: dict) -> None:
    """교환 폴더 생성 전에 요청 형식과 접수 당시 메시지의 일치 여부를 확인한다."""
    from workflow.domains.hermes_agent.context_runtime import resolve_context_threshold

    if not isinstance(worker_context_record, dict):
        raise ValueError(INVALID_CONTEXT_MESSAGE)
    if not REQUIRED_CONTEXT_KEYS <= worker_context_record.keys() <= ALLOWED_CONTEXT_KEYS:
        raise ValueError(INVALID_CONTEXT_MESSAGE)
    if worker_context_record.get(CONTEXT_MODE_KEY, CODING_CONTEXT_MODE) != CODING_CONTEXT_MODE:
        raise ValueError(INVALID_CONTEXT_MESSAGE)
    if any(type(worker_context_record[context_flag_key]) is not bool for context_flag_key in CONTEXT_BOOLEAN_KEYS):
        raise ValueError(INVALID_CONTEXT_MESSAGE)
    context_message_list = worker_context_record[CONTEXT_MESSAGES_KEY]
    if not isinstance(context_message_list, list):
        raise ValueError(INVALID_CONTEXT_MESSAGE)
    resolve_context_threshold(worker_context_record.get(CONTEXT_THRESHOLD_KEY))
    serialized_context_messages = json.dumps(
        context_message_list, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
    ).encode()
    if hashlib.sha256(serialized_context_messages).hexdigest() != worker_context_record[CONTEXT_DIGEST_KEY]:
        raise ValueError('대화 문맥 입력이 변경되었습니다.')


def _build_context_input(worker_context_record: dict) -> dict:
    """코딩 모드는 기준값을 명시한 경우에만 자동 압축한다. 모드가 없는 기존 요청은 자동 설정을 따른다."""
    _validate_context_request(worker_context_record)
    requested_threshold_tokens = worker_context_record.get(CONTEXT_THRESHOLD_KEY)
    automatic_compression_enabled = worker_context_record[CONTEXT_AUTOMATIC_KEY]
    if worker_context_record.get(CONTEXT_MODE_KEY) == CODING_CONTEXT_MODE and requested_threshold_tokens is None:
        automatic_compression_enabled = False
    context_input_record = {
        CONTEXT_MESSAGES_KEY: worker_context_record[CONTEXT_MESSAGES_KEY],
        CONTEXT_AUTOMATIC_KEY: automatic_compression_enabled,
        CONTEXT_FORCE_KEY: worker_context_record[CONTEXT_FORCE_KEY],
    }
    if requested_threshold_tokens is not None:
        context_input_record[CONTEXT_THRESHOLD_KEY] = requested_threshold_tokens
    return context_input_record


SANDBOX_COMMAND_SEPARATOR = '--'
SANDBOX_WRITABLE_BIND = '--bind'
SANDBOX_READONLY_BIND = '--ro-bind'
SANDBOX_WORKSPACE_PATH = '/workspace'
SANDBOX_CONTROL_DIRECTORY = '/control'
SANDBOX_CONTEXT_RUNTIME = '/control/context_runtime.py'
SANDBOX_CONTEXT_EXCHANGE = '/control/context'
CONTEXT_ONLY_OPTION = '--context-only'
CONTEXT_PREPARATION_PHASE = '대화 문맥 준비'
WORKER_SERVER_LOG = 'server.log'
WORKER_EVENTS_FILENAME = 'hermes-events.jsonl'
SANDBOX_TERMINATION_SECONDS = 3
CONTEXT_RUNTIME_ENVIRONMENT = {
    'PYTHONPATH': '/runtime',
    'HERMES_HOME': '/tmp/hermes-home',
    'TERMINAL_CWD': SANDBOX_WORKSPACE_PATH,
    'HERMES_API_TIMEOUT': '3600',
}


def _build_context_command(worker_job_path: Path, sandbox_arguments: list[str]) -> list[str]:
    """본 작업 명령은 보존하고 문맥 준비용 사본에서만 작업 공간과 하위 마운트를 읽기 전용으로 바꾼다."""
    sandbox_command_boundary = sandbox_arguments.index(SANDBOX_COMMAND_SEPARATOR)
    context_mount_arguments = sandbox_arguments[:sandbox_command_boundary]
    for mount_option_index in range(len(context_mount_arguments) - 2):
        if context_mount_arguments[mount_option_index] != SANDBOX_WRITABLE_BIND:
            continue
        mount_target_path = context_mount_arguments[mount_option_index + 2]
        if mount_target_path == SANDBOX_WORKSPACE_PATH or mount_target_path.startswith(SANDBOX_WORKSPACE_PATH + '/'):
            context_mount_arguments[mount_option_index] = SANDBOX_READONLY_BIND

    context_runtime_path = worker_job_path / CONTROL_SCRIPTS_DIRECTORY / HERMES_CONTEXT_RUNTIME.name
    context_exchange_path = worker_job_path / CONTEXT_EXCHANGE_DIRECTORY
    return [
        *context_mount_arguments,
        SANDBOX_READONLY_BIND, str(context_runtime_path), SANDBOX_CONTEXT_RUNTIME,
        SANDBOX_WRITABLE_BIND, str(context_exchange_path), SANDBOX_CONTEXT_EXCHANGE,
        *sandbox_arguments[sandbox_command_boundary:],
        CONTEXT_ONLY_OPTION,
    ]


def _terminate_worker_child(worker_child_process: subprocess.Popen, termination_timeout_seconds: int) -> None:
    """종료 요청 후에도 남은 프로세스만 강제 종료하고 종료 상태를 회수한다."""
    worker_child_process.terminate()
    try:
        worker_child_process.wait(timeout=termination_timeout_seconds)
    except subprocess.TimeoutExpired:
        worker_child_process.kill()
        worker_child_process.wait()


def _stop_sandbox_process(worker_sandbox_process: subprocess.Popen) -> None:
    _terminate_worker_child(worker_sandbox_process, SANDBOX_TERMINATION_SECONDS)


def _run_context_preparation(worker_job_path: Path, sandbox_arguments: list[str], worker_event_stream) -> None:
    """진행 감시가 중단되면 자식 프로세스를 정리하고 원래 예외를 전달한다."""
    context_sandbox_command = _build_context_command(worker_job_path, sandbox_arguments)
    context_process_environment = {**build_hermes_sandbox_environment(), **CONTEXT_RUNTIME_ENVIRONMENT}
    context_progress_watch = ProgressWatch(worker_job_path / WORKER_SERVER_LOG, worker_job_path / WORKER_EVENTS_FILENAME)
    context_sandbox_process = subprocess.Popen(
        context_sandbox_command, stdout=worker_event_stream, stderr=subprocess.STDOUT, env=context_process_environment,
    )
    try:
        context_exit_code = wait_for_progress(
            context_sandbox_process, context_progress_watch, phase=CONTEXT_PREPARATION_PHASE,
        )
    except BaseException:
        _stop_sandbox_process(context_sandbox_process)
        raise
    if context_exit_code:
        raise RuntimeError('대화 문맥 준비에 실패했습니다. 기존 대화는 유지됩니다.')


CONTEXT_RESULT_FILENAME = 'result.json'
CONTEXT_STATUS_FILENAME = 'context-status.json'
WORKER_QUERY_FILENAME = 'query.txt'
MAXIMUM_CONTEXT_RESULT_BYTES = 16_000_000
CONTEXT_STATE_KEY = 'state'
CONTEXT_QUERY_KEY = 'query'
COMPRESSED_CONTEXT_STATE = 'compressed'
CONTEXT_RESULT_STATES = ('disabled', 'not_needed', 'unchanged', COMPRESSED_CONTEXT_STATE)
CONTEXT_STATUS_FIELDS = (CONTEXT_STATE_KEY, 'tokens', 'tokens_after', 'protected_tokens', 'threshold')
OPENAI_SANDBOX_OPTION = '--openai'
CONTEXT_MEASUREMENT_KEY = 'measurement'
UTF8_CONTEXT_MEASUREMENT = 'utf8_upper_bound'
CONTEXT_STATUS_MODE_KEY = 'mode'


def _read_verified_context(
    context_exchange_path: Path,
    worker_query_path: Path,
    worker_context_record: dict,
) -> dict:
    """격리 결과의 질문을 직접 재구성해 대조한다. 압축하지 않았다면 메시지 원문도 같아야 한다."""
    from workflow.domains.hermes_agent.context_runtime import format_context_query

    context_result_path = context_exchange_path / CONTEXT_RESULT_FILENAME
    if (
        context_result_path.is_symlink()
        or not context_result_path.is_file()
        or context_result_path.stat().st_size > MAXIMUM_CONTEXT_RESULT_BYTES
    ):
        raise RuntimeError('대화 문맥 준비 결과를 확인할 수 없습니다.')
    context_result_record = json.loads(context_result_path.read_text(encoding='utf-8'))
    if (
        not isinstance(context_result_record, dict)
        or context_result_record.get(CONTEXT_STATE_KEY) not in CONTEXT_RESULT_STATES
        or not isinstance(context_result_record.get(CONTEXT_MESSAGES_KEY), list)
    ):
        raise RuntimeError('대화 문맥 준비 결과 형식 오류')

    prepared_context_messages = context_result_record[CONTEXT_MESSAGES_KEY]
    original_worker_query = worker_query_path.read_text(encoding='utf-8')
    expected_worker_query = format_context_query(prepared_context_messages, original_worker_query)
    if context_result_record.get(CONTEXT_QUERY_KEY) != expected_worker_query:
        raise RuntimeError('대화 문맥 준비 결과가 입력과 일치하지 않습니다.')
    if (
        context_result_record[CONTEXT_STATE_KEY] != COMPRESSED_CONTEXT_STATE
        and prepared_context_messages != worker_context_record[CONTEXT_MESSAGES_KEY]
    ):
        raise RuntimeError('압축하지 않은 대화 문맥이 변경되었습니다.')
    return context_result_record


def _commit_context_checkpoint(worker_context_record: dict, prepared_context_messages: list) -> None:
    """현재 세션의 원문을 검증하고 접수 당시 체크포인트가 유지된 경우에만 압축 결과를 저장한다."""
    from workflow.domains.hermes_agent.context_checkpoint import validate_context_checkpoint
    from workflow.domains.hermes_agent.session_store import HermesSessionStore

    context_checkpoint_record = {
        'count': worker_context_record['count'],
        'digest': worker_context_record['digest'],
        CONTEXT_MESSAGES_KEY: prepared_context_messages,
        'created_at': datetime.now(timezone.utc).isoformat(),
    }
    worker_session_id = worker_context_record['session_id']
    worker_session_store = HermesSessionStore()
    current_session_record = worker_session_store.read_session_record(worker_session_id)
    validate_context_checkpoint(context_checkpoint_record, current_session_record[CONTEXT_MESSAGES_KEY])
    worker_session_store.commit_context_checkpoint(
        worker_session_id, context_checkpoint_record, worker_context_record['expected_checkpoint'],
    )


def _build_context_status(context_result_record: dict, uses_coding_context: bool, sandbox_arguments: list[str]) -> dict:
    """질문과 메시지 본문을 제외한 측정 결과만 상태 파일에 남긴다."""
    context_status_record = {
        status_field_name: context_result_record.get(status_field_name) for status_field_name in CONTEXT_STATUS_FIELDS
    }
    if uses_coding_context:
        context_status_record[CONTEXT_STATUS_MODE_KEY] = CODING_CONTEXT_MODE
    if OPENAI_SANDBOX_OPTION in sandbox_arguments:
        context_status_record[CONTEXT_MEASUREMENT_KEY] = UTF8_CONTEXT_MEASUREMENT
    return context_status_record


def prepare_worker_context(job_directory: Path, context: dict, sandbox_arguments: list[str], event_stream) -> str:
    """검증된 문맥만 적용한다. 코딩용 요약은 이번 작업에만 사용한다.

    일반 대화의 체크포인트를 먼저 저장하므로 이후 질문이나 상태 파일 쓰기가 실패해도 세션 기록은 남는다.
    """
    context_input_record = _build_context_input(context)
    context_exchange_path = job_directory / CONTEXT_EXCHANGE_DIRECTORY
    context_exchange_path.mkdir()
    write_record_atomically(context_exchange_path / CONTEXT_INPUT_FILENAME, context_input_record)
    _run_context_preparation(job_directory, sandbox_arguments, event_stream)

    worker_query_path = job_directory / WORKER_QUERY_FILENAME
    context_result_record = _read_verified_context(context_exchange_path, worker_query_path, context)
    prepared_context_state = context_result_record[CONTEXT_STATE_KEY]
    uses_coding_context = context.get(CONTEXT_MODE_KEY) == CODING_CONTEXT_MODE
    if prepared_context_state == COMPRESSED_CONTEXT_STATE and not uses_coding_context:
        _commit_context_checkpoint(context, context_result_record[CONTEXT_MESSAGES_KEY])

    worker_query_path.write_text(context_result_record[CONTEXT_QUERY_KEY], encoding='utf-8')
    context_status_record = _build_context_status(context_result_record, uses_coding_context, sandbox_arguments)
    write_record_atomically(job_directory / CONTEXT_STATUS_FILENAME, context_status_record)
    return prepared_context_state


GPU_RESERVATION_PATH_VARIABLE = 'SLIME_GPU_RESERVATION_PATH'
HERMES_PROCESS_TOKEN_VARIABLE = 'SLIME_HERMES_PROCESS_TOKEN'
WORKER_PROCESS_TOKEN_PATTERN = re.compile(r'[0-9a-f]{32}')
WORKER_PROCESS_STAT_PATH = Path('/proc/self/stat')
PROCESS_NAME_TERMINATOR = ') '
PROCESS_START_FIELD_INDEX = 19
GPU_RESERVATION_TIMEOUT_SECONDS = 20
GPU_RESERVATION_POLL_SECONDS = 0.1
RESERVATION_JOB_PATH_KEY = 'path'
RESERVATION_SERVICE_NAME_KEY = 'service'
RESERVATION_PROCESS_GROUP_KEY = 'worker_pgid'
RESERVATION_START_TOKEN_KEY = 'worker_start_token'
RESERVATION_PROCESS_TOKEN_KEY = 'worker_process_token'


def _read_worker_start_token() -> str:
    """공백과 괄호가 가능한 프로세스 이름 뒤부터 세면 /proc의 22번째 필드인 시작 시각은 인덱스 19다."""
    worker_stat_text = WORKER_PROCESS_STAT_PATH.read_text()
    worker_stat_fields = worker_stat_text.rpartition(PROCESS_NAME_TERMINATOR)[2].split()
    return worker_stat_fields[PROCESS_START_FIELD_INDEX]


def _matches_worker_reservation(
    worker_reservation_path: Path,
    worker_job_path: str,
    worker_start_token: str,
    worker_process_token: str,
) -> bool:
    """대기열이 작업자 정보를 기록하기 전이거나 예약을 읽을 수 없으면 실행을 허용하지 않는다."""
    try:
        worker_reservation_record = json.loads(worker_reservation_path.read_text())
    except (OSError, ValueError):
        return False
    if not isinstance(worker_reservation_record, dict):
        return False
    registered_process_group = worker_reservation_record.get(RESERVATION_PROCESS_GROUP_KEY)
    return (
        worker_reservation_record.get(RESERVATION_JOB_PATH_KEY) == worker_job_path
        and worker_reservation_record.get(RESERVATION_SERVICE_NAME_KEY) == HERMES_SERVICE_NAME
        and type(registered_process_group) is int
        and registered_process_group == os.getpgrp()
        and worker_reservation_record.get(RESERVATION_START_TOKEN_KEY) == worker_start_token
        and worker_reservation_record.get(RESERVATION_PROCESS_TOKEN_KEY) == worker_process_token
    )


def wait_hermes_gpu_reservation(worker_job_directory: str | Path) -> None:
    """실행기 종료 후에도 대기열이 작업자를 회수할 수 있도록 그룹 등록을 기다린다.

    예약 환경이 올바르지 않으면 즉시 중단하고 등록이 확인되지 않으면 제한 시간 후 실패한다.
    """
    worker_reservation_value = os.environ.get(GPU_RESERVATION_PATH_VARIABLE)
    worker_process_token = os.environ.get(HERMES_PROCESS_TOKEN_VARIABLE)
    if not worker_reservation_value or not worker_process_token or not WORKER_PROCESS_TOKEN_PATTERN.fullmatch(worker_process_token):
        raise RuntimeError('공용 GPU 대기열 예약 없이 Hermes를 실행할 수 없습니다.')

    worker_reservation_path = Path(worker_reservation_value)
    worker_job_path = str(worker_job_directory)
    worker_start_token = _read_worker_start_token()
    reservation_deadline_time = time.monotonic() + GPU_RESERVATION_TIMEOUT_SECONDS
    while time.monotonic() < reservation_deadline_time:
        if _matches_worker_reservation(worker_reservation_path, worker_job_path, worker_start_token, worker_process_token):
            return
        time.sleep(GPU_RESERVATION_POLL_SECONDS)
    raise RuntimeError('공용 GPU 예약에 Hermes 프로세스 그룹을 등록하지 못했습니다.')


MODEL_SERVER_HOST = '127.0.0.1'
MODEL_SOCKET_TIMEOUT_SECONDS = 15
MODEL_RELAY_IDLE_SECONDS = 3600
MODEL_RELAY_BUFFER_BYTES = 64 * 1024


def _relay_model_streams(worker_client_socket: socket.socket, worker_server_socket: socket.socket) -> None:
    """어느 한쪽이 전송을 끝내거나 양쪽 모두 유휴 시간을 넘기면 중계를 마친다."""
    connected_model_sockets = (worker_client_socket, worker_server_socket)
    while True:
        worker_readable_sockets, _, _ = select.select(connected_model_sockets, [], [], MODEL_RELAY_IDLE_SECONDS)
        if not worker_readable_sockets:
            return
        for worker_read_socket in worker_readable_sockets:
            worker_payload_bytes = worker_read_socket.recv(MODEL_RELAY_BUFFER_BYTES)
            if not worker_payload_bytes:
                return
            if worker_read_socket is worker_client_socket:
                worker_server_socket.sendall(worker_payload_bytes)
            else:
                worker_client_socket.sendall(worker_payload_bytes)


def relay_worker_model_connection(worker_client_socket: socket.socket, worker_server_port: int) -> None:
    """호출자가 넘긴 연결을 맡는다. 모델 접속 실패나 통신 오류가 나면 해당 연결만 닫는다."""
    model_server_address = (MODEL_SERVER_HOST, worker_server_port)
    try:
        with worker_client_socket, socket.create_connection(
            model_server_address, timeout=MODEL_SOCKET_TIMEOUT_SECONDS,
        ) as worker_server_socket:
            _relay_model_streams(worker_client_socket, worker_server_socket)
    except OSError:
        return


def serve_worker_model_proxy(worker_listen_socket: socket.socket, worker_server_port: int) -> None:
    """연결마다 중계를 시작한다. 수신 중단 시 이미 시작한 중계는 각자 종료한다."""
    while True:
        try:
            worker_client_socket, _ = worker_listen_socket.accept()
        except OSError:
            return
        model_relay_thread = threading.Thread(
            target=relay_worker_model_connection,
            args=(worker_client_socket, worker_server_port),
            daemon=True,
        )
        try:
            model_relay_thread.start()
        except RuntimeError:
            worker_client_socket.close()
            raise


MODEL_MANIFEST_FILENAME = 'prepared.json'
MODEL_SERVER_DIGEST_KEY = 'server_binary_sha256'
MODEL_LIBRARY_PATHS_KEY = 'runtime_library_paths'
MODEL_FILE_OPTION = '-m'
MODEL_ENDPOINT_OPTIONS = ('--alias', 'hermes-local', '--host', MODEL_SERVER_HOST, '--port')
MODEL_INFERENCE_OPTIONS = (
    '-ngl', 'all', '--fit', 'off', '-c', '64000', '-np', '1',
    '-b', '256', '-ub', '128', '--jinja', '--no-context-shift', '--verbosity', '4',
)
MODEL_TEMP_DIRECTORY_PREFIX = 'model-tmp-'
OPENAI_EXECUTION_LABEL = 'OpenAI API'
RESIDENT_EXECUTION_LABEL = 'resident GPU reservation verified'


def verified_model_library_paths() -> list[str]:
    """준비 기록과 서버 바이너리가 일치할 때만 실행에 사용할 라이브러리 경로를 반환한다."""
    runtime_manifest_path = RUNTIME_INSTALL_ROOT / MODEL_MANIFEST_FILENAME
    runtime_manifest_record = json.loads(runtime_manifest_path.read_text(encoding='utf-8'))
    if calculate_file_digest(RUNTIME_SERVER_PATH) != runtime_manifest_record[MODEL_SERVER_DIGEST_KEY]:
        raise RuntimeError('추론 서버 바이너리 SHA-256 불일치')
    return runtime_manifest_record[MODEL_LIBRARY_PATHS_KEY]


def select_model_server_port() -> int:
    """루프백에서 빈 포트를 찾는다. 반환 시 소켓을 닫으므로 서버 시작 전까지 포트를 점유하지 않는다."""
    with socket.socket() as model_port_socket:
        model_port_socket.bind((MODEL_SERVER_HOST, 0))
        return model_port_socket.getsockname()[1]


def build_model_server_arguments(worker_server_port: int) -> list[str]:
    """상주 작업자가 추가 옵션을 붙일 수 있도록 호출마다 새 목록을 만든다."""
    worker_model_path = current_hermes_model_directory() / HERMES_MODEL_FILENAME
    return [
        str(RUNTIME_SERVER_PATH), MODEL_FILE_OPTION, str(worker_model_path),
        *MODEL_ENDPOINT_OPTIONS, str(worker_server_port),
        *MODEL_INFERENCE_OPTIONS,
    ]


def build_model_server_environment(runtime_library_paths: list[str], temporary_directory_path: str | Path) -> dict[str, str]:
    """로컬 추론 서버 전용 환경이다. 격리 클라이언트에는 호스트 환경을 전달하지 않는다."""
    return dict(
        os.environ,
        LD_LIBRARY_PATH=os.pathsep.join([str(RUNTIME_SERVER_PATH.parent), *runtime_library_paths]),
        HIP_VISIBLE_DEVICES='0',
        TMPDIR=str(temporary_directory_path),
    )


MODEL_STARTUP_TIMEOUT_SECONDS = 240
MODEL_HEALTH_TIMEOUT_SECONDS = 2
MODEL_HEALTH_POLL_SECONDS = 1
MODEL_STARTUP_LOG_TAIL = 2000
MODEL_HEALTH_URL_TEMPLATE = 'http://{host}:{port}/health'
MODEL_HEALTH_STATUS_KEY = 'status'
MODEL_HEALTH_READY_STATUS = 'ok'
MODEL_OFFLOAD_PATTERN = re.compile(r'offloaded (\d+)/(\d+) layers to GPU')


def _model_server_ready(worker_server_port: int) -> bool:
    """연결 실패와 준비 중 응답은 재조회한다. JSON 해석 오류는 호출자에게 전달한다."""
    model_health_url = MODEL_HEALTH_URL_TEMPLATE.format(host=MODEL_SERVER_HOST, port=worker_server_port)
    try:
        with urllib.request.urlopen(model_health_url, timeout=MODEL_HEALTH_TIMEOUT_SECONDS) as model_health_response:
            model_health_record = json.load(model_health_response)
    except (urllib.error.URLError, TimeoutError):
        return False
    return isinstance(model_health_record, dict) and model_health_record.get(MODEL_HEALTH_STATUS_KEY) == MODEL_HEALTH_READY_STATUS


def _verify_model_offload(worker_log_path: Path) -> str:
    """서버가 응답하더라도 전체 레이어 수가 양수이고 전부 GPU에 적재돼야 준비 완료로 본다."""
    model_offload_match = MODEL_OFFLOAD_PATTERN.search(worker_log_path.read_text(errors='replace'))
    if model_offload_match:
        loaded_layer_count, total_layer_count = model_offload_match.groups()
        if int(total_layer_count) > 0 and loaded_layer_count == total_layer_count:
            return model_offload_match.group(0)
    raise RuntimeError('모든 모델 레이어의 GPU 적재를 확인하지 못했습니다.')


def wait_worker_model_ready(
    worker_server_process: subprocess.Popen,
    worker_server_port: int,
    worker_log_path: Path,
) -> str:
    """모델 서버의 준비 응답을 기다린 뒤 GPU 적재 기록을 반환한다. 실패 시 프로세스 정리는 호출자가 맡는다."""
    model_startup_deadline = time.monotonic() + MODEL_STARTUP_TIMEOUT_SECONDS
    while time.monotonic() < model_startup_deadline:
        if worker_server_process.poll() is not None:
            startup_log_tail = worker_log_path.read_text(errors='replace')[-MODEL_STARTUP_LOG_TAIL:]
            raise RuntimeError('로컬 모델 서버 시작 실패: ' + startup_log_tail)
        if _model_server_ready(worker_server_port):
            return _verify_model_offload(worker_log_path)
        time.sleep(MODEL_HEALTH_POLL_SECONDS)
    raise TimeoutError('로컬 모델 서버 준비 시간 초과')


MODEL_TERMINATION_SECONDS = 10
WORKER_EVENT_TYPE_KEY = 'type'
TOOL_USE_EVENT_TYPE = 'tool_use'
ISOLATED_WORKSPACE_SCOPE = 'isolated_workspace'
VERIFICATION_STATUS_KEY = 'status'
VERIFICATION_PASSED_STATE = 'passed'
VERIFICATION_FAILED_STATE = 'failed'
VERIFICATION_TIMED_OUT = 'timed_out'
VERIFICATION_NOT_RUN = 'not_run'
INCOMPLETE_VERIFICATION_STATES = (VERIFICATION_NOT_RUN, VERIFICATION_FAILED_STATE, VERIFICATION_TIMED_OUT)
WORKER_DIFF_FILENAME = 'change.diff'
WORKER_RESULT_FILENAME = 'result.json'
MODEL_USAGE_CONFLICT_MESSAGE = (
    'Hermes 모델이 준비 또는 사용 중이어서 작업을 시작하지 못했습니다. '
    '준비와 기존 작업의 종료를 확인한 뒤 새 요청을 검토하세요.'
)


def stop_hermes_model_process(worker_server_process: subprocess.Popen) -> None:
    _terminate_worker_child(worker_server_process, MODEL_TERMINATION_SECONDS)


def _count_recorded_tool_calls(worker_event_path: Path) -> int:
    """중단된 작업의 불완전한 줄은 건너뛰고 실제 도구 호출 이벤트만 센다."""
    if worker_event_path.is_symlink() or not worker_event_path.is_file():
        return 0
    recorded_tool_calls = 0
    with worker_event_path.open(encoding='utf-8', errors='replace') as worker_event_stream:
        for worker_event_line in worker_event_stream:
            try:
                worker_event_record = json.loads(worker_event_line)
            except ValueError:
                continue
            if isinstance(worker_event_record, dict) and worker_event_record.get(WORKER_EVENT_TYPE_KEY) == TOOL_USE_EVENT_TYPE:
                recorded_tool_calls += 1
    return recorded_tool_calls


def summarize_execution_evidence(event_path: Path, diff_bytes: bytes, verification: dict, *, direct: bool = False) -> dict:
    """도구 호출 횟수는 실행 성공을 뜻하지 않는다. 파일 변경과 독립 검증은 각각의 결과로 판정한다."""
    return {
        'tool_calls': _count_recorded_tool_calls(event_path),
        'workspace_changed': bool(diff_bytes),
        'independent_verification': verification[VERIFICATION_STATUS_KEY],
        'scope': DIRECT_WORKSPACE_SCOPE if direct else ISOLATED_WORKSPACE_SCOPE,
    }


def _save_direct_job_result(
    worker_job_directory: Path,
    worker_diff_bytes: bytes,
    worker_verification_record: dict,
    worker_agent_exit_code: int | None,
    worker_offload_value: str | None,
    worker_baseline_record: dict,
) -> None:
    """중단된 작업도 변경분부터 저장한다. 이후 결과 요약에 실패해도 변경 파일은 남는다."""
    (worker_job_directory / WORKER_DIFF_FILENAME).write_bytes(worker_diff_bytes)
    worker_execution_evidence = summarize_execution_evidence(
        worker_job_directory / WORKER_EVENTS_FILENAME, worker_diff_bytes, worker_verification_record, direct=True,
    )
    verification_is_incomplete = worker_verification_record[VERIFICATION_STATUS_KEY] in INCOMPLETE_VERIFICATION_STATES
    worker_result_record = {
        'agent_exit_code': worker_agent_exit_code,
        'gpu_offload': worker_offload_value,
        'baseline': worker_baseline_record,
        'diff_bytes': len(worker_diff_bytes),
        'verification': worker_verification_record,
        'evidence': worker_execution_evidence,
        'partial': worker_agent_exit_code != 0 or verification_is_incomplete,
    }
    write_record_atomically(worker_job_directory / WORKER_RESULT_FILENAME, worker_result_record)


VERIFICATION_AUDIT_SCRIPT = 'workflow/tests/run_management_audit.py'
VERIFICATION_CONTROL_SCRIPTS = (VERIFICATION_AUDIT_SCRIPT, 'workflow/tests/run_music_regression.py')
VERIFICATION_HASH_ALGORITHM = 'sha256'
VERIFICATION_LOG_FILENAME = 'verification.log'
VERIFICATION_TIMEOUT_SECONDS = 300
VERIFICATION_MODULE_OPTION = '--module'
SANDBOX_WORKFLOW_PATH = f'{SANDBOX_WORKSPACE_PATH}/{WORKFLOW_REPOSITORY_NAME}'
SANDBOX_ENVIRONMENT_DIRECTORY = '.venv'
SANDBOX_ENVIRONMENT_PATH = f'{SANDBOX_WORKSPACE_PATH}/{SANDBOX_ENVIRONMENT_DIRECTORY}'
SANDBOX_WORKFLOW_ENVIRONMENT = f'{SANDBOX_WORKFLOW_PATH}/{SANDBOX_ENVIRONMENT_DIRECTORY}'
VERIFICATION_PYTHON_PATH = f'{SANDBOX_ENVIRONMENT_PATH}/bin/python'
SANDBOX_GIT_DIRECTORY = '.git'
VERIFICATION_DIRECTORY_OPTION = '--chdir'
SANDBOX_BASE_OPTIONS = (
    'bwrap', '--die-with-parent', '--unshare-all', '--clearenv',
    SANDBOX_READONLY_BIND, '/usr', '/usr',
    SANDBOX_READONLY_BIND, '/lib', '/lib',
    SANDBOX_READONLY_BIND, '/lib64', '/lib64',
    SANDBOX_READONLY_BIND, '/bin', '/bin',
    SANDBOX_READONLY_BIND, '/etc/ssl', '/etc/ssl',
    '--size', '2147483648', '--tmpfs', '/tmp',
)
SANDBOX_DEVICE_MOUNTS = ('--proc', '/proc', '--dev', '/dev')
VERIFICATION_ENVIRONMENT_OPTIONS = (
    '--setenv', 'HOME', '/tmp',
    '--setenv', 'PATH', '/usr/local/bin:/usr/bin:/bin',
    '--setenv', 'PYTHONSAFEPATH', '1',
    '--setenv', 'PYTHONDONTWRITEBYTECODE', '1',
    '--setenv', 'PYTHONUNBUFFERED', '1',
)


def hash_hermes_verification_controls(worker_workspace_path: Path) -> dict[str, str]:
    """에이전트가 공용 회귀 실행기를 바꾸면 독립 검증으로 취급하지 않는다."""
    worker_control_hashes = {}
    for worker_control_name in VERIFICATION_CONTROL_SCRIPTS:
        worker_control_path = worker_workspace_path
        for worker_path_part in Path(worker_control_name).parts:
            worker_control_path = worker_control_path / worker_path_part
            if worker_control_path.is_symlink():
                raise ValueError('독립 검증 실행기 경로에 심볼릭 링크가 있습니다.')
        with worker_control_path.open('rb') as worker_control_stream:
            worker_control_hashes[worker_control_name] = hashlib.file_digest(
                worker_control_stream, VERIFICATION_HASH_ALGORITHM,
            ).hexdigest()
    return worker_control_hashes


def _build_verification_command(
    worker_workspace_path: Path,
    worker_project_environment: Path,
    worker_module_names: list[str],
    *,
    multi_workspace: bool,
    direct_repositories: list[tuple[str, Path]] | None,
) -> list[str]:
    """검증 작업 디렉터리와 Python 환경을 정한다. 실제 저장소를 덮어 마운트한 뒤에는 환경을 다시 연결한다."""
    verification_working_directory = SANDBOX_WORKFLOW_PATH if multi_workspace else SANDBOX_WORKSPACE_PATH
    project_environment_mount = [
        SANDBOX_READONLY_BIND, str(worker_project_environment),
        f'{verification_working_directory}/{SANDBOX_ENVIRONMENT_DIRECTORY}',
    ]
    verification_command_arguments = [
        *SANDBOX_BASE_OPTIONS,
        SANDBOX_WRITABLE_BIND, str(worker_workspace_path), SANDBOX_WORKSPACE_PATH,
        SANDBOX_READONLY_BIND, str(worker_workspace_path / SANDBOX_GIT_DIRECTORY),
        f'{SANDBOX_WORKSPACE_PATH}/{SANDBOX_GIT_DIRECTORY}',
        SANDBOX_READONLY_BIND, str(worker_project_environment), SANDBOX_ENVIRONMENT_PATH,
        *SANDBOX_DEVICE_MOUNTS,
    ]
    if direct_repositories is not None:
        verification_command_arguments.extend(direct_mounts(direct_repositories, worker_workspace_path, multi_workspace))
        verification_command_arguments.extend(project_environment_mount)
    verification_command_arguments.extend([
        VERIFICATION_DIRECTORY_OPTION, verification_working_directory, *VERIFICATION_ENVIRONMENT_OPTIONS,
    ])
    if multi_workspace:
        verification_command_arguments.extend(project_environment_mount)
    verification_command_arguments.extend([
        SANDBOX_COMMAND_SEPARATOR, VERIFICATION_PYTHON_PATH, VERIFICATION_AUDIT_SCRIPT,
    ])
    for worker_module_name in worker_module_names:
        verification_command_arguments.extend([VERIFICATION_MODULE_OPTION, worker_module_name])
    return verification_command_arguments


VERIFICATION_MODULES_KEY = 'modules'
VERIFICATION_EXIT_CODE_KEY = 'exit_code'
VERIFICATION_REASON_KEY = 'reason'
VERIFICATION_NOT_REQUESTED = 'not_requested'
VERIFICATION_CONTROL_CHANGE_REASON = '공용 회귀 실행기가 변경됐습니다.'
VERIFICATION_CONTROL_CHANGE_LOG = '공용 회귀 실행기가 변경되어 독립 검증을 실행하지 않았습니다.\n'
WORKER_BASELINE_COMMIT_KEY = 'baseline_commit'


def _initial_verification_record(worker_module_names: list[str]) -> dict:
    """작업이 중단돼도 검증 요청이 없었던 경우와 검증을 시작하지 못한 경우를 구분한다."""
    return {
        VERIFICATION_STATUS_KEY: VERIFICATION_NOT_RUN if worker_module_names else VERIFICATION_NOT_REQUESTED,
        VERIFICATION_MODULES_KEY: worker_module_names,
        VERIFICATION_EXIT_CODE_KEY: None,
    }


def _verification_controls_match(verification_root_path: Path, original_control_hashes: dict[str, str]) -> bool:
    """실행기를 다시 읽지 못해도 동일성을 확인할 수 없으므로 검증을 차단한다."""
    try:
        current_control_hashes = hash_hermes_verification_controls(verification_root_path)
    except (OSError, ValueError):
        return False
    return current_control_hashes == original_control_hashes


def _require_unchanged_verification_controls(
    verification_root_path: Path,
    original_control_hashes: dict[str, str],
    worker_job_directory: Path,
    worker_verification_record: dict,
) -> None:
    """로그 쓰기가 실패해도 호출자의 finally에서 차단 사유를 저장할 수 있도록 기존 결과를 먼저 갱신한다."""
    if _verification_controls_match(verification_root_path, original_control_hashes):
        return

    worker_verification_record.update({
        VERIFICATION_STATUS_KEY: VERIFICATION_FAILED_STATE,
        VERIFICATION_REASON_KEY: VERIFICATION_CONTROL_CHANGE_REASON,
    })
    verification_log_path = worker_job_directory / VERIFICATION_LOG_FILENAME
    verification_log_path.write_text(VERIFICATION_CONTROL_CHANGE_LOG, encoding='utf-8')
    raise RuntimeError('공용 회귀 실행기가 변경되어 독립 검증을 실행할 수 없습니다.')


def execute_hermes_independent_verification(
    worker_job_directory: Path,
    worker_workspace_path: Path,
    worker_project_environment: Path,
    worker_module_names: list[str],
    *,
    multi_workspace: bool = False,
    direct_repositories: list[tuple[str, Path]] | None = None,
) -> dict:
    """등록된 회귀 모듈만 외부망과 GPU 없이 실행한다. 시간 초과 시 로그를 남기고 종료 코드 없이 반환한다."""
    worker_module_names = validate_hermes_verification_modules(worker_module_names)
    worker_verification_arguments = _build_verification_command(
        worker_workspace_path, worker_project_environment, worker_module_names,
        multi_workspace=multi_workspace, direct_repositories=direct_repositories,
    )
    verification_log_path = worker_job_directory / VERIFICATION_LOG_FILENAME
    with verification_log_path.open('w', encoding='utf-8') as worker_verification_stream:
        try:
            worker_verification_result = subprocess.run(
                worker_verification_arguments,
                stdout=worker_verification_stream,
                stderr=subprocess.STDOUT,
                env=build_hermes_sandbox_environment(),
                timeout=VERIFICATION_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            worker_verification_stream.write('\n독립 검증 시간 초과\n')
            return {
                VERIFICATION_STATUS_KEY: VERIFICATION_TIMED_OUT,
                VERIFICATION_MODULES_KEY: worker_module_names,
                VERIFICATION_EXIT_CODE_KEY: None,
            }
    return {
        VERIFICATION_STATUS_KEY: VERIFICATION_PASSED_STATE if worker_verification_result.returncode == 0 else VERIFICATION_FAILED_STATE,
        VERIFICATION_MODULES_KEY: worker_module_names,
        VERIFICATION_EXIT_CODE_KEY: worker_verification_result.returncode,
    }


TASK_GUIDES_DIRECTORY = 'task-guides'
TASK_GUIDANCE_FILENAME = 'task-guidance.txt'
TASK_GUIDE_EXTENSION = '.txt'
SANDBOX_TASK_GUIDES = f'{SANDBOX_CONTROL_DIRECTORY}/{TASK_GUIDES_DIRECTORY}'
WORKFLOW_GUIDE_DIRECTORIES = ('generators', 'workflow', 'baseline', 'gui')
WORKFLOW_SKILL_FILENAME = 'SKILL.md'
WORKFLOW_INTRODUCTION_FILENAME = 'workflow-introduction.md'
WORKER_WORKSPACE_DIRECTORY = 'workspace'
WORKER_BASELINE_FILENAME = 'baseline.json'
PROJECT_PYTHON_EXECUTABLE = 'bin/python'


def _qualify_workflow_paths(task_guidance_text: str) -> str:
    """다중 저장소에서 관리 도구 경로만 workflow 저장소 아래로 옮긴다. 사용자 원문에는 적용하지 않는다."""
    for workflow_directory_name in WORKFLOW_GUIDE_DIRECTORIES:
        task_guidance_text = task_guidance_text.replace(
            f'{SANDBOX_WORKSPACE_PATH}/{workflow_directory_name}/',
            f'{SANDBOX_WORKSPACE_PATH}/{WORKFLOW_REPOSITORY_NAME}/{workflow_directory_name}/',
        )
    return task_guidance_text


def _write_task_guides(
    worker_job_directory: Path,
    worker_prompt_text: str,
    task_guide_catalog: dict[str, tuple[str, str]],
    multi_workspace: bool,
) -> list[str]:
    """모든 지침을 저장하되 현재 요청과 일치하는 지침 경로만 등록 순서대로 반환한다."""
    task_guide_directory = worker_job_directory / TASK_GUIDES_DIRECTORY
    task_guide_directory.mkdir()
    selected_guide_paths = []
    for task_guide_name, (prompt_match_pattern, task_guide_content) in task_guide_catalog.items():
        if multi_workspace:
            task_guide_content = _qualify_workflow_paths(task_guide_content)
        task_guide_filename = task_guide_name + TASK_GUIDE_EXTENSION
        (task_guide_directory / task_guide_filename).write_text(task_guide_content.strip(), encoding='utf-8')
        if re.search(prompt_match_pattern, worker_prompt_text, re.IGNORECASE):
            selected_guide_paths.append(f'{SANDBOX_TASK_GUIDES}/{task_guide_filename}')
    return selected_guide_paths


def _prepare_worker_query(
    worker_job_directory: Path,
    source_workspace_path: Path,
    worker_request_record: dict,
    *,
    multi_workspace: bool,
    openai_mode: bool,
) -> None:
    """외부 모델에는 원문만 전달하고 격리 마운트에 필요한 빈 지침 폴더를 만든다."""
    if openai_mode:
        (worker_job_directory / TASK_GUIDES_DIRECTORY).mkdir()
        worker_query_path = worker_job_directory / WORKER_QUERY_FILENAME
        worker_query_path.write_text(worker_request_record[WORKER_PROMPT_KEY], encoding='utf-8')
        return
    prepare_task_guidance(worker_job_directory, source_workspace_path, worker_request_record, multi_workspace=multi_workspace)


def _resolve_project_environment(workflow_root_path: Path) -> Path:
    project_environment_path = workflow_root_path / SANDBOX_ENVIRONMENT_DIRECTORY
    if project_environment_path.is_symlink() or not (project_environment_path / PROJECT_PYTHON_EXECUTABLE).is_file():
        raise ValueError('관리도구의 읽기 전용 Python 환경을 찾을 수 없습니다.')
    return project_environment_path


WORKSPACE_GIT_GUIDANCE = (
    '\n실제 저장소 상태·원격 이름은 /runtime/.venv/bin/python /control/git-workspace.py status 로 조회합니다. '
    '사용자가 저장소와 파일을 명시해 커밋을 요청하면 스킬의 JSON 인자로 execute를 호출합니다. 내부 /workspace/.git은 실제 Git 이력이 아닙니다.'
)
DOCUMENT_ACTION_GUIDANCE = (
    '\n현재 사용자 메시지의 문서 작업은 /runtime/.venv/bin/python /control/writer-edit.py 를 '
    '인자 없이 호출하세요. 서버가 사용자 메시지의 JSON과 조회 판본 또는 제안 해시를 확인합니다. '
    '반환된 제안 식별자와 해시 또는 적용 결과를 보고하세요.'
)
WRITER_SUBMISSION_GUIDANCE = (
    '\n[작가 문서 수정 접수] 현재 사용자 요청이 두 줄의 직접 접수 형식이면 '
    '/runtime/.venv/bin/python /control/writer-edit.py 를 인자 없이 호출하세요. '
    '서버가 실제 사용자 지시와 단일 경로를 검증하며 접수 직후 작업 ID를 보고하고 답변을 종료하세요. '
    '접수는 생성 완료나 원본 적용이 아니며, 격리 환경에서 원문을 찾거나 결과를 기다리지 마세요.'
)
QUESTION_FORM_GUIDANCE = (
    '\n사용자의 선택이나 추가 정보가 실제로 필요하면 답변에 질문을 설명하고, 마지막에 공통 질문 폼을 추가할 수 있습니다. '
    '형식은 별도 줄 HERMES_QUESTION_FORM, 다음 줄 JSON 객체 '
    '{"questions":[{"title":"질문","options":["선택지 1","선택지 2"]}]}, 마지막 줄 END_HERMES_QUESTION_FORM입니다. '
    '질문은 1~3개, 질문마다 선택지는 2~5개이며 각각 한 줄 300자 이내입니다. 직접 입력은 화면에서 자동 제공하므로 선택지에 넣지 마세요. '
    '특정 MiniMax 저장 폼에 대한 질문이면 실제 조회한 폼 ID와 버전으로 JSON에 "target":{"type":"minimax-form","form_id":"확인한 ID","revision":1}을 추가하세요. 숫자 1은 예시이며 조회값을 사용하세요. '
    '선택지만으로 접수·승인 또는 다른 작업을 실행했다고 주장하지 마세요. 승인 질문은 확인된 대상과 버전을 질문에 명시하고 실행 직전에 다시 확인하세요. '
    '질문 폼의 사용자 답변에 대상 폼 ID·버전과 단독 "승인"이 있으면 해당 버전의 생성 접수 승인으로 해석합니다. 공용 GPU 대기열이 메모리와 예약을 확인하므로 별도 GPU 양도 동의를 묻지 마세요. '
    '접수와 생성 완료는 다른 상태입니다. 실제 진행 상태를 구분해 알리세요. '
    '거절과 직접 입력은 그 내용대로 처리하며 승인으로 추정하지 않습니다. '
    '생성 제안 블록과 함께 제공할 때는 질문 폼을 먼저 쓰고 기존 제안 블록을 답변 맨 끝에 둡니다.'
)
WRITER_SUBMISSION_PREFIXES = ('헤르메스 문서 수정: ', '작가 AI 직접 접수: ')
GENERATOR_SERVICES_KEY = 'services'
GENERATOR_OBSERVATION_TIME_KEY = 'observed_at'
GENERATOR_STATE_KEY = 'state'
UNKNOWN_GENERATOR_STATE = 'unknown'
MISSING_GENERATOR_OBSERVATION = '\n[생성기 파일 상태] 최신 관측이 없어 사용 가능 여부를 확인할 수 없습니다.'
UNREADABLE_GENERATOR_OBSERVATION = '\n[생성기 파일 상태] 우선순위 또는 관측을 읽을 수 없어 사용 가능 여부를 확인할 수 없습니다.'


def _document_request_guidance(worker_prompt_text: str) -> str:
    """첫 줄에서 작업 유형만 구분한다. 실제 접수 형식과 권한은 문서 작업 도구가 검증한다."""
    from workflow.domains.hermes_agent.writer_direct_bridge import DOCUMENT_ACTION_HEADERS

    if worker_prompt_text.partition('\n')[0] in DOCUMENT_ACTION_HEADERS:
        return DOCUMENT_ACTION_GUIDANCE
    if worker_prompt_text.startswith(WRITER_SUBMISSION_PREFIXES):
        return WRITER_SUBMISSION_GUIDANCE
    return ''


def _generator_availability_guidance() -> str:
    """관측 내용과 우선순위를 읽지 못해도 작업은 계속하며 사용 가능 여부는 미확인으로 안내한다."""
    from workflow.common.generator_availability import read_fresh_availability, read_priorities

    try:
        generator_status_snapshot = read_fresh_availability()
        generator_priority_record = read_priorities()
        if generator_status_snapshot is None:
            return MISSING_GENERATOR_OBSERVATION
        generator_service_states = {
            generator_service_name: generator_service_record.get(GENERATOR_STATE_KEY, UNKNOWN_GENERATOR_STATE)
            for generator_service_name, generator_service_record in generator_status_snapshot[GENERATOR_SERVICES_KEY].items()
            if isinstance(generator_service_record, dict)
        }
        return (
            '\n[생성기 파일 상태 관측] 시각 ' + generator_status_snapshot[GENERATOR_OBSERVATION_TIME_KEY]
            + ' · ' + json.dumps(generator_service_states, ensure_ascii=False)
            + '\n[생성기 우선순위] ' + json.dumps(generator_priority_record, ensure_ascii=False)
            + '\n관측은 파일 존재·크기 기준이며 해시 검증이나 GPU 실행 성공이 아닙니다. 사용자가 지정한 생성기를 우선하며 확인되지 않은 상태는 사용 가능으로 단정하지 마세요.'
        )
    except (OSError, ValueError, TypeError, KeyError):
        return UNREADABLE_GENERATOR_OBSERVATION


def prepare_task_guidance(worker_job_directory, worker_workspace_path, worker_request_record, *, multi_workspace=False):
    """작업별 지침을 저장하고 현재 요청에 필요한 경로만 질문에 첨부한다."""
    task_guide_catalog = build_task_guide_catalog(worker_request_record, writer_session_for_request(worker_request_record))
    worker_prompt_text = worker_request_record[WORKER_PROMPT_KEY]
    selected_guide_paths = _write_task_guides(worker_job_directory, worker_prompt_text, task_guide_catalog, multi_workspace)
    workflow_source_root = worker_workspace_path / WORKFLOW_REPOSITORY_NAME if multi_workspace else worker_workspace_path
    sandbox_workflow_root = Path(SANDBOX_WORKSPACE_PATH)
    if multi_workspace:
        sandbox_workflow_root /= WORKFLOW_REPOSITORY_NAME
    selected_skill_names = select_workflow_skills(worker_prompt_text, worker_request_record.get(WORKER_CONTEXT_KEY), workflow_source_root)
    sandbox_skill_root = sandbox_workflow_root / SKILL_ROOT
    selected_guide_paths.extend(
        str(sandbox_skill_root / workflow_skill_name / WORKFLOW_SKILL_FILENAME) for workflow_skill_name in selected_skill_names
    )
    task_guidance_sections = [
        f'작업 전 /workspace/AGENTS.md의 해당 규칙과 {sandbox_skill_root / WORKFLOW_INTRODUCTION_FILENAME}'
        '를 확인하세요. 생성기는 직접 실행하지 말고 요청에 해당하는 제안·접수 절차를 따르세요. '
        f'작업별 지침은 {SANDBOX_TASK_GUIDES}/에서 읽을 수 있습니다.',
        WORKSPACE_GIT_GUIDANCE,
        _document_request_guidance(worker_prompt_text),
        _generator_availability_guidance(),
        QUESTION_FORM_GUIDANCE,
    ]
    if selected_guide_paths:
        task_guidance_sections.append('\n현재 요청에 관련된 지침을 필요한 단계에서 읽으세요.\n' + '\n'.join(selected_guide_paths))
    task_guidance_text = ''.join(task_guidance_sections)
    if multi_workspace:
        task_guidance_text += '\n각 저장소에서 작업하기 전에 해당 저장소의 AGENTS.md를 읽으세요.'
        task_guidance_text = _qualify_workflow_paths(task_guidance_text)

    (worker_job_directory / TASK_GUIDANCE_FILENAME).write_text(task_guidance_text, encoding='utf-8')
    worker_query_text = f'[자동 첨부 작업 지침]\n{task_guidance_text}\n\n[사용자 원문]\n{worker_prompt_text}'
    (worker_job_directory / WORKER_QUERY_FILENAME).write_text(worker_query_text, encoding='utf-8')


WORKER_REQUEST_FILENAME = 'request.json'
WORKER_REPORT_SESSION_KEY = 'report_session_id'
RESIDENT_REQUEST_MAXIMUM_BYTES = 1024 * 1024
RESIDENT_MODEL_STATE_KEY = 'state'
RESIDENT_MODEL_READY_STATE = 'ready'
RESIDENT_MODEL_WAITING_STATES = ('queued', 'running')
RESIDENT_MODEL_POLL_SECONDS = 2
WORKER_PROMPT_KEY = 'prompt'
WORKER_CONTEXT_KEY = 'context'
WORKER_CONTEXT_SESSION_KEY = 'session_id'
WORKER_VERIFICATION_MODULES_KEY = 'verification_modules'
KIMODO_PROMPT_KEYWORD = 'kimodo'
KIMODO_EXAMPLE_KEYWORD = '예제'
REGISTERED_KIMODO_SOURCE = 'registered-kimodo-example'
WORKER_RESULT_EVENT = 'result'


def _resolve_registered_example(worker_request_record: dict, worker_verification_modules: list[str]) -> str | None:
    """검증이나 대화 정리가 필요한 작업은 모델 실행 경로에 남긴다. 예제 응답은 생성 작업을 접수하지 않는다."""
    if worker_verification_modules or (worker_request_record.get(WORKER_CONTEXT_KEY) or {}).get(CONTEXT_ONLY_KEY):
        return None
    worker_prompt_text = worker_request_record.get(WORKER_PROMPT_KEY)
    if not isinstance(worker_prompt_text, str):
        return None
    if KIMODO_PROMPT_KEYWORD not in worker_prompt_text.casefold() or KIMODO_EXAMPLE_KEYWORD not in worker_prompt_text:
        return None

    from generators.kimodo.form_inputs import load_kimodo_examples
    from workflow.domains.hermes_agent.kimodo_example_request import kimodo_example_response, resolve_kimodo_example_request

    registered_example_record = resolve_kimodo_example_request(worker_prompt_text, load_kimodo_examples())
    if not registered_example_record:
        return None
    return kimodo_example_response(registered_example_record)


def _save_registered_example(worker_job_directory: Path, example_response_text: str) -> None:
    """독립 검증이 없는 예제 응답을 기록한다. 결과 파일 저장이 실패하면 앞서 쓴 이벤트는 남는다."""
    worker_result_event = {
        WORKER_EVENT_TYPE_KEY: WORKER_RESULT_EVENT,
        'text': example_response_text,
        'source': REGISTERED_KIMODO_SOURCE,
    }
    worker_event_path = worker_job_directory / WORKER_EVENTS_FILENAME
    worker_event_path.write_text(json.dumps(worker_result_event, ensure_ascii=False) + '\n', encoding='utf-8')
    write_record_atomically(worker_job_directory / WORKER_RESULT_FILENAME, {
        'agent_exit_code': 0,
        'source': REGISTERED_KIMODO_SOURCE,
        'verification': _initial_verification_record([]),
        'partial': False,
    })


def _validate_worker_model_route(worker_request_record: dict, *, uses_resident_model: bool, openai_mode: bool) -> str:
    """저장된 모델과 실행 경로가 일치하는지 로컬 모델 파일을 읽기 전에 확인한다."""
    worker_model_profile = saved_model_profile(worker_request_record)
    if uses_resident_model and worker_model_profile not in (COMPLEX_MODEL, *OPENAI_MODELS):
        raise ValueError('상주 모델 대화에는 Qwen 3.8 요청만 허용합니다.')
    if openai_mode and (worker_request_record.get(WORKER_CONTEXT_KEY) or {}).get(CONTEXT_ONLY_KEY):
        raise ValueError('대화 정리는 로컬 Qwen으로만 실행할 수 있습니다.')
    if (worker_model_profile in OPENAI_MODELS) != openai_mode:
        raise ValueError('모델과 실행 경로가 일치하지 않습니다.')
    if worker_model_profile == LEGACY_MODEL:
        raise ValueError('폐기된 모델의 기존 작업은 실행할 수 없습니다. 새 Qwen 3.8 요청을 접수하세요.')
    return worker_model_profile


MODEL_PROXY_SOCKET_NAME = 'model-proxy.sock'
MODEL_OBSERVATION_FILENAME = 'model-observation.json'
WORKER_MODEL_PROFILE_KEY = 'model_profile'
WORKFLOW_ENVIRONMENT_FILENAME = '.env'
WORKER_CONTROL_SOCKET_BACKLOG = 4
MANAGEMENT_STATUS_SOCKET_NAME = 'management-status.sock'
MINIMAX_FORM_SOCKET_NAME = 'minimax-form.sock'
WRITER_EDIT_SOCKET_NAME = 'writer-edit.sock'
GIT_WORKSPACE_SOCKET_NAME = 'git-workspace.sock'
SANDBOX_DIRECTORY_OPTION = '--dir'
SANDBOX_CLIENT_PATH = '/control/client.py'
SANDBOX_RUNTIME_PYTHON = '/runtime/.venv/bin/python'
SANDBOX_OBSERVER_PATH = '/control/management-status.py'
SANDBOX_FORM_PATH = '/control/minimax-form.py'
SANDBOX_WRITER_PATH = '/control/writer-edit.py'
SANDBOX_GIT_PATH = '/control/git-workspace.py'
SOL_RESPONSES_MODEL = 'gpt-6.2-sol'
SOL_RESPONSES_OPTION = '--sol-responses'
OPERATIONAL_MODE_OPTION = '--operational'


def _worker_repository_mounts(
    source_workspace_path: Path,
    worker_workspace_path: Path,
    worker_project_environment: Path,
    worker_repositories: list[tuple[str, Path]],
    multi_workspace: bool,
) -> list[str]:
    """저장소를 연결한 뒤 가려진 Python 환경을 읽기 전용으로 다시 연결한다."""
    repository_mount_arguments = direct_mounts(worker_repositories, worker_workspace_path, multi_workspace)
    if multi_workspace:
        workspace_rules_path = source_workspace_path / WORKSPACE_RULES_FILENAME
        if workspace_rules_path.is_symlink() or not workspace_rules_path.is_file():
            raise ValueError('작업 공간 지침을 확인할 수 없습니다.')
        (worker_workspace_path / WORKSPACE_RULES_FILENAME).touch()
        repository_mount_arguments.extend([
            SANDBOX_READONLY_BIND, str(workspace_rules_path), f'{SANDBOX_WORKSPACE_PATH}/{WORKSPACE_RULES_FILENAME}',
        ])
        environment_mount_target = SANDBOX_WORKFLOW_ENVIRONMENT
    else:
        environment_mount_target = SANDBOX_ENVIRONMENT_PATH
    return [*repository_mount_arguments, SANDBOX_READONLY_BIND, str(worker_project_environment), environment_mount_target]


def _worker_client_options(
    worker_request_record: dict, worker_model_profile: str, worker_verification_modules: list[str], *, openai_mode: bool,
) -> list[str]:
    worker_client_options = []
    if openai_mode:
        worker_client_options.append(OPENAI_SANDBOX_OPTION)
        if OPENAI_MODELS[worker_model_profile] == SOL_RESPONSES_MODEL:
            worker_client_options.append(SOL_RESPONSES_OPTION)
    if not worker_verification_modules:
        worker_context_record = worker_request_record.get(WORKER_CONTEXT_KEY) or {}
        if worker_context_record.get(CONTEXT_MODE_KEY) != CODING_CONTEXT_MODE:
            worker_client_options.append(OPERATIONAL_MODE_OPTION)
    return worker_client_options


def _build_worker_sandbox_command(
    worker_job_directory: Path,
    worker_workspace_path: Path,
    worker_project_environment: Path,
    control_script_directory: Path,
    runtime_mount_arguments: list[str],
    repository_mount_arguments: list[str],
    worker_client_options: list[str],
    *,
    multi_workspace: bool,
) -> list[str]:
    """문맥 준비와 본 작업의 공통 명령이다. 실시간 지시용 연결은 본 작업 직전에만 추가한다."""
    sandbox_command_arguments = [
        *SANDBOX_BASE_OPTIONS,
        SANDBOX_DIRECTORY_OPTION, SANDBOX_CONTROL_DIRECTORY,
        *runtime_mount_arguments,
        SANDBOX_WRITABLE_BIND, str(worker_workspace_path), SANDBOX_WORKSPACE_PATH,
        SANDBOX_READONLY_BIND, str(worker_workspace_path / SANDBOX_GIT_DIRECTORY),
        f'{SANDBOX_WORKSPACE_PATH}/{SANDBOX_GIT_DIRECTORY}',
        SANDBOX_READONLY_BIND, str(worker_project_environment), SANDBOX_ENVIRONMENT_PATH,
        SANDBOX_READONLY_BIND, str(worker_job_directory / MODEL_PROXY_SOCKET_NAME), f'{SANDBOX_CONTROL_DIRECTORY}/{MODEL_PROXY_SOCKET_NAME}',
        SANDBOX_READONLY_BIND, str(worker_job_directory / MANAGEMENT_STATUS_SOCKET_NAME), f'{SANDBOX_CONTROL_DIRECTORY}/{MANAGEMENT_STATUS_SOCKET_NAME}',
        SANDBOX_READONLY_BIND, str(control_script_directory / HERMES_OBSERVER_CLIENT.name), SANDBOX_OBSERVER_PATH,
        SANDBOX_READONLY_BIND, str(worker_job_directory / WORKER_QUERY_FILENAME), f'{SANDBOX_CONTROL_DIRECTORY}/{WORKER_QUERY_FILENAME}',
        SANDBOX_READONLY_BIND, str(control_script_directory / HERMES_SANDBOX_CLIENT.name), SANDBOX_CLIENT_PATH,
        *SANDBOX_DEVICE_MOUNTS,
    ]
    if multi_workspace:
        sandbox_command_arguments.extend([
            SANDBOX_READONLY_BIND, str(worker_project_environment), SANDBOX_WORKFLOW_ENVIRONMENT,
        ])
    sandbox_command_arguments.extend([
        *repository_mount_arguments,
        SANDBOX_READONLY_BIND, str(worker_job_directory / TASK_GUIDES_DIRECTORY), SANDBOX_TASK_GUIDES,
        SANDBOX_READONLY_BIND, str(worker_job_directory / MINIMAX_FORM_SOCKET_NAME), f'{SANDBOX_CONTROL_DIRECTORY}/{MINIMAX_FORM_SOCKET_NAME}',
        SANDBOX_READONLY_BIND, str(control_script_directory / HERMES_FORM_CLIENT.name), SANDBOX_FORM_PATH,
        SANDBOX_READONLY_BIND, str(worker_job_directory / WRITER_EDIT_SOCKET_NAME), f'{SANDBOX_CONTROL_DIRECTORY}/{WRITER_EDIT_SOCKET_NAME}',
        SANDBOX_READONLY_BIND, str(control_script_directory / HERMES_WRITER_DIRECT_CLIENT.name), SANDBOX_WRITER_PATH,
        SANDBOX_READONLY_BIND, str(worker_job_directory / GIT_WORKSPACE_SOCKET_NAME), f'{SANDBOX_CONTROL_DIRECTORY}/{GIT_WORKSPACE_SOCKET_NAME}',
        SANDBOX_READONLY_BIND, str(control_script_directory / HERMES_GIT_WORKSPACE_CLIENT.name), SANDBOX_GIT_PATH,
        SANDBOX_COMMAND_SEPARATOR, SANDBOX_RUNTIME_PYTHON, SANDBOX_CLIENT_PATH, *worker_client_options,
    ])
    return sandbox_command_arguments


LIVE_CONTROL_DIRECTORY = 'live-control'
LIVE_CONTROL_MOUNT = '/control/live'
LIVE_LAUNCHER_MOUNT = '/control/live_instruction_launcher.py'
LIVE_RUNTIME_MOUNT = '/control/live_instruction_runtime.py'
LIVE_SITE_CUSTOMIZATION_MOUNT = '/control/sitecustomize.py'
LIVE_WORKER_ADAPTER_MOUNT = '/control/live_instruction_worker_adapter.py'
CONTEXT_CLEANUP_COMPLETED = '대화 정리 완료'
CONTEXT_CLEANUP_UNNECESSARY = '정리할 대화가 없습니다.'


def _build_live_worker_command(
    worker_sandbox_arguments: list[str],
    control_script_directory: Path,
    live_control_directory: Path,
) -> list[str]:
    """문맥 준비용 명령은 보존하고 본 작업에만 실시간 지시 폴더와 고정된 스크립트를 연결한다."""
    sandbox_command_boundary = worker_sandbox_arguments.index(SANDBOX_COMMAND_SEPARATOR)
    return [
        *worker_sandbox_arguments[:sandbox_command_boundary],
        SANDBOX_WRITABLE_BIND, str(live_control_directory), LIVE_CONTROL_MOUNT,
        SANDBOX_READONLY_BIND, str(control_script_directory / HERMES_LIVE_LAUNCHER.name), LIVE_LAUNCHER_MOUNT,
        SANDBOX_READONLY_BIND, str(control_script_directory / HERMES_LIVE_RUNTIME.name), LIVE_RUNTIME_MOUNT,
        SANDBOX_READONLY_BIND, str(control_script_directory / HERMES_LIVE_SITECUSTOMIZE.name), LIVE_SITE_CUSTOMIZATION_MOUNT,
        SANDBOX_READONLY_BIND, str(control_script_directory / HERMES_LIVE_WORKER_ADAPTER.name), LIVE_WORKER_ADAPTER_MOUNT,
        *worker_sandbox_arguments[sandbox_command_boundary:],
    ]


def _run_live_worker(
    worker_job_directory: Path,
    worker_sandbox_arguments: list[str],
    control_script_directory: Path,
    worker_event_stream,
) -> int:
    """진행 감시가 중단되면 작업 프로세스를 종료하고 예외를 전달한다. 기록된 이벤트는 보존한다."""
    live_control_directory = worker_job_directory / LIVE_CONTROL_DIRECTORY
    live_control_directory.mkdir(mode=0o700)
    live_worker_command = _build_live_worker_command(
        worker_sandbox_arguments, control_script_directory, live_control_directory,
    )
    worker_sandbox_process = subprocess.Popen(
        live_worker_command, stdout=worker_event_stream, env=build_hermes_sandbox_environment(),
    )
    try:
        worker_progress_watch = ProgressWatch(
            worker_job_directory / WORKER_SERVER_LOG, worker_job_directory / WORKER_EVENTS_FILENAME,
        )
        return wait_for_progress(worker_sandbox_process, worker_progress_watch)
    except BaseException:
        _stop_sandbox_process(worker_sandbox_process)
        raise


def _run_worker_session(
    worker_job_directory: Path,
    worker_request_record: dict,
    worker_sandbox_arguments: list[str],
    control_script_directory: Path,
    *,
    openai_mode: bool,
) -> int:
    """외부 API에는 로컬 대화 이력을 전달하지 않는다. 대화 정리 전용 요청은 결과 이벤트만 남기고 종료한다."""
    worker_event_path = worker_job_directory / WORKER_EVENTS_FILENAME
    with worker_event_path.open('w', encoding='utf-8') as worker_event_stream:
        worker_context_record = None if openai_mode else worker_request_record.get(WORKER_CONTEXT_KEY)
        if worker_context_record is not None:
            prepared_context_state = prepare_worker_context(
                worker_job_directory, worker_context_record, worker_sandbox_arguments, worker_event_stream,
            )
            if worker_context_record[CONTEXT_ONLY_KEY]:
                context_result_event = {
                    WORKER_EVENT_TYPE_KEY: WORKER_RESULT_EVENT,
                    'text': CONTEXT_CLEANUP_COMPLETED if prepared_context_state == COMPRESSED_CONTEXT_STATE
                    else CONTEXT_CLEANUP_UNNECESSARY,
                }
                worker_event_stream.write(json.dumps(context_result_event, ensure_ascii=False) + '\n')
                return 0
        return _run_live_worker(
            worker_job_directory, worker_sandbox_arguments, control_script_directory, worker_event_stream,
        )


def _start_worker_model_proxy(
    worker_listen_socket: socket.socket,
    worker_job_directory: Path,
    worker_model_profile: str,
    *,
    resident_directory: Path | None,
    worker_server_port: int | None,
) -> None:
    """작업 디렉터리로 이동한 뒤 검증된 모델 경로를 연결한다. 실패 시 호출자가 소켓을 닫는다."""
    worker_listen_socket.bind(MODEL_PROXY_SOCKET_NAME)
    worker_listen_socket.listen()
    if worker_model_profile not in OPENAI_MODELS and resident_directory is None:
        if worker_server_port is None:
            raise ValueError('로컬 모델 서버 포트가 필요합니다.')
        threading.Thread(
            target=serve_worker_model_proxy, args=(worker_listen_socket, worker_server_port), daemon=True,
        ).start()
        return

    from workflow.domains.hermes_agent.resident_client import ModelRequestObservation, serve_resident_model_proxy

    model_request_observation = ModelRequestObservation(worker_job_directory / MODEL_OBSERVATION_FILENAME)
    if worker_model_profile in OPENAI_MODELS:
        from workflow.domains.hermes_agent.openai_bridge import chat_key_path, read_api_key, serve_chat_proxy

        chat_api_key_path = chat_key_path(WORKFLOW_ROOT_DIRECTORY)
        read_api_key(chat_api_key_path)
        threading.Thread(
            target=serve_chat_proxy,
            args=(worker_listen_socket, None, chat_api_key_path, model_request_observation, OPENAI_MODELS[worker_model_profile]),
            daemon=True,
        ).start()
    else:
        threading.Thread(
            target=serve_resident_model_proxy,
            args=(worker_listen_socket, resident_directory, model_request_observation),
            daemon=True,
        ).start()


def _build_worker_image_context(
    worker_job_directory: Path, source_workspace_path: Path, worker_request_record: dict,
) -> tuple[Path, Path, Path, str] | None:
    """원본 요청이 이미지 작업을 허용할 때만 관찰자에 환경 파일과 작업 공간 경로를 전달한다."""
    from workflow.domains.hermes_agent.openai_image import authorizes_image_request

    worker_image_prompt = worker_request_record.get(WORKER_PROMPT_KEY, '')
    requested_model_profile = worker_request_record.get(WORKER_MODEL_PROFILE_KEY)
    if not authorizes_image_request(worker_image_prompt, requested_model_profile):
        return None
    workflow_environment_path = WORKFLOW_ROOT_DIRECTORY / WORKFLOW_ENVIRONMENT_FILENAME
    return worker_job_directory, workflow_environment_path, source_workspace_path, worker_image_prompt


def _start_worker_management_observer(
    worker_observer_socket: socket.socket,
    worker_job_directory: Path,
    source_workspace_path: Path,
    worker_request_record: dict,
) -> None:
    """이미지 작업이 허용되지 않아도 관리 상태 조회는 계속 제공한다."""
    worker_observer_socket.bind(MANAGEMENT_STATUS_SOCKET_NAME)
    worker_observer_socket.listen(WORKER_CONTROL_SOCKET_BACKLOG)
    worker_image_context = _build_worker_image_context(worker_job_directory, source_workspace_path, worker_request_record)
    worker_observer_session = writer_session_for_request(worker_request_record)
    threading.Thread(
        target=serve_hermes_observer_connections,
        args=(worker_observer_socket, worker_observer_session, worker_image_context),
        daemon=True,
    ).start()


def _start_worker_command_bridges(
    worker_form_socket: socket.socket,
    worker_writer_socket: socket.socket,
    worker_job_directory: Path,
    worker_request_record: dict,
    *,
    uses_resident_model: bool,
) -> None:
    """폼은 문맥 세션만 사용하고 작성 도구는 보고 세션을 우선한다. 시작 실패 시 호출자가 두 소켓을 닫는다."""
    from workflow.common.management_environment import DEFAULT_GATEWAY_ADDRESS, validate_gateway_address
    from workflow.common.management_gateway import CLI_GATEWAY_ENVIRONMENT_KEY, execute_management_command
    from workflow.domains.hermes_agent.minimax_form_bridge import serve_form_connections
    from workflow.domains.hermes_agent.writer_direct_bridge import dispatch_session_writer, serve_writer_connections

    worker_gateway_address = validate_gateway_address(
        os.environ.get(CLI_GATEWAY_ENVIRONMENT_KEY, DEFAULT_GATEWAY_ADDRESS)
    )

    def dispatch_worker_command(worker_command_name: str, worker_command_payload: dict):
        return execute_management_command(
            HERMES_SERVICE_NAME, worker_command_name, worker_command_payload, worker_gateway_address,
        )

    worker_request_prompt = worker_request_record.get(WORKER_PROMPT_KEY)
    worker_context_record = worker_request_record.get(WORKER_CONTEXT_KEY) or {}
    form_session_id = worker_context_record.get(WORKER_CONTEXT_SESSION_KEY)
    worker_form_socket.bind(MINIMAX_FORM_SOCKET_NAME)
    worker_form_socket.listen(WORKER_CONTROL_SOCKET_BACKLOG)
    threading.Thread(
        target=serve_form_connections,
        args=(worker_form_socket, form_session_id, worker_request_prompt, dispatch_worker_command),
        daemon=True,
    ).start()

    worker_writer_socket.bind(WRITER_EDIT_SOCKET_NAME)
    worker_writer_socket.listen(WORKER_CONTROL_SOCKET_BACKLOG)
    writer_session_id = writer_session_for_request(worker_request_record, resident=uses_resident_model)
    dispatch_writer_command = partial(dispatch_session_writer, writer_session_id, dispatch_worker_command)
    threading.Thread(
        target=serve_writer_connections,
        args=(worker_writer_socket, worker_request_prompt, worker_job_directory.name, dispatch_writer_command),
        daemon=True,
    ).start()


def _start_worker_git_bridge(
    worker_git_socket: socket.socket,
    worker_job_directory: Path,
    source_workspace_path: Path,
    worker_request_record: dict,
    *,
    uses_multiple_repositories: bool,
) -> None:
    """Git 작업 범위를 판단할 수 있도록 원본 작업 공간과 사용자의 요청 문맥을 함께 전달한다."""
    from workflow.domains.hermes_agent.git_workspace_bridge import serve_git_connections

    worker_git_socket.bind(GIT_WORKSPACE_SOCKET_NAME)
    worker_git_socket.listen(WORKER_CONTROL_SOCKET_BACKLOG)
    worker_request_prompt = worker_request_record.get(WORKER_PROMPT_KEY, '')
    worker_request_context = worker_request_record.get(WORKER_CONTEXT_KEY)
    threading.Thread(
        target=serve_git_connections,
        args=(
            worker_git_socket, source_workspace_path, uses_multiple_repositories,
            worker_request_prompt, worker_job_directory, worker_request_context,
        ),
        daemon=True,
    ).start()


def execute_hermes_gpu_job(worker_job_directory, *, resident_directory=None, openai_mode=False):
    worker_job_directory = Path(worker_job_directory).resolve(strict=True)
    if resident_directory is None and not openai_mode:
        wait_hermes_gpu_reservation(worker_job_directory)
    worker_request_record = json.loads((worker_job_directory / WORKER_REQUEST_FILENAME).read_text())
    control_scripts = snapshot_control_scripts(worker_job_directory)
    worker_verification_modules = validate_hermes_verification_modules(
        worker_request_record.get(WORKER_VERIFICATION_MODULES_KEY, []),
    )
    example_response_text = _resolve_registered_example(worker_request_record, worker_verification_modules)
    if example_response_text is not None:
        _save_registered_example(worker_job_directory, example_response_text)
        return

    worker_model_profile = _validate_worker_model_route(
        worker_request_record, uses_resident_model=resident_directory is not None, openai_mode=openai_mode,
    )
    runtime_library_paths = []
    if not openai_mode:
        verify_hermes_model_integrity()
        runtime_library_paths = verified_model_library_paths()
    runtime_mounts = chat_runtime_mounts()
    worker_workspace_path = worker_job_directory / WORKER_WORKSPACE_DIRECTORY
    source_workspace = resolve_workspace(WORKFLOW_ROOT_DIRECTORY)
    multi_workspace = source_workspace != WORKFLOW_ROOT_DIRECTORY
    worker_baseline_record, worker_repositories = prepare_direct_workspace(source_workspace, worker_workspace_path, multi_workspace)
    worker_project_environment = _resolve_project_environment(WORKFLOW_ROOT_DIRECTORY)
    write_record_atomically(worker_job_directory / WORKER_BASELINE_FILENAME, worker_baseline_record)
    verification_root_path = source_workspace / WORKFLOW_REPOSITORY_NAME if multi_workspace else source_workspace
    worker_control_hashes = hash_hermes_verification_controls(verification_root_path) if worker_verification_modules else {}
    _prepare_worker_query(
        worker_job_directory, source_workspace, worker_request_record,
        multi_workspace=multi_workspace, openai_mode=openai_mode,
    )
    worker_log_path = worker_job_directory / WORKER_SERVER_LOG
    worker_offload_value = None
    worker_agent_exit_code = None
    worker_verification_record = _initial_verification_record(worker_verification_modules)
    with TemporaryDirectory(prefix=MODEL_TEMP_DIRECTORY_PREFIX, dir=worker_job_directory) as model_temp_directory, \
            worker_log_path.open('w', encoding='utf-8') as worker_log_stream:
        worker_server_process = None
        worker_server_port = None
        if resident_directory is None and not openai_mode:
            worker_server_port = select_model_server_port()
            worker_server_process = subprocess.Popen(
                build_model_server_arguments(worker_server_port),
                stdout=worker_log_stream,
                stderr=subprocess.STDOUT,
                env=build_model_server_environment(runtime_library_paths, model_temp_directory),
            )
        try:
            if worker_server_process is not None:
                worker_offload_value = wait_worker_model_ready(worker_server_process, worker_server_port, worker_log_path)
            else:
                worker_offload_value = OPENAI_EXECUTION_LABEL if openai_mode else RESIDENT_EXECUTION_LABEL
            with (
                socket.socket(socket.AF_UNIX) as worker_listen_socket,
                socket.socket(socket.AF_UNIX) as worker_observer_socket,
                socket.socket(socket.AF_UNIX) as worker_form_socket,
                socket.socket(socket.AF_UNIX) as worker_writer_socket,
                socket.socket(socket.AF_UNIX) as worker_git_socket,
            ):
                os.chdir(worker_job_directory)
                _start_worker_model_proxy(
                    worker_listen_socket, worker_job_directory, worker_model_profile,
                    resident_directory=resident_directory, worker_server_port=worker_server_port,
                )
                _start_worker_management_observer(
                    worker_observer_socket, worker_job_directory, source_workspace, worker_request_record,
                )
                _start_worker_command_bridges(
                    worker_form_socket, worker_writer_socket, worker_job_directory, worker_request_record,
                    uses_resident_model=resident_directory is not None,
                )
                _start_worker_git_bridge(
                    worker_git_socket, worker_job_directory, source_workspace, worker_request_record,
                    uses_multiple_repositories=multi_workspace,
                )
                repository_mount_arguments = _worker_repository_mounts(
                    source_workspace, worker_workspace_path, worker_project_environment, worker_repositories, multi_workspace,
                )
                worker_client_options = _worker_client_options(
                    worker_request_record, worker_model_profile, worker_verification_modules, openai_mode=openai_mode,
                )
                worker_sandbox_arguments = _build_worker_sandbox_command(
                    worker_job_directory, worker_workspace_path, worker_project_environment, control_scripts,
                    runtime_mounts, repository_mount_arguments, worker_client_options, multi_workspace=multi_workspace,
                )
                worker_agent_exit_code = _run_worker_session(
                    worker_job_directory, worker_request_record, worker_sandbox_arguments, control_scripts,
                    openai_mode=openai_mode,
                )
            if worker_agent_exit_code:
                raise RuntimeError(f'Hermes 작업 실패: 종료 코드 {worker_agent_exit_code}')
            if worker_verification_modules:
                if worker_server_process is not None:
                    stop_hermes_model_process(worker_server_process)
                    worker_server_process = None

                _require_unchanged_verification_controls(
                    verification_root_path, worker_control_hashes, worker_job_directory, worker_verification_record,
                )
                worker_verification_record = execute_hermes_independent_verification(
                    worker_job_directory,
                    worker_workspace_path,
                    worker_project_environment,
                    worker_verification_modules,
                    multi_workspace=multi_workspace,
                    direct_repositories=worker_repositories,
                )
                if worker_verification_record[VERIFICATION_STATUS_KEY] != VERIFICATION_PASSED_STATE:
                    raise RuntimeError(f'최종 독립 회귀 검증에 실패했습니다. {VERIFICATION_LOG_FILENAME}를 확인하세요.')
        finally:
            if worker_server_process is not None:
                stop_hermes_model_process(worker_server_process)
            worker_diff_bytes = collect_direct_diff(
                source_workspace, worker_workspace_path, worker_baseline_record[WORKER_BASELINE_COMMIT_KEY], worker_repositories,
            )
            _save_direct_job_result(
                worker_job_directory, worker_diff_bytes, worker_verification_record,
                worker_agent_exit_code, worker_offload_value, worker_baseline_record,
            )


def _record_worker_model_conflict(worker_job_directory: Path) -> None:
    """상태 저장에 실패하면 쓰기 예외가 전파되고 원래 모델 충돌은 예외 문맥에 남는다."""
    worker_failure_status = {
        'status': WORKER_FAILED_STATE,
        'error': MODEL_USAGE_CONFLICT_MESSAGE,
    }
    write_record_atomically(worker_job_directory / WORKER_STATUS_FILENAME, worker_failure_status)


def execute_guarded_hermes_gpu_job(worker_job_directory: str | Path) -> None:
    """GPU 예약 후 실행 동안 모델 잠금을 유지하고, 모델 사용 충돌은 실패 상태를 기록한 뒤 다시 알린다."""
    from workflow.common.model_prepare_process import hold_hermes_model_usage_guard, HermesModelUsageBusy
    current_job_directory = Path(worker_job_directory).resolve(strict=True)
    wait_hermes_gpu_reservation(current_job_directory)
    try:
        with hold_hermes_model_usage_guard(WORKFLOW_ROOT_DIRECTORY, inference=True):
            return execute_hermes_gpu_job(worker_job_directory)
    except HermesModelUsageBusy:
        _record_worker_model_conflict(current_job_directory)
        raise


def _validate_resident_job_request(worker_job_directory: Path, expected_session_id: str) -> None:
    """상주 모델을 기다리기 전에 작업 요청이 같은 세션에 속하는지 확인한다."""
    worker_request_path = worker_job_directory / WORKER_REQUEST_FILENAME
    if worker_request_path.is_symlink() or worker_request_path.stat().st_size > RESIDENT_REQUEST_MAXIMUM_BYTES:
        raise ValueError('대화 작업 요청 형식 오류')
    worker_request_record = json.loads(worker_request_path.read_text(encoding='utf-8'))
    if not isinstance(worker_request_record, dict) or writer_session_for_request(worker_request_record) != expected_session_id:
        raise ValueError('대화 세션과 상주 모델 세션이 일치하지 않습니다.')


def _wait_for_resident_model(resident_model_id: str, resident_session_id: str) -> None:
    """대기열과 시작 단계에서만 재조회한다. 준비 완료 후 사용권은 호출자가 별도로 확인한다."""
    from workflow.domains.hermes_agent.resident_queue import inspect_resident

    while True:
        resident_model_record = inspect_resident(resident_model_id, resident_session_id)
        resident_model_state = resident_model_record.get(RESIDENT_MODEL_STATE_KEY)
        if resident_model_state == RESIDENT_MODEL_READY_STATE:
            return
        if resident_model_state not in RESIDENT_MODEL_WAITING_STATES:
            raise ValueError('상주 모델 대기 상태를 확인할 수 없습니다.')
        time.sleep(RESIDENT_MODEL_POLL_SECONDS)


def execute_resident_hermes_job(worker_job_directory: str | Path, resident_id: str, session_id: str):
    """확인된 상주 예약의 사용권을 보유한 동안 격리 대화를 실행한다."""
    from workflow.common.model_prepare_process import hold_hermes_model_usage_guard
    from workflow.domains.hermes_agent.resident_queue import RESIDENT_ROOT, hold_verified_resident_lease

    current_job_directory = Path(worker_job_directory).resolve(strict=True)
    _validate_resident_job_request(current_job_directory, session_id)
    _wait_for_resident_model(resident_id, session_id)
    with (
        hold_verified_resident_lease(resident_id, session_id),
        hold_hermes_model_usage_guard(WORKFLOW_ROOT_DIRECTORY, inference=True),
    ):
        return execute_hermes_gpu_job(current_job_directory, resident_directory=RESIDENT_ROOT / resident_id)


def interrupt_hermes_gpu_job(worker_signal_number, worker_signal_frame):
    raise KeyboardInterrupt('Hermes 작업이 중지되었습니다.')


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, interrupt_hermes_gpu_job)
    execute_guarded_hermes_gpu_job(sys.argv[1])
