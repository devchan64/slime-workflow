"""독립 서버 기동 전 예약과 검증된 프로세스 신원 기록.

호출자는 소유자 전용 영속 SQLite와 그 디렉터리의 접근 권한·내구성을
보장해야 한다. DB에는 프로세스 식별 토큰이 있으므로 응답이나 로그로 내보내지
않는다. 이 모듈은 프로세스 시작, 자동 재시작 또는 기록 해제를 수행하지 않는다.
"""
import json
import os
import re
import sqlite3
import stat
import select
from pathlib import Path
from contextlib import ExitStack, contextmanager

from workflow.domains.hermes_agent.independent_handoff_verify import SandboxServerIdentity, recover_sandbox_identity
from workflow.domains.hermes_agent.independent_process import open_owned_hermes_process
from workflow.domains.hermes_agent.readonly_mcp_bridge import READONLY_BRIDGE_SOCKET_NAME


REGISTRY_STATE_EMPTY = 'not_reserved'
REGISTRY_STATE_STARTING = 'starting'
REGISTRY_STATE_OWNED = 'owned'
BEGIN_REGISTRY_WRITE = 'BEGIN IMMEDIATE'
PROCESS_IDENTIFIER_PATTERN = r'[0-9a-f]{32}'
SYSTEM_BOOT_ID_PATH = Path('/proc/sys/kernel/random/boot_id')
CURRENT_PID_NAMESPACE_PATH = '/proc/self/ns/pid'
LEADER_RECORD_FIELDS = {'worker_pgid', 'worker_start_token', 'worker_process_token', 'boot_id', 'pid_namespace'}


PROCESS_DIRECTORY_ROOT = '/proc'
PROCESS_STAT_FILE = 'stat'
PROCESS_ENVIRONMENT_FILE = 'environ'
PROCESS_TOKEN_PREFIX = b'SLIME_HERMES_PROCESS_TOKEN='
PROCESS_ENVIRONMENT_LIMIT = 1024 * 1024
PROCESS_EXIT_STATES = ('Z', 'X')
PROCESS_NAME_TERMINATOR = ') '
# /proc/<pid>/stat의 이름 뒤에 남는 필드는 상태(3번)부터 시작한다.
PROCESS_STATE_INDEX = 0
PROCESS_GROUP_INDEX = 2
PROCESS_SESSION_INDEX = 3
PROCESS_START_TIME_INDEX = 19


class ProcessRegistryConflict(ValueError):
    pass


def _validate_process_token(process_token):
    if not isinstance(process_token, str) or re.fullmatch(PROCESS_IDENTIFIER_PATTERN, process_token) is None:
        raise ValueError('Hermes 프로세스 토큰 형식 오류')


def _encode_registry_record(registry_record_data: dict) -> str:
    """재시도 때 저장 문자열을 직접 비교하므로 키 순서와 구분자를 고정한다."""
    return json.dumps(registry_record_data, sort_keys=True, separators=(',', ':'))


@contextmanager
def _hold_verified_leader(process_record):
    """DB 기록이 끝나거나 예외로 중단될 때까지 검증한 리더의 pidfd를 유지한다."""
    if not isinstance(process_record, dict) or set(process_record) != LEADER_RECORD_FIELDS:
        raise ValueError('Hermes 프로세스 기록 형식 오류')
    leader_process_descriptor = open_owned_hermes_process(process_record)
    if leader_process_descriptor is None:
        raise ValueError('Hermes 리더 신원을 확인할 수 없습니다.')
    try:
        yield
    finally:
        os.close(leader_process_descriptor)


def _validate_spawn_reservation(saved_launch_record, launch_id, process_record, current_process_json):
    if not saved_launch_record:
        raise ProcessRegistryConflict('기동 예약 또는 리더 신원이 일치하지 않습니다.')
    saved_launch_id, saved_launch_state, saved_process_json = saved_launch_record[:3]
    pending_leader_identity = saved_launch_record[3:]
    if (
        saved_launch_id != launch_id
        or saved_launch_state != REGISTRY_STATE_STARTING
        or saved_process_json not in (None, current_process_json)
    ):
        raise ProcessRegistryConflict('기동 예약 또는 리더 신원이 일치하지 않습니다.')
    if pending_leader_identity[0] is None:
        return
    current_leader_identity = (
        process_record['worker_process_token'], process_record['boot_id'], process_record['pid_namespace']
    )
    if pending_leader_identity != current_leader_identity:
        raise ProcessRegistryConflict('선행 예약의 리더 신원이 일치하지 않습니다.')


