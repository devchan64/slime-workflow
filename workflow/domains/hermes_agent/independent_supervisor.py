"""게이트웨이가 소유할 제한된 독립 Hermes 기동 조합.

현재 사용자 대화·모델·생성기 접수와 자동 재시작에는 연결하지 않는다.
게이트웨이 종료 시 독립 프로세스를 임의로 중단하지 않는다.
"""
import os
import json
from pathlib import Path
import socket
import sqlite3
import stat
import threading

from workflow.domains.hermes_agent.independent_config_snapshot import open_launch_config
from workflow.domains.hermes_agent.independent_prepare import inspect_bubblewrap, inspect_independent_lock, inspect_mcp_python
from workflow.domains.hermes_agent.independent_process_registry import open_private_process_registry
from workflow.domains.hermes_agent.independent_sandbox_command import build_sandbox_command
from workflow.domains.hermes_agent.independent_sandbox_launch import SandboxLaunchAttempt, launch_reserved_sandbox
from workflow.domains.hermes_agent.independent_secrets import open_sealed_server_secret
from workflow.domains.hermes_agent.readonly_mcp_bridge import READONLY_BRIDGE_SOCKET_NAME
from workflow.domains.hermes_agent.independent_socket_cleanup import (
    PROVISION_SOCKET_NAME, RPC_SOCKET_NAME, record_cleanup_sockets,
)

SUPERVISOR_SOCKET_DIRECTORY = Path('sockets')
SUPERVISOR_RPC_PATH = SUPERVISOR_SOCKET_DIRECTORY / RPC_SOCKET_NAME
SUPERVISOR_HOME_DIRECTORY = 'home'
MCP_PYTHON_EXECUTABLE = 'bin/python'
LAUNCH_DEPENDENCY_AVAILABLE = 'available'
LAUNCH_REGISTRY_EMPTY = 'not_reserved'
LAUNCH_STATE_PREPARED = 'prepared'
LAUNCH_STATE_UNCONFIRMED = 'unconfirmed'
ENDPOINT_RECORD_UNCONFIRMED = 'endpoint_record_unconfirmed'
INTEGRATION_NOT_CONNECTED = 'not_connected'
SERVER_IDENTITY_PATH = '/api/host/identity'
READONLY_READY_PATH = '/api/slime/readonly-ready'
READONLY_BRIDGE_DIRECTORY = SUPERVISOR_SOCKET_DIRECTORY / 'readonly'
RUNTIME_METADATA_MATCHED = 'metadata_matched'
GATEWAY_PING_METHOD = 'gateway.ping'
GATEWAY_PING_TIMEOUT_SECONDS = 5
SERVER_QUERY_METHOD = 'GET'
RECOVERY_RECORD_UNAVAILABLE = 'record_or_process'
RECOVERY_RUNTIME_MISMATCH = 'runtime_environment'
RECOVERY_SOCKET_MISMATCH = 'socket_identity'
RECOVERY_SERVER_MISMATCH = 'server_identity'
RECOVERY_ENDPOINT_CHANGED = 'socket_or_process_changed'
BRIDGE_DIRECTORY_MISMATCH = 'mcp_directory_identity'
RECOVERY_BRIDGE_CONFLICT = 'mcp_bridge_conflict'
RECOVERY_BRIDGE_UNCONFIRMED = 'mcp_bridge_unconfirmed'
SERVER_RECOVERY_FAILED = 'recovery_failed'
RECOVERY_IDENTITY_CONFIRMED = 'recovered_identity'
RECOVERY_OBSERVED_LIVE = 'observed_live'

SUPERVISOR_IDENTITY_MISSING = 'supervisor_identity'
REGISTRY_IDENTITY_MISMATCH = 'registry_identity'
CANCELLATION_SERVER_NOT_READY = 'server_not_ready'
CANCELLATION_DRAIN_CONFLICT = 'retirement_started_or_drain_mismatch'
CANCELLATION_VERIFICATION_FAILED = 'cancel_verification_failed'
MAX_RETIREMENT_TIMEOUT_SECONDS = 30
RETIREMENT_STATE_COMMITTED = 'committed'
RETIREMENT_STATE_REFUSED = 'refused'
RETIREMENT_STATE_UNCONFIRMED = 'unconfirmed'
RETIREMENT_STATE_WAITING = 'waiting'
RETIREMENT_STATE_RETIRED = 'retired'
NAMESPACE_EXIT_PENDING = 'cleanup_unverified'
NAMESPACE_EXIT_RECORDED = 'recorded'
SOCKET_CLEANUP_COMPLETE = 'cleaned'
BRIDGE_CLEANUP_COMPLETE = ('closed', 'not_used')

# 종료 신호를 보냈거나 종료 증거를 기다리는 단계에서는 관측만 재개한다.
STOP_ALREADY_REQUESTED = ('stop_requested', NAMESPACE_EXIT_PENDING)
RETIREMENT_IDENTITY_PHASE = 'identity'
RETIREMENT_ADMISSION_PHASE = 'admission'
RETIREMENT_REQUEST_PHASE = 'retirement'
RETIREMENT_NAMESPACE_PHASE = 'namespace'
RETIREMENT_SOCKET_PHASE = 'sockets'
RETIREMENT_BRIDGE_PHASE = 'mcp_bridge'