ENDPOINT_RECORD_FIELDS = {'device', 'inode', 'readonly_mcp', 'bridge_directory'}
BRIDGE_RECORD_FIELDS = {'device', 'inode', 'socket_device', 'socket_inode'}
ENDPOINT_STATE_RECORDED = 'recorded'
UPDATE_REGISTRY_ENDPOINT = 'UPDATE independent_process_registry SET endpoint_json=? WHERE singleton=1'


def _valid_file_identity(device_number, inode_number) -> bool:
    # JSON의 true와 false가 정수로 통과하지 않도록 정확한 타입을 검사한다.
    return type(device_number) is int and device_number >= 0 and type(inode_number) is int and inode_number > 0


def _valid_endpoint_record(saved_endpoint_data) -> bool:
    if not isinstance(saved_endpoint_data, dict) or set(saved_endpoint_data) != ENDPOINT_RECORD_FIELDS:
        return False
    if not _valid_file_identity(saved_endpoint_data['device'], saved_endpoint_data['inode']):
        return False
    saved_bridge_data = saved_endpoint_data['bridge_directory']
    if saved_endpoint_data['readonly_mcp'] is False:
        return saved_bridge_data is None
    return (
        saved_endpoint_data['readonly_mcp'] is True
        and isinstance(saved_bridge_data, dict)
        and set(saved_bridge_data) == BRIDGE_RECORD_FIELDS
        and _valid_file_identity(saved_bridge_data['device'], saved_bridge_data['inode'])
        and _valid_file_identity(saved_bridge_data['socket_device'], saved_bridge_data['socket_inode'])
    )


def _read_bridge_identity(readonly_mcp, bridge_directory) -> dict | None:
    from workflow.domains.hermes_agent.independent_rpc import validate_private_unix_socket

    if not readonly_mcp:
        if bridge_directory is not None:
            raise ValueError('비활성 MCP에 디렉터리를 기록할 수 없습니다.')
        return None
    if bridge_directory is None:
        raise ValueError('조회 MCP 디렉터리 신원이 필요합니다.')
    bridge_directory_path = Path(bridge_directory)
    bridge_directory_stat = bridge_directory_path.lstat()
    if (
        not stat.S_ISDIR(bridge_directory_stat.st_mode)
        or bridge_directory_stat.st_uid != os.geteuid()
        or stat.S_IMODE(bridge_directory_stat.st_mode) & 0o077
    ):
        raise ValueError('조회 MCP 디렉터리 권한 오류')
    bridge_socket_stat = validate_private_unix_socket(bridge_directory_path / READONLY_BRIDGE_SOCKET_NAME).lstat()
    return {
        'device': bridge_directory_stat.st_dev, 'inode': bridge_directory_stat.st_ino,
        'socket_device': bridge_socket_stat.st_dev, 'socket_inode': bridge_socket_stat.st_ino,
    }


def _require_unchanged_bridge(bridge_directory, saved_bridge_data):
    bridge_directory_path = Path(bridge_directory)
    current_directory_stat = bridge_directory_path.lstat()
    if (current_directory_stat.st_dev, current_directory_stat.st_ino) != (
        saved_bridge_data['device'], saved_bridge_data['inode']
    ):
        raise ProcessRegistryConflict('조회 MCP 디렉터리가 변경되었습니다.')
    current_socket_stat = (bridge_directory_path / READONLY_BRIDGE_SOCKET_NAME).lstat()
    if (current_socket_stat.st_dev, current_socket_stat.st_ino) != (
        saved_bridge_data['socket_device'], saved_bridge_data['socket_inode']
    ):
        raise ProcessRegistryConflict('조회 MCP 소켓이 변경되었습니다.')


def _read_leader_start_token(process_directory_entry, expected_token_entry: bytes) -> str | None:
    """무관한 항목만 제외한다. 읽기 실패나 크기 초과는 후보가 없다는 뜻이 아니므로 호출자에게 전달한다."""
    process_directory_name = process_directory_entry.name
    if not process_directory_name.isascii() or not process_directory_name.isdigit():
        return None
    candidate_process_id = int(process_directory_name)
    if candidate_process_id <= 1 or process_directory_entry.stat(follow_symlinks=False).st_uid != os.geteuid():
        return None

    candidate_process_directory = Path(process_directory_entry.path)
    # 프로세스 이름에도 괄호가 들어갈 수 있다. 마지막 닫는 괄호 뒤가 stat의 3번 필드다.
    process_stat_text = (candidate_process_directory / PROCESS_STAT_FILE).read_text()
    process_stat_fields = process_stat_text.rpartition(PROCESS_NAME_TERMINATOR)[2].split()
    if process_stat_fields[PROCESS_STATE_INDEX] in PROCESS_EXIT_STATES:
        return None
    if (
        int(process_stat_fields[PROCESS_GROUP_INDEX]) != candidate_process_id
        or int(process_stat_fields[PROCESS_SESSION_INDEX]) != candidate_process_id
    ):
        return None

    with open(candidate_process_directory / PROCESS_ENVIRONMENT_FILE, 'rb') as process_environment_stream:
        process_environment_data = process_environment_stream.read(PROCESS_ENVIRONMENT_LIMIT + 1)
    if len(process_environment_data) > PROCESS_ENVIRONMENT_LIMIT:
        raise ValueError('Hermes 리더의 환경 크기 제한을 초과했습니다.')
    if expected_token_entry not in process_environment_data.split(b'\0'):
        return None
    return process_stat_fields[PROCESS_START_TIME_INDEX]  # stat의 22번 필드인 시작 시각


def _find_unique_leader(pending_process_token, pending_boot_id, pending_pid_namespace):
    """일치하는 리더가 하나이고 탐색 종료 시점에도 살아 있을 때만 pidfd 소유권을 넘긴다."""
    expected_token_entry = PROCESS_TOKEN_PREFIX + pending_process_token.encode('ascii')
    with os.scandir(PROCESS_DIRECTORY_ROOT) as process_directory_iterator:
        process_directory_entries = list(process_directory_iterator)

    verified_leader_candidate = None
    with ExitStack() as candidate_descriptor_cleanup:
        for process_directory_entry in process_directory_entries:
            try:
                leader_start_token = _read_leader_start_token(process_directory_entry, expected_token_entry)
                if leader_start_token is None:
                    continue
                candidate_process_record = {
                    'worker_pgid': int(process_directory_entry.name),
                    'worker_start_token': leader_start_token,
                    'worker_process_token': pending_process_token,
                    'boot_id': pending_boot_id,
                    'pid_namespace': pending_pid_namespace,
                }
                candidate_process_descriptor = open_owned_hermes_process(candidate_process_record)
            except (FileNotFoundError, ProcessLookupError):
                continue
            if candidate_process_descriptor is None:
                return None
            candidate_descriptor_cleanup.callback(os.close, candidate_process_descriptor)
            if verified_leader_candidate is not None:
                return None
            verified_leader_candidate = candidate_process_record, candidate_process_descriptor

        if verified_leader_candidate is None:
            return None
        _, leader_process_descriptor = verified_leader_candidate
        if select.select([leader_process_descriptor], [], [], 0)[0]:
            return None
        candidate_descriptor_cleanup.pop_all()
        return verified_leader_candidate


def _private_directory(fd):
    info = os.fstat(fd)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError('Hermes 상태 디렉터리는 소유자 전용이어야 합니다.')


def _private_file(fd):
    info = os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) & 0o077 or info.st_nlink != 1):
        raise ValueError('Hermes 상태 파일 권한 또는 형식 오류')
    return info