def _validate_retirement_request(drain_id, timeout):
    from workflow.domains.hermes_agent.independent_admission import IndependentAdmission

    IndependentAdmission._drain_id(drain_id)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout <= MAX_RETIREMENT_TIMEOUT_SECONDS:
        raise ValueError('Hermes 종료 대기 시간 오류')


def _read_retirement_state(registry_database_connection, drain_id):
    """첫 요청 전에는 테이블이 없을 수 있다. 읽기 실패는 미접수로 간주하지 않는다."""
    retirement_table_exists = registry_database_connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='independent_retirement'"
    ).fetchone()
    if not retirement_table_exists:
        return None
    retirement_state_record = registry_database_connection.execute(
        'SELECT state FROM independent_retirement WHERE drain_id=?', (drain_id,)
    ).fetchone()
    return retirement_state_record[0] if retirement_state_record else None


def _retirement_progress(current_retirement_state, current_retirement_phase, **progress_details):
    """내부 정리가 끝나도 외부 작업의 종료를 보장할 수 없어 재기동을 허용하지 않는다."""
    return {
        'state': current_retirement_state,
        'phase': current_retirement_phase,
        **progress_details,
        'restart_safe': False,
    }


def _unconfirmed_retirement_result(retirement_failure_reason: str) -> dict:
    return {'state': RETIREMENT_STATE_UNCONFIRMED, 'reason': retirement_failure_reason, 'restart_safe': False}


def _unconfirmed_cancellation_result(cancellation_failure_reason: str) -> dict:
    return {'state': RETIREMENT_STATE_UNCONFIRMED, 'reason': cancellation_failure_reason}


def _unconfirmed_recovery_result(recovery_failure_reason: str) -> dict:
    return {'state': LAUNCH_STATE_UNCONFIRMED, 'reason': recovery_failure_reason, 'restart_safe': False}


def _read_supervisor_token(supervisor_root_path: Path) -> str:
    sealed_secret_descriptor = open_sealed_server_secret(supervisor_root_path)
    try:
        return os.pread(sealed_secret_descriptor, 66, 0).strip().decode('ascii')
    finally:
        os.close(sealed_secret_descriptor)


def _matches_registered_path(registered_entry_path: Path, saved_entry_identity: dict) -> bool:
    # 통신 중 경로가 교체될 수 있어 호출할 때마다 링크를 따라가지 않고 다시 조회한다.
    current_entry_stat = registered_entry_path.lstat()
    return (current_entry_stat.st_dev == saved_entry_identity['device']
            and current_entry_stat.st_ino == saved_entry_identity['inode'])


def _gateway_ping_succeeded(gateway_socket_path: Path, supervisor_access_token: str) -> bool:
    """준비 응답만 판정한다. 통신 예외는 연결을 닫고 호출자에게 전달한다."""
    from workflow.domains.hermes_agent.independent_rpc import connect_unix_hermes

    gateway_rpc_client = connect_unix_hermes(
        gateway_socket_path, supervisor_access_token, lambda _event: None,
        timeout=GATEWAY_PING_TIMEOUT_SECONDS,
    )
    try:
        return gateway_rpc_client.call(GATEWAY_PING_METHOD, {}) == {'ok': True}
    finally:
        gateway_rpc_client.close()


def _private_directory(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError('Hermes 감독 경로는 소유자 전용이어야 합니다.')


def _unlink_owned_socket(path, owned):
    try:
        current = path.lstat()
        if stat.S_ISSOCK(current.st_mode) and (current.st_dev, current.st_ino) == owned:
            path.unlink()
    except FileNotFoundError:
        pass


def _runtime_binding(runtime, environment):
    """기동할 소스와 Python 디렉터리의 신원을 기록한다."""
    from workflow.domains.hermes_agent.runtime_integrity import HERMES_RUNTIME_REVISION, verify_hermes_runtime_integrity
    runtime, environment = Path(runtime), Path(environment)
    verify_hermes_runtime_integrity(runtime)
    values = []
    for path in (runtime, environment):
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid():
            raise ValueError('Hermes 실행본 디렉터리 신원을 확인할 수 없습니다.')
        values.append(info)
    return {'revision': HERMES_RUNTIME_REVISION, 'runtime_path': str(runtime),
            'runtime_device': values[0].st_dev, 'runtime_inode': values[0].st_ino,
            'environment_path': str(environment), 'environment_device': values[1].st_dev,
            'environment_inode': values[1].st_ino}


class IndependentRuntimeSupervisor:
    """호출자가 소유하는 단일 기동 시도. 실패를 자동 복구하지 않는다."""
    def __init__(self, runtime, root, management_runtime, gateway_port):
        self.runtime = Path(runtime)
        self.root = Path(root)
        if not self.runtime.is_absolute() or not self.root.is_absolute():
            raise ValueError('Hermes 감독 경로는 절대 경로여야 합니다.')
        from workflow.domains.hermes_agent.independent_prepare import independent_environment_for_runtime
        self.environment = independent_environment_for_runtime(self.runtime)
        self.management_runtime = management_runtime
        self.gateway_port = gateway_port
        self._lock = threading.Lock()
        self._lifecycle_lock = threading.Lock()
        self._started = False
        self._registry_context = None
        self.registry = None
        self.attempt = None
        self.rpc_path = None
        self._launch_id = None

    def _check_launch_environment(self, readonly_mcp: bool) -> dict:
        """소켓을 만들기 전에 의존성을 확인하고 기동 직전에 대조할 실행본 정보를 반환한다."""
        _private_directory(self.root)
        if inspect_bubblewrap()['state'] != LAUNCH_DEPENDENCY_AVAILABLE:
            raise ValueError('Hermes 격리 환경을 확인할 수 없습니다.')
        if inspect_independent_lock(self.runtime)['state'] != RUNTIME_METADATA_MATCHED:
            raise ValueError('Hermes 독립 실행 환경을 확인할 수 없습니다.')
        if readonly_mcp:
            mcp_python_status = inspect_mcp_python(self.environment / MCP_PYTHON_EXECUTABLE)
            if mcp_python_status['state'] != LAUNCH_DEPENDENCY_AVAILABLE:
                raise ValueError('Hermes MCP 의존성을 확인할 수 없습니다.')
        return _runtime_binding(self.runtime, self.environment)

    def _record_launch_endpoints(self, launch_id, control_socket_directory, created_socket_identities,
                                 readonly_bridge_directory):
        """기동 후 기록이 일부라도 실패하면 프로세스와 소켓을 보존하고 재기동을 막는다."""
        try:
            self.registry.require_runtime_binding(launch_id, _runtime_binding(self.runtime, self.environment))
            self.registry.record_endpoint(
                launch_id, self.rpc_path, self.attempt.identity,
                readonly_mcp=readonly_bridge_directory is not None,
                bridge_directory=readonly_bridge_directory,
            )
            record_cleanup_sockets(
                self.registry, launch_id, control_socket_directory,
                {created_socket_path.name: created_socket_identity
                 for created_socket_path, created_socket_identity in created_socket_identities},
                self.attempt.identity,
            )
        except (OSError, ValueError, sqlite3.Error):
            self.attempt.state = LAUNCH_STATE_UNCONFIRMED
            self.attempt.reason = ENDPOINT_RECORD_UNCONFIRMED

    def start(self, launch_id, *, readonly_mcp=False):
        """준비된 설정으로 한 번만 기동한다. 반환값에는 인증·프로세스 토큰이 없다."""
        if type(readonly_mcp) is not bool:
            raise ValueError('Hermes 조회 MCP 선택 오류')
        with self._lock:
            if self._started:
                raise ValueError('이미 시도한 Hermes 감독기는 다시 기동하지 않습니다.')
            self._started = True
            runtime_binding = self._check_launch_environment(readonly_mcp)
            sockets = self.root / SUPERVISOR_SOCKET_DIRECTORY
            sockets.mkdir(mode=0o700, exist_ok=True)
            _private_directory(sockets)
            config_fd = secret_fd = read_fd = write_fd = None
            provision = listener = None
            created = []
            attempted = False
            try:
                config_fd, _config_selection = open_launch_config(self.root / SUPERVISOR_HOME_DIRECTORY)
                secret_fd = open_sealed_server_secret(self.root)
                context = open_private_process_registry(self.root)
                self.registry = context.__enter__()
                self._registry_context = context
                if self.registry.status()['state'] != LAUNCH_REGISTRY_EMPTY:
                    raise ValueError('기존 Hermes 기동 기록을 먼저 확인해야 합니다.')
                provision_path = sockets / PROVISION_SOCKET_NAME
                self.rpc_path = self.root / SUPERVISOR_RPC_PATH
                provision = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                for sock, path in ((provision, provision_path), (listener, self.rpc_path)):
                    sock.bind(str(path))
                    info = path.lstat()
                    created.append((path, (info.st_dev, info.st_ino)))
                    path.chmod(0o600)
                    sock.listen(8)
                bridge_directory = self.root / READONLY_BRIDGE_DIRECTORY if readonly_mcp else None
                if bridge_directory is not None:
                    bridge_directory.mkdir(mode=0o700, exist_ok=True)
                    _private_directory(bridge_directory)
                bridge = (self.management_runtime.start_independent_readonly_bridge(bridge_directory, self.gateway_port)
                          if readonly_mcp else None)
                read_fd, write_fd = os.pipe()
                command = build_sandbox_command(self.runtime, self.environment, self.root / SUPERVISOR_HOME_DIRECTORY, provision_path,
                                                config_fd, write_fd, readonly_bridge=bridge)
                if _runtime_binding(self.runtime, self.environment) != runtime_binding:
                    raise ValueError('Hermes 기동 전에 실행본이 변경되었습니다.')
                attempted = True  # 기동 조합 진입 후 예외는 결과 불명이므로 경로를 보존한다.
                self._launch_id = launch_id
                self.attempt = launch_reserved_sandbox(self.registry, launch_id, command, read_fd, write_fd,
                                                       provision, listener, secret_fd, extra_fds=(config_fd,),
                                                       runtime_binding=runtime_binding)
                write_fd = None  # 예약 성공 후 기동 조합이 닫는다.
                if self.attempt.state == LAUNCH_STATE_PREPARED:
                    self._record_launch_endpoints(launch_id, sockets, created, bridge_directory)
                return {'state': self.attempt.state, 'reason': self.attempt.reason,
                        'integration': INTEGRATION_NOT_CONNECTED, 'restart_safe': False}
            finally:
                for sock in (provision, listener):
                    if sock is not None:
                        sock.close()
                for fd in (config_fd, secret_fd, read_fd, write_fd):
                    if fd is not None:
                        os.close(fd)
                if not attempted:
                    for path, owned in created:
                        _unlink_owned_socket(path, owned)

    def _recover_readonly_bridge(self, registered_launch_id, registered_endpoint_data,
                                 process_identity_proof, supervisor_access_token) -> str | None:
        """기존 브리지 경로가 일치할 때만 복구하고 준비 확인 후 소켓 기록을 갱신한다."""
        from workflow.domains.hermes_agent.independent_retirement import UnixRetirementHTTP

        readonly_bridge_directory = self.root / READONLY_BRIDGE_DIRECTORY
        _private_directory(readonly_bridge_directory)
        saved_bridge_identity = registered_endpoint_data['bridge_directory']
        if not _matches_registered_path(readonly_bridge_directory, saved_bridge_identity):
            return BRIDGE_DIRECTORY_MISMATCH
        existing_file_names = {entry.name for entry in readonly_bridge_directory.iterdir()}
        if existing_file_names - {READONLY_BRIDGE_SOCKET_NAME}:
            return RECOVERY_BRIDGE_CONFLICT

        try:
            bridge_socket_path = self.management_runtime.start_independent_readonly_bridge(
                readonly_bridge_directory, self.gateway_port,
                stale_expected={
                    'device': saved_bridge_identity['socket_device'],
                    'inode': saved_bridge_identity['socket_inode'],
                },
            )
        except (OSError, ValueError):
            return RECOVERY_BRIDGE_CONFLICT

        query_server_status = UnixRetirementHTTP(self.rpc_path, supervisor_access_token)
        bridge_health_response = query_server_status(SERVER_QUERY_METHOD, READONLY_READY_PATH, None)
        if bridge_health_response.get('ok') is not True or not process_identity_proof.alive():
            return RECOVERY_BRIDGE_UNCONFIRMED
        self.registry.update_bridge_socket(
            registered_launch_id, registered_endpoint_data, bridge_socket_path, process_identity_proof
        )
        return None

    def _recover_registered_endpoint(self, registered_launch_id, saved_process_record,
                                     process_identity_proof, registered_endpoint_data) -> str | None:
        """등록된 서버의 신원을 확인한 뒤 필요한 브리지만 복구한다. 실패하면 사유를 반환한다."""
        from workflow.domains.hermes_agent.independent_retirement import UnixRetirementHTTP
        from workflow.domains.hermes_agent.independent_rpc import validate_private_unix_socket

        if inspect_independent_lock(self.runtime)['state'] != RUNTIME_METADATA_MATCHED:
            return RECOVERY_RUNTIME_MISMATCH
        self.registry.require_runtime_binding(registered_launch_id, _runtime_binding(self.runtime, self.environment))
        self.rpc_path = self.root / SUPERVISOR_RPC_PATH
        validate_private_unix_socket(self.rpc_path)
        if not _matches_registered_path(self.rpc_path, registered_endpoint_data):
            return RECOVERY_SOCKET_MISMATCH

        supervisor_access_token = _read_supervisor_token(self.root)
        query_server_identity = UnixRetirementHTTP(self.rpc_path, supervisor_access_token)
        current_server_identity = query_server_identity(SERVER_QUERY_METHOD, SERVER_IDENTITY_PATH, None)
        if not process_identity_proof.matches(current_server_identity, saved_process_record['worker_pgid']):
            return RECOVERY_SERVER_MISMATCH
        if not _gateway_ping_succeeded(self.rpc_path, supervisor_access_token):
            return SERVER_RECOVERY_FAILED
        if not _matches_registered_path(self.rpc_path, registered_endpoint_data) or not process_identity_proof.alive():
            return RECOVERY_ENDPOINT_CHANGED
        if registered_endpoint_data['readonly_mcp']:
            return self._recover_readonly_bridge(
                registered_launch_id, registered_endpoint_data, process_identity_proof, supervisor_access_token
            )
        return None

    def recover(self):
        """기존 서버만 관측한다. 복구 성공 시에만 신원 증명의 소유권을 감독기로 넘긴다."""
        with self._lock:
            if self._started:
                raise ValueError('이미 시도한 Hermes 감독기는 다시 복구하지 않습니다.')
            self._started = True
            process_identity_proof = None
            try:
                _private_directory(self.root)
                process_registry_context = open_private_process_registry(self.root)
                self.registry = process_registry_context.__enter__()
                self._registry_context = process_registry_context
                recovered_registry_entry = self.registry.recover_with_endpoint()
                if recovered_registry_entry is None:
                    return _unconfirmed_recovery_result(RECOVERY_RECORD_UNAVAILABLE)

                registered_launch_id, saved_process_record, process_identity_proof, registered_endpoint_data = (
                    recovered_registry_entry
                )
                recovery_failure_reason = self._recover_registered_endpoint(
                    registered_launch_id, saved_process_record, process_identity_proof, registered_endpoint_data
                )
                if recovery_failure_reason is not None:
                    return _unconfirmed_recovery_result(recovery_failure_reason)

                recovered_launch_attempt = SandboxLaunchAttempt()
                recovered_launch_attempt.state = LAUNCH_STATE_PREPARED
                recovered_launch_attempt.reason = RECOVERY_IDENTITY_CONFIRMED
                recovered_launch_attempt.process_record = saved_process_record
                recovered_launch_attempt.identity = process_identity_proof
                self.attempt = recovered_launch_attempt
                self._launch_id = registered_launch_id
                process_identity_proof = None
                return {'state': RECOVERY_OBSERVED_LIVE, 'integration': INTEGRATION_NOT_CONNECTED, 'restart_safe': False}
            except (OSError, ValueError, RuntimeError, sqlite3.Error):
                return _unconfirmed_recovery_result(SERVER_RECOVERY_FAILED)
            finally:
                if process_identity_proof is not None:
                    process_identity_proof.close()

    def _has_prepared_identity(self) -> bool:
        return (
            self.registry is not None
            and self.attempt is not None
            and self.attempt.state == LAUNCH_STATE_PREPARED
            and self.attempt.identity is not None
        )

    def _matches_supervised_process(self, registered_process_record, registered_identity_proof) -> bool:
        return (
            registered_process_record == self.attempt.process_record
            and registered_identity_proof.binding() == self.attempt.identity.binding()
        )

    def _verified_retirement_record(self) -> dict | None:
        """대조용 증명만 닫는다. 실제 종료 요청에는 감독기가 보관한 증명을 사용한다."""
        recovered_registry_entry = self.registry.recover()
        if recovered_registry_entry is None:
            return None
        registered_process_record, registered_identity_proof = recovered_registry_entry
        try:
            if self._matches_supervised_process(registered_process_record, registered_identity_proof):
                return registered_process_record
            return None
        finally:
            registered_identity_proof.close()

    def request_retirement(self, drain_id, *, timeout=5):
        """접수를 막고 종료가 확정된 경우에만 중단 신호를 요청한다."""
        from workflow.domains.hermes_agent.independent_admission import IndependentAdmission
        from workflow.domains.hermes_agent.independent_retirement import (
            UnixRetirementHTTP, prepare_and_commit_retirement, request_owned_stop,
        )

        _validate_retirement_request(drain_id, timeout)
        with self._lock:
            if not self._has_prepared_identity():
                return _unconfirmed_retirement_result(SUPERVISOR_IDENTITY_MISSING)
            registered_process_record = self._verified_retirement_record()
            if registered_process_record is None:
                return _unconfirmed_retirement_result(REGISTRY_IDENTITY_MISMATCH)

            supervisor_access_token = _read_supervisor_token(self.root)
            server_admission_control = IndependentAdmission(self.registry.db)
            retirement_http_transport = UnixRetirementHTTP(self.rpc_path, supervisor_access_token)
            retirement_commit_result = prepare_and_commit_retirement(
                server_admission_control, drain_id, registered_process_record, retirement_http_transport,
                sandbox_identity=self.attempt.identity,
            )
            if retirement_commit_result['state'] != RETIREMENT_STATE_COMMITTED:
                return {**retirement_commit_result, 'restart_safe': False}
            stop_request_result = request_owned_stop(
                server_admission_control, drain_id, registered_process_record,
                timeout=timeout, sandbox_identity=self.attempt.identity,
            )
            return {**stop_request_result, 'restart_safe': False}

    def _verify_cancellation_endpoint(self, registered_process_record, registered_identity_proof,
                                      registered_endpoint_data) -> str | None:
        """접수를 다시 열기 전에 서버와 기존 브리지를 확인한다. 브리지를 새로 만들지 않는다."""
        from workflow.domains.hermes_agent.independent_retirement import UnixRetirementHTTP
        from workflow.domains.hermes_agent.independent_rpc import validate_private_unix_socket

        gateway_socket_path = self.root / SUPERVISOR_RPC_PATH
        validate_private_unix_socket(gateway_socket_path)
        if not _matches_registered_path(gateway_socket_path, registered_endpoint_data):
            return RECOVERY_SOCKET_MISMATCH
        supervisor_access_token = _read_supervisor_token(self.root)
        query_server_status = UnixRetirementHTTP(gateway_socket_path, supervisor_access_token)
        current_server_identity = query_server_status(SERVER_QUERY_METHOD, SERVER_IDENTITY_PATH, None)
        if not registered_identity_proof.matches(current_server_identity, registered_process_record['worker_pgid']):
            return RECOVERY_SERVER_MISMATCH
        if not _gateway_ping_succeeded(gateway_socket_path, supervisor_access_token):
            return CANCELLATION_SERVER_NOT_READY
        if registered_endpoint_data['readonly_mcp']:
            # 새 전송 객체를 만들 때 브리지 조회 직전의 소켓 권한을 다시 검사한다.
            query_bridge_status = UnixRetirementHTTP(gateway_socket_path, supervisor_access_token)
            bridge_health_response = query_bridge_status(SERVER_QUERY_METHOD, READONLY_READY_PATH, None)
            if bridge_health_response.get('ok') is not True:
                return RECOVERY_BRIDGE_UNCONFIRMED
        if (
            not _matches_registered_path(gateway_socket_path, registered_endpoint_data)
            or not registered_identity_proof.alive()
        ):
            return RECOVERY_ENDPOINT_CHANGED
        return None

    def cancel_retirement(self, drain_id):
        """종료 확정 전 대기를 취소한다. 서버 신원이 불명확하면 접수를 열지 않는다."""
        from workflow.domains.hermes_agent.independent_admission import AdmissionConflict, IndependentAdmission

        IndependentAdmission._drain_id(drain_id)
        with self._lifecycle_lock, self._lock:
            if not self._has_prepared_identity():
                return _unconfirmed_cancellation_result(SUPERVISOR_IDENTITY_MISSING)
            registered_identity_proof = None
            try:
                recovered_registry_entry = self.registry.recover_with_endpoint()
                if recovered_registry_entry is None:
                    return _unconfirmed_cancellation_result(REGISTRY_IDENTITY_MISMATCH)
                registered_launch_id, registered_process_record, registered_identity_proof, registered_endpoint_data = (
                    recovered_registry_entry
                )
                if registered_launch_id != self._launch_id or not self._matches_supervised_process(
                    registered_process_record, registered_identity_proof
                ):
                    return _unconfirmed_cancellation_result(REGISTRY_IDENTITY_MISMATCH)
                cancellation_failure_reason = self._verify_cancellation_endpoint(
                    registered_process_record, registered_identity_proof, registered_endpoint_data
                )
                if cancellation_failure_reason is not None:
                    return _unconfirmed_cancellation_result(cancellation_failure_reason)
                return IndependentAdmission(self.registry.db).cancel_drain(drain_id)
            except AdmissionConflict:
                return {'state': RETIREMENT_STATE_REFUSED, 'reason': CANCELLATION_DRAIN_CONFLICT}
            except (OSError, ValueError, RuntimeError, sqlite3.Error):
                return _unconfirmed_cancellation_result(CANCELLATION_VERIFICATION_FAILED)
            finally:
                if registered_identity_proof is not None:
                    registered_identity_proof.close()

    def observe_retirement(self, drain_id):
        """종료가 관측되면 제한된 네임스페이스 증거를 저장한다."""
        from workflow.domains.hermes_agent.independent_admission import IndependentAdmission
        from workflow.domains.hermes_agent.independent_exit_evidence import record_namespace_exit
        IndependentAdmission._drain_id(drain_id)
        with self._lock:
            attempt = self.attempt
            if self.registry is None or attempt is None or attempt.identity is None or self._launch_id is None:
                return _unconfirmed_retirement_result(SUPERVISOR_IDENTITY_MISSING)
            observed = attempt.identity.observe_exit()
            if any(observed[key] != 'exited' for key in ('leader', 'server', 'namespace_init')):
                return {'state': 'cleanup_unverified', 'reason': 'namespace_exit_unconfirmed', 'restart_safe': False}
            admission = IndependentAdmission(self.registry.db)
            try:
                return record_namespace_exit(self.registry, admission, self._launch_id, drain_id,
                                             attempt.process_record, attempt.identity)
            except (ValueError, sqlite3.Error):
                return {'state': 'unconfirmed', 'reason': 'retirement_evidence', 'restart_safe': False}

    def cleanup_retired_sockets(self, drain_id):
        """증거가 기록된 종료 기동의 제어 소켓만 정리한다."""
        from workflow.domains.hermes_agent.independent_admission import IndependentAdmission
        from workflow.domains.hermes_agent.independent_socket_cleanup import cleanup_retired_sockets
        IndependentAdmission._drain_id(drain_id)
        with self._lock:
            if self.registry is None or self._launch_id is None:
                return _unconfirmed_retirement_result(SUPERVISOR_IDENTITY_MISSING)
            try:
                return cleanup_retired_sockets(self.registry, self._launch_id, drain_id, self.root / SUPERVISOR_SOCKET_DIRECTORY)
            except (OSError, ValueError, sqlite3.Error):
                return {'state': 'unconfirmed', 'reason': 'socket_cleanup', 'restart_safe': False}

    def close_retired_readonly_bridge(self, drain_id):
        """종료가 기록된 기동의 조회 브리지와 남은 요청을 정리한다."""
        from workflow.domains.hermes_agent.independent_admission import IndependentAdmission
        IndependentAdmission._drain_id(drain_id)
        with self._lock:
            if self.registry is None or self._launch_id is None:
                return _unconfirmed_retirement_result(SUPERVISOR_IDENTITY_MISSING)
            db = self.registry.db
            try:
                with db:
                    db.execute('BEGIN IMMEDIATE')
                    owner = db.execute('SELECT launch_id, state, sandbox_json, endpoint_json FROM independent_process_registry WHERE singleton=1').fetchone()
                    evidence = db.execute('SELECT drain_id, server_sha256 FROM independent_namespace_exit WHERE launch_id=?', (self._launch_id,)).fetchone()
                    gate = db.execute('SELECT mode, drain_id FROM independent_gate WHERE singleton=1').fetchone()
                    unresolved = db.execute("SELECT count(*) FROM independent_admission WHERE state != 'terminal'").fetchone()[0]
                    sandbox = json.loads(owner[2]) if owner and owner[2] else None
                    endpoint = json.loads(owner[3]) if owner and owner[3] else None
                    if (not owner or owner[:2] != (self._launch_id, 'owned') or not isinstance(sandbox, dict)
                            or evidence != (drain_id, sandbox.get('binding')) or gate != ('draining', drain_id)
                            or unresolved or not isinstance(endpoint, dict) or type(endpoint.get('readonly_mcp')) is not bool):
                        raise ValueError('조회 브리지 종료 증거가 다릅니다.')
                    if not endpoint['readonly_mcp']:
                        if endpoint.get('bridge_directory') is not None:
                            raise ValueError('조회 브리지 설정이 다릅니다.')
                        return {'state': 'not_used', 'restart_safe': False}
                    expected = endpoint.get('bridge_directory')
                    if (not isinstance(expected, dict) or set(expected) != {'device', 'inode', 'socket_device', 'socket_inode'}
                            or any(type(value) is not int or value < 0 for value in expected.values())):
                        raise ValueError('조회 브리지 신원 기록 오류')
                    binding, endpoint_json = sandbox['binding'], owner[3]
                directory = self.root / READONLY_BRIDGE_DIRECTORY
                result = self.management_runtime.stop_independent_readonly_bridge(directory, self.gateway_port, expected)
                if result.get('state') == 'waiting':
                    return {'state': 'waiting', 'reason': 'mcp_request_active', 'restart_safe': False}
                if result.get('state') != 'closed':
                    raise ValueError('조회 브리지 종료 상태를 확인할 수 없습니다.')
                fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
                try:
                    info = os.fstat(fd)
                    if (info.st_dev, info.st_ino) != (expected['device'], expected['inode']):
                        raise ValueError('조회 브리지 디렉터리가 변경되었습니다.')
                    try:
                        os.stat(READONLY_BRIDGE_SOCKET_NAME, dir_fd=fd, follow_symlinks=False)
                    except FileNotFoundError:
                        pass
                    else:
                        raise ValueError('조회 브리지 소켓이 남아 있습니다.')
                    os.fsync(fd)
                finally:
                    os.close(fd)
                with db:
                    db.execute('BEGIN IMMEDIATE')
                    owner = db.execute('SELECT launch_id, state, sandbox_json, endpoint_json FROM independent_process_registry WHERE singleton=1').fetchone()
                    evidence = db.execute('SELECT drain_id, server_sha256 FROM independent_namespace_exit WHERE launch_id=?', (self._launch_id,)).fetchone()
                    gate = db.execute('SELECT mode, drain_id FROM independent_gate WHERE singleton=1').fetchone()
                    unresolved = db.execute("SELECT count(*) FROM independent_admission WHERE state != 'terminal'").fetchone()[0]
                    if (not owner or owner[:2] != (self._launch_id, 'owned') or owner[3] != endpoint_json
                            or json.loads(owner[2]).get('binding') != binding or evidence != (drain_id, binding)
                            or gate != ('draining', drain_id) or unresolved):
                        raise ValueError('조회 브리지 종료 기록 중 기동이 변경되었습니다.')
                    db.execute('''CREATE TABLE IF NOT EXISTS independent_bridge_exit (
                        launch_id TEXT PRIMARY KEY, drain_id TEXT NOT NULL, binding TEXT NOT NULL, endpoint_json TEXT NOT NULL)''')
                    prior = db.execute('SELECT drain_id, binding, endpoint_json FROM independent_bridge_exit WHERE launch_id=?', (self._launch_id,)).fetchone()
                    if prior is not None and prior != (drain_id, binding, endpoint_json):
                        raise ValueError('기존 조회 브리지 종료 증거가 다릅니다.')
                    if prior is None:
                        db.execute('INSERT INTO independent_bridge_exit VALUES (?, ?, ?, ?)', (self._launch_id, drain_id, binding, endpoint_json))
                return {'state': 'closed', 'duplicate': result['duplicate'], 'restart_safe': False}
            except (OSError, ValueError, RuntimeError, sqlite3.Error):
                return {'state': 'unconfirmed', 'reason': 'mcp_bridge_cleanup', 'restart_safe': False}

    def _request_stop_if_needed(self, drain_id, timeout, saved_retirement_state):
        """관측을 이어갈 수 있으면 None을 반환한다. 불확실한 기록은 그대로 두고 신호를 보내지 않는다."""
        if saved_retirement_state in STOP_ALREADY_REQUESTED:
            return None

        if saved_retirement_state in (None, RETIREMENT_STATE_COMMITTED):
            stop_request_result = self.request_retirement(drain_id, timeout=timeout)
            stop_request_state = stop_request_result['state']
            if stop_request_state in STOP_ALREADY_REQUESTED:
                return None
            if stop_request_state == RETIREMENT_STATE_WAITING:
                return _retirement_progress(
                    RETIREMENT_STATE_WAITING, RETIREMENT_ADMISSION_PHASE, unresolved=stop_request_result['unresolved']
                )
            stop_request_reason = stop_request_result.get('reason', stop_request_state)
        else:
            stop_request_state = saved_retirement_state
            stop_request_reason = saved_retirement_state

        return _retirement_progress(
            RETIREMENT_STATE_REFUSED if stop_request_state == RETIREMENT_STATE_REFUSED else RETIREMENT_STATE_UNCONFIRMED,
            RETIREMENT_REQUEST_PHASE,
            reason=stop_request_reason,
        )

    def _advance_retirement_cleanup(self, drain_id):
        """종료 증거를 기록한 뒤 제어 소켓과 조회 브리지를 순서대로 정리한다."""
        namespace_exit_state = self.observe_retirement(drain_id)['state']
        if namespace_exit_state == NAMESPACE_EXIT_PENDING:
            return _retirement_progress(RETIREMENT_STATE_WAITING, RETIREMENT_NAMESPACE_PHASE)
        if namespace_exit_state != NAMESPACE_EXIT_RECORDED:
            return _retirement_progress(RETIREMENT_STATE_UNCONFIRMED, RETIREMENT_NAMESPACE_PHASE)

        if self.cleanup_retired_sockets(drain_id)['state'] != SOCKET_CLEANUP_COMPLETE:
            return _retirement_progress(RETIREMENT_STATE_UNCONFIRMED, RETIREMENT_SOCKET_PHASE)

        bridge_cleanup_state = self.close_retired_readonly_bridge(drain_id)['state']
        if bridge_cleanup_state == RETIREMENT_STATE_WAITING:
            return _retirement_progress(RETIREMENT_STATE_WAITING, RETIREMENT_BRIDGE_PHASE)
        if bridge_cleanup_state not in BRIDGE_CLEANUP_COMPLETE:
            return _retirement_progress(RETIREMENT_STATE_UNCONFIRMED, RETIREMENT_BRIDGE_PHASE)
        return {'state': RETIREMENT_STATE_RETIRED, 'external_cleanup_verified': False, 'restart_safe': False}

    def advance_retirement(self, drain_id, *, timeout=5):
        """종료 요청 한 건을 진행한다. 대기 중에는 같은 ID로 다시 호출하며 새 기동은 수행하지 않는다."""
        _validate_retirement_request(drain_id, timeout)
        with self._lifecycle_lock:
            try:
                # 각 단계가 직접 _lock을 획득하므로 기록 조회 후에는 수명 주기 잠금만 유지한다.
                with self._lock:
                    if self.registry is None or self.attempt is None or self._launch_id is None:
                        return _retirement_progress(RETIREMENT_STATE_UNCONFIRMED, RETIREMENT_IDENTITY_PHASE)
                    saved_retirement_state = _read_retirement_state(self.registry.db, drain_id)

                stop_request_progress = self._request_stop_if_needed(drain_id, timeout, saved_retirement_state)
                if stop_request_progress is not None:
                    return stop_request_progress
                return self._advance_retirement_cleanup(drain_id)
            except (OSError, ValueError, RuntimeError, sqlite3.Error, KeyError, TypeError):
                return _retirement_progress(RETIREMENT_STATE_UNCONFIRMED, RETIREMENT_REQUEST_PHASE)

    def close_observation(self):
        """로컬 감시 자원만 닫는다. 프로세스 종료나 기록·소켓 해제는 하지 않는다."""
        with self._lock:
            if self.attempt is not None:
                self.attempt.close_identity()
                if self.attempt.process is not None and self.attempt.process.stdin is not None:
                    self.attempt.process.stdin.close()
                    self.attempt.process.stdin = None
            if self._registry_context is not None:
                self._registry_context.__exit__(None, None, None)
                self._registry_context = self.registry = None