def observe_private_process_registry(root):
    """고정된 기존 저장소만 읽는다. 부재·확인 실패는 재기동 허가가 아니다."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    root_fd = state_fd = file_fd = db = None
    result = {'state': 'unconfirmed', 'process_identity': 'unconfirmed', 'restart_safe': False}
    try:
        root_fd = os.open(root, flags)
        _private_directory(root_fd)
        state_fd = os.open('state', flags, dir_fd=root_fd)
        _private_directory(state_fd)
        file_fd = os.open('process.sqlite3', os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=state_fd)
        info = _private_file(file_fd)
        header = os.pread(file_fd, 100, 0)
        if len(header) != 100 or header[:16] != b'SQLite format 3\x00' or header[18:20] != b'\x01\x01':
            return result
        db = sqlite3.connect(f'file:/proc/self/fd/{state_fd}/process.sqlite3?mode=ro', uri=True, timeout=1)
        current = os.stat('process.sqlite3', dir_fd=state_fd, follow_symlinks=False)
        if (info.st_dev, info.st_ino) != (current.st_dev, current.st_ino):
            return result
        db.execute('PRAGMA query_only=ON')
        row = db.execute('SELECT state, process_json, sandbox_json FROM independent_process_registry WHERE singleton=1').fetchone()
        if row is None:
            return {'state': REGISTRY_STATE_EMPTY, 'process_identity': 'unconfirmed', 'restart_safe': False}
        if row[0] == REGISTRY_STATE_STARTING:
            if row[1] is not None:
                leader_fd = open_owned_hermes_process(json.loads(row[1]))
                if leader_fd is not None:
                    os.close(leader_fd)
                    return {'state': REGISTRY_STATE_STARTING, 'process_identity': 'leader_observed_live', 'restart_safe': False}
            return {'state': REGISTRY_STATE_STARTING, 'process_identity': 'unconfirmed', 'restart_safe': False}
        if row[0] != REGISTRY_STATE_OWNED:
            return result
        record, sandbox = json.loads(row[1]), json.loads(row[2])
        proof = recover_sandbox_identity(record, sandbox)
        if proof is None:
            return {'state': REGISTRY_STATE_OWNED, 'process_identity': 'unconfirmed', 'restart_safe': False}
        proof.close()
        return {'state': REGISTRY_STATE_OWNED, 'process_identity': 'observed_live', 'restart_safe': False}
    except FileNotFoundError:
        return {'state': 'not_recorded', 'process_identity': 'unconfirmed', 'restart_safe': False}
    except (OSError, ValueError, TypeError, sqlite3.Error):
        return result
    finally:
        if db is not None:
            db.close()
        for descriptor in (file_fd, state_fd, root_fd):
            if descriptor is not None:
                os.close(descriptor)


@contextmanager
def open_private_process_registry(root):
    """소유자 전용 운영 루트의 고정 경로에서 내구성 있는 기록 저장소를 연다.

    root의 상위 조상과 같은 UID의 다른 프로세스는 호출자가 신뢰해야 한다.
    파일 접근 확인은 SQLite의 모든 파일 교체 경합을 막지 못한다. 운영
    게이트웨이의 수명·프로세스 직렬화 및 백업 정책은 별도로 필요하다.
    """
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    root_fd = os.open(root, flags)
    state_fd = file_fd = None
    db = None
    try:
        _private_directory(root_fd)
        try:
            os.mkdir('state', 0o700, dir_fd=root_fd)
            os.fsync(root_fd)
        except FileExistsError:
            pass
        state_fd = os.open('state', flags, dir_fd=root_fd)
        _private_directory(state_fd)
        created = False
        try:
            file_fd = os.open('process.sqlite3', os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                              0o600, dir_fd=state_fd)
            created = True
        except FileExistsError:
            file_fd = os.open('process.sqlite3', os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=state_fd)
        info = _private_file(file_fd)
        if created:
            os.fsync(file_fd)
            os.fsync(state_fd)
        # 감독기가 HTTP 작업 스레드 사이에서 이동할 수 있다. 호출자가 연결을 직렬화한다.
        db = sqlite3.connect(f'/proc/self/fd/{state_fd}/process.sqlite3', timeout=10, check_same_thread=False)
        current = os.stat('process.sqlite3', dir_fd=state_fd, follow_symlinks=False)
        if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
            raise ValueError('Hermes 상태 파일이 변경되었습니다.')
        mode = db.execute('PRAGMA journal_mode=DELETE').fetchone()
        if not mode or mode[0].lower() != 'delete':
            raise ValueError('Hermes 상태 기록 저널을 확인할 수 없습니다.')
        db.execute('PRAGMA synchronous=FULL')
        if db.execute('PRAGMA synchronous').fetchone()[0] != 2:
            raise ValueError('Hermes 상태 기록 동기화를 확인할 수 없습니다.')
        yield IndependentProcessRegistry(db)
    finally:
        if db is not None:
            db.close()
        if file_fd is not None:
            os.close(file_fd)
        if state_fd is not None:
            os.close(state_fd)
        os.close(root_fd)


class IndependentProcessRegistry:
    def __init__(self, db):
        self.db = db
        with self.db:
            self.db.execute(BEGIN_REGISTRY_WRITE)
            self.db.execute('''CREATE TABLE IF NOT EXISTS independent_process_registry (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                launch_id TEXT NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('starting', 'owned')),
                process_json TEXT, sandbox_json TEXT
            )''')
            columns = {row[1] for row in self.db.execute('PRAGMA table_info(independent_process_registry)')}
            for name in ('pending_token', 'pending_boot_id', 'pending_namespace', 'endpoint_json', 'runtime_json'):
                if name not in columns:
                    self.db.execute(f'ALTER TABLE independent_process_registry ADD COLUMN {name} TEXT')

    @staticmethod
    def _launch_id(value):
        if not isinstance(value, str) or re.fullmatch(PROCESS_IDENTIFIER_PATTERN, value) is None:
            raise ValueError('Hermes 기동 ID 형식 오류')

    def reserve(self, launch_id, *, process_token=None, runtime_binding=None):
        """프로세스 생성 전에 예약한다. 미확인 기동이 남아 있으면 기존 기록을 보존한다."""
        self._launch_id(launch_id)
        if process_token is not None:
            _validate_process_token(process_token)
        saved_runtime_json = None
        if runtime_binding is not None:
            self._validate_runtime_binding(runtime_binding)
            saved_runtime_json = _encode_registry_record(runtime_binding)

        pending_boot_id = pending_pid_namespace = None
        if process_token is not None:
            pending_boot_id = SYSTEM_BOOT_ID_PATH.read_text().strip()
            pending_pid_namespace = os.readlink(CURRENT_PID_NAMESPACE_PATH)

        with self.db:
            self.db.execute(BEGIN_REGISTRY_WRITE)
            existing_launch_record = self.db.execute(
                'SELECT 1 FROM independent_process_registry WHERE singleton=1'
            ).fetchone()
            if existing_launch_record:
                raise ProcessRegistryConflict('기존 Hermes 기동 결과가 확인되지 않아 새 기동을 막습니다.')
            self.db.execute(
                """INSERT INTO independent_process_registry (
                    singleton, launch_id, state, pending_token, pending_boot_id, pending_namespace, runtime_json
                ) VALUES (1, ?, ?, ?, ?, ?, ?)""",
                (launch_id, REGISTRY_STATE_STARTING, process_token, pending_boot_id, pending_pid_namespace, saved_runtime_json),
            )
        return {'state': REGISTRY_STATE_STARTING}

    @staticmethod
    def _validate_runtime_binding(value):
        keys = {'revision', 'runtime_path', 'runtime_device', 'runtime_inode',
                'environment_path', 'environment_device', 'environment_inode'}
        if (not isinstance(value, dict) or set(value) != keys
                or not isinstance(value['revision'], str) or not re.fullmatch(r'[0-9a-f]{40}', value['revision'])
                or any(not isinstance(value[key], str) or not Path(value[key]).is_absolute()
                       for key in ('runtime_path', 'environment_path'))
                or any(type(value[key]) is not int or value[key] < 0
                       for key in ('runtime_device', 'runtime_inode', 'environment_device', 'environment_inode'))):
            raise ValueError('Hermes 실행본 신원 기록 형식 오류')

    def require_runtime_binding(self, launch_id, expected):
        """기록된 기동과 실행본 디렉터리 신원을 확인한다."""
        self._launch_id(launch_id)
        self._validate_runtime_binding(expected)
        row = self.db.execute('SELECT launch_id, runtime_json FROM independent_process_registry WHERE singleton=1').fetchone()
        try:
            actual = json.loads(row[1]) if row and row[1] else None
        except (ValueError, TypeError):
            actual = None
        if not row or row[0] != launch_id or actual != expected:
            raise ProcessRegistryConflict('기동된 Hermes 실행본 신원이 다르거나 확인되지 않습니다.')
        return True

    def record_spawn(self, launch_id, process_record):
        """핸드오프 전 리더를 기록한다. 같은 리더의 재시도만 허용하며 서버 준비를 뜻하지 않는다."""
        self._launch_id(launch_id)
        with _hold_verified_leader(process_record):
            current_process_json = _encode_registry_record(process_record)
            with self.db:
                self.db.execute(BEGIN_REGISTRY_WRITE)
                saved_launch_record = self.db.execute(
                    """SELECT launch_id, state, process_json, pending_token, pending_boot_id, pending_namespace
                       FROM independent_process_registry WHERE singleton=1"""
                ).fetchone()
                _validate_spawn_reservation(saved_launch_record, launch_id, process_record, current_process_json)
                self.db.execute(
                    'UPDATE independent_process_registry SET process_json=? WHERE singleton=1', (current_process_json,)
                )
        return {'state': REGISTRY_STATE_STARTING, 'leader_recorded': True}

    def register(self, launch_id, process_record, proof):
        """인증된 핸드오프를 등록한다. 리더와 서버가 모두 같을 때만 중복 등록으로 응답한다."""
        self._launch_id(launch_id)
        if not isinstance(proof, SandboxServerIdentity) or not isinstance(process_record, dict):
            raise ValueError('Hermes 프로세스 신원 오류')
        with _hold_verified_leader(process_record):
            server_process_descriptor = proof.open_server_pidfd(process_record['worker_pgid'])
            try:
                sandbox_recovery_record = proof.recovery_record()
                return self._register_verified_identity(
                    launch_id, _encode_registry_record(process_record), _encode_registry_record(sandbox_recovery_record)
                )
            finally:
                if server_process_descriptor is not None:
                    os.close(server_process_descriptor)

    def _register_verified_identity(self, launch_id, current_process_json, current_sandbox_json):
        """두 프로세스의 신원을 고정한 동안 예약 대조와 소유 상태 전환을 한 트랜잭션에서 처리한다."""
        with self.db:
            self.db.execute(BEGIN_REGISTRY_WRITE)
            saved_launch_record = self.db.execute(
                """SELECT launch_id, state, process_json, sandbox_json
                   FROM independent_process_registry WHERE singleton=1"""
            ).fetchone()
            if not saved_launch_record or saved_launch_record[0] != launch_id:
                raise ProcessRegistryConflict('현재 기동 예약과 일치하지 않습니다.')
            _, saved_launch_state, saved_process_json, saved_sandbox_json = saved_launch_record
            if saved_launch_state == REGISTRY_STATE_OWNED:
                if saved_process_json != current_process_json or saved_sandbox_json != current_sandbox_json:
                    raise ProcessRegistryConflict('이미 등록된 서버 신원이 다릅니다.')
                return {'state': REGISTRY_STATE_OWNED, 'duplicate': True}
            if saved_launch_state != REGISTRY_STATE_STARTING or saved_process_json != current_process_json:
                raise ProcessRegistryConflict('핸드오프 전 기록한 리더와 일치하지 않습니다.')
            self.db.execute(
                """UPDATE independent_process_registry SET state=?, process_json=?, sandbox_json=?
                   WHERE singleton=1 AND state=?""",
                (REGISTRY_STATE_OWNED, current_process_json, current_sandbox_json, REGISTRY_STATE_STARTING),
            )
        return {'state': REGISTRY_STATE_OWNED, 'duplicate': False}

    def status(self):
        row = self.db.execute('SELECT state FROM independent_process_registry WHERE singleton=1').fetchone()
        return {'state': REGISTRY_STATE_EMPTY if row is None else row[0], 'restart_safe': False}

    def _owned_endpoint_json(self, launch_id, expected_process_binding) -> str | None:
        """쓰기 트랜잭션 안에서 소유권을 대조한다. 아직 기록하지 않은 엔드포인트만 None이다."""
        saved_owner_record = self.db.execute(
            """SELECT launch_id, state, sandbox_json, endpoint_json
               FROM independent_process_registry WHERE singleton=1"""
        ).fetchone()
        if not saved_owner_record or saved_owner_record[:2] != (launch_id, REGISTRY_STATE_OWNED):
            raise ProcessRegistryConflict('기동 세대 또는 소켓 기록이 일치하지 않습니다.')
        try:
            saved_sandbox_data = json.loads(saved_owner_record[2])
        except (ValueError, TypeError):
            raise ProcessRegistryConflict('기존 서버 신원 기록 오류') from None
        if not isinstance(saved_sandbox_data, dict) or saved_sandbox_data.get('binding') != expected_process_binding:
            raise ProcessRegistryConflict('등록된 서버 신원이 다릅니다.')
        return saved_owner_record[3]

    def record_endpoint(self, launch_id, path, proof, *, readonly_mcp, bridge_directory=None):
        """소유 서버의 소켓 신원을 기록한다. 동일한 기록만 재시도할 수 있으며 연결 상대는 별도로 검증한다."""
        from workflow.domains.hermes_agent.independent_rpc import validate_private_unix_socket

        self._launch_id(launch_id)
        if type(readonly_mcp) is not bool or not isinstance(proof, SandboxServerIdentity):
            raise ValueError('Hermes 소켓 기록 형식 오류')
        rpc_socket_path = validate_private_unix_socket(path)
        rpc_socket_stat = rpc_socket_path.lstat()
        expected_process_binding = proof.binding()
        saved_bridge_data = _read_bridge_identity(readonly_mcp, bridge_directory)
        current_endpoint_json = _encode_registry_record({
            'device': rpc_socket_stat.st_dev, 'inode': rpc_socket_stat.st_ino,
            'readonly_mcp': readonly_mcp, 'bridge_directory': saved_bridge_data,
        })
        with self.db:
            self.db.execute(BEGIN_REGISTRY_WRITE)
            if self._owned_endpoint_json(launch_id, expected_process_binding) not in (None, current_endpoint_json):
                raise ProcessRegistryConflict('기동 세대 또는 소켓 기록이 일치하지 않습니다.')
            current_socket_stat = rpc_socket_path.lstat()
            if (
                (current_socket_stat.st_dev, current_socket_stat.st_ino) != (rpc_socket_stat.st_dev, rpc_socket_stat.st_ino)
                or proof.binding() != expected_process_binding
            ):
                raise ProcessRegistryConflict('Hermes 소켓 또는 프로세스가 변경되었습니다.')
            if saved_bridge_data is not None:
                _require_unchanged_bridge(bridge_directory, saved_bridge_data)
            self.db.execute(UPDATE_REGISTRY_ENDPOINT, (current_endpoint_json,))
        return {'state': ENDPOINT_STATE_RECORDED}

    def recover_with_endpoint(self):
        """소유 기동의 기록이 유효할 때만 신원 증명을 연다. 반환된 증명은 호출자가 닫는다."""
        saved_launch_record = self.db.execute(
            """SELECT launch_id, state, process_json, sandbox_json, endpoint_json
               FROM independent_process_registry WHERE singleton=1"""
        ).fetchone()
        if not saved_launch_record or saved_launch_record[1] != REGISTRY_STATE_OWNED:
            return None
        saved_launch_id, _, saved_process_json, saved_sandbox_json, saved_endpoint_json = saved_launch_record
        try:
            self._launch_id(saved_launch_id)
            saved_process_record = json.loads(saved_process_json)
            saved_sandbox_data = json.loads(saved_sandbox_json)
            saved_endpoint_data = json.loads(saved_endpoint_json)
        except (ValueError, TypeError):
            return None
        if not _valid_endpoint_record(saved_endpoint_data):
            return None
        process_identity_proof = recover_sandbox_identity(saved_process_record, saved_sandbox_data)
        if process_identity_proof is None:
            return None
        return saved_launch_id, saved_process_record, process_identity_proof, saved_endpoint_data

    def update_bridge_socket(self, launch_id, previous, bridge_path, proof):
        """호출자가 브리지 잠금을 보유한 동안 같은 디렉터리의 교체 소켓 신원만 갱신한다."""
        from workflow.domains.hermes_agent.independent_rpc import validate_private_unix_socket

        self._launch_id(launch_id)
        if not isinstance(proof, SandboxServerIdentity) or not isinstance(previous, dict):
            raise ValueError('조회 MCP 교체 신원 오류')
        bridge_socket_path = validate_private_unix_socket(bridge_path)
        bridge_socket_stat = bridge_socket_path.lstat()
        bridge_directory_stat = bridge_socket_path.parent.lstat()
        expected_process_binding = proof.binding()
        with self.db:
            self.db.execute(BEGIN_REGISTRY_WRITE)
            saved_endpoint_json = self._owned_endpoint_json(launch_id, expected_process_binding)
            try:
                saved_endpoint_data = json.loads(saved_endpoint_json)
            except (ValueError, TypeError):
                raise ProcessRegistryConflict('기존 조회 MCP 기록 오류') from None
            previous_bridge_data = previous.get('bridge_directory')
            if (
                saved_endpoint_data != previous
                or not isinstance(previous_bridge_data, dict)
                or (bridge_directory_stat.st_dev, bridge_directory_stat.st_ino)
                != (previous_bridge_data['device'], previous_bridge_data['inode'])
                or proof.binding() != expected_process_binding
            ):
                raise ProcessRegistryConflict('조회 MCP 교체 대상이 변경되었습니다.')
            updated_endpoint_data = dict(previous)
            updated_endpoint_data['bridge_directory'] = {
                **previous_bridge_data, 'socket_device': bridge_socket_stat.st_dev, 'socket_inode': bridge_socket_stat.st_ino
            }
            self.db.execute(UPDATE_REGISTRY_ENDPOINT, (_encode_registry_record(updated_endpoint_data),))
        return {'state': ENDPOINT_STATE_RECORDED}

    def recover(self):
        """내부 호출용: 저장된 신원의 pidfd를 다시 연다. 실패는 None이다."""
        row = self.db.execute('SELECT state, process_json, sandbox_json FROM independent_process_registry WHERE singleton=1').fetchone()
        if row is None or row[0] != REGISTRY_STATE_OWNED:
            return None
        try:
            record, sandbox = json.loads(row[1]), json.loads(row[2])
        except (TypeError, ValueError):
            return None
        proof = recover_sandbox_identity(record, sandbox)
        return None if proof is None else (record, proof)

    def recover_starting_leader(self):
        """기동 중 기록된 리더를 재검증한다. 반환한 pidfd는 호출자가 닫으며 서버 소유를 보증하지 않는다."""
        saved_launch_record = self.db.execute(
            'SELECT state, process_json FROM independent_process_registry WHERE singleton=1'
        ).fetchone()
        if saved_launch_record is None or saved_launch_record[0] != REGISTRY_STATE_STARTING:
            return None
        saved_process_json = saved_launch_record[1]
        if saved_process_json is None:
            return None
        try:
            saved_process_record = json.loads(saved_process_json)
        except (TypeError, ValueError):
            return None
        leader_process_descriptor = open_owned_hermes_process(saved_process_record)
        if leader_process_descriptor is None:
            return None
        return saved_process_record, leader_process_descriptor

    def find_unrecorded_leader(self):
        """선행 토큰과 일치하는 보이는 리더 후보를 찾는다. 확인 불가는 None이다.

        신뢰된 동일 UID와 /proc 가시성이 전제다. 숨겨진 프로세스를 포함한
        유일성, 프로세스 부재, 서버 신원, 정리 완료 또는 새 기동 허가를
        증명하지 않으며 자동으로 기록하거나 신호를 보내지 않는다.
        반환 pidfd는 호출자가 닫아야 한다.
        """
        saved_launch_record = self.db.execute(
            """SELECT state, process_json, pending_token, pending_boot_id, pending_namespace
               FROM independent_process_registry WHERE singleton=1"""
        ).fetchone()
        if not saved_launch_record or saved_launch_record[:2] != (REGISTRY_STATE_STARTING, None):
            return None
        pending_process_token, pending_boot_id, pending_pid_namespace = saved_launch_record[2:]
        try:
            _validate_process_token(pending_process_token)
            if SYSTEM_BOOT_ID_PATH.read_text().strip() != pending_boot_id:
                return None
            if os.readlink(CURRENT_PID_NAMESPACE_PATH) != pending_pid_namespace:
                return None
            return _find_unique_leader(pending_process_token, pending_boot_id, pending_pid_namespace)
        except (OSError, ValueError, IndexError):
            return None
