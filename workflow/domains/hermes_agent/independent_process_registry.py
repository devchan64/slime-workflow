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
from contextlib import contextmanager

from workflow.domains.hermes_agent.independent_handoff_verify import SandboxServerIdentity, recover_sandbox_identity
from workflow.domains.hermes_agent.independent_process import open_owned_hermes_process


class ProcessRegistryConflict(ValueError):
    pass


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
            return {'state': 'not_reserved', 'process_identity': 'unconfirmed', 'restart_safe': False}
        if row[0] == 'starting':
            if row[1] is not None:
                leader_fd = open_owned_hermes_process(json.loads(row[1]))
                if leader_fd is not None:
                    os.close(leader_fd)
                    return {'state': 'starting', 'process_identity': 'leader_observed_live', 'restart_safe': False}
            return {'state': 'starting', 'process_identity': 'unconfirmed', 'restart_safe': False}
        if row[0] != 'owned':
            return result
        record, sandbox = json.loads(row[1]), json.loads(row[2])
        proof = recover_sandbox_identity(record, sandbox)
        if proof is None:
            return {'state': 'owned', 'process_identity': 'unconfirmed', 'restart_safe': False}
        proof.close()
        return {'state': 'owned', 'process_identity': 'observed_live', 'restart_safe': False}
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
            self.db.execute('BEGIN IMMEDIATE')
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
        if not isinstance(value, str) or re.fullmatch(r'[0-9a-f]{32}', value) is None:
            raise ValueError('Hermes 기동 ID 형식 오류')

    def reserve(self, launch_id, *, process_token=None, runtime_binding=None):
        """외부 프로세스를 만들기 전에 한 번 기록한다. 기존 기록은 덮어쓰지 않는다."""
        self._launch_id(launch_id)
        if process_token is not None and (not isinstance(process_token, str)
                                          or re.fullmatch(r'[0-9a-f]{32}', process_token) is None):
            raise ValueError('Hermes 프로세스 토큰 형식 오류')
        if runtime_binding is not None:
            self._validate_runtime_binding(runtime_binding)
        runtime_json = (json.dumps(runtime_binding, sort_keys=True, separators=(',', ':'))
                        if runtime_binding is not None else None)
        boot_id = Path('/proc/sys/kernel/random/boot_id').read_text().strip() if process_token is not None else None
        namespace = os.readlink('/proc/self/ns/pid') if process_token is not None else None
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            existing = self.db.execute('SELECT launch_id, state FROM independent_process_registry WHERE singleton=1').fetchone()
            if existing:
                raise ProcessRegistryConflict('기존 Hermes 기동 결과가 확인되지 않아 새 기동을 막습니다.')
            self.db.execute("INSERT INTO independent_process_registry (singleton, launch_id, state, process_json, sandbox_json, pending_token, pending_boot_id, pending_namespace, runtime_json) VALUES (1, ?, 'starting', NULL, NULL, ?, ?, ?, ?)",
                            (launch_id, process_token, boot_id, namespace, runtime_json))
        return {'state': 'starting'}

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
        """핸드오프 전에 소유 리더를 영속화한다. 서버 준비를 뜻하지 않는다."""
        self._launch_id(launch_id)
        keys = {'worker_pgid', 'worker_start_token', 'worker_process_token', 'boot_id', 'pid_namespace'}
        if not isinstance(process_record, dict) or set(process_record) != keys:
            raise ValueError('Hermes 프로세스 기록 형식 오류')
        fd = open_owned_hermes_process(process_record)
        if fd is None:
            raise ValueError('Hermes 리더 신원을 확인할 수 없습니다.')
        try:
            value = json.dumps(process_record, sort_keys=True, separators=(',', ':'))
            with self.db:
                self.db.execute('BEGIN IMMEDIATE')
                row = self.db.execute('SELECT launch_id, state, process_json, pending_token, pending_boot_id, pending_namespace FROM independent_process_registry WHERE singleton=1').fetchone()
                if row is None or row[0] != launch_id or row[1] != 'starting' or row[2] not in (None, value):
                    raise ProcessRegistryConflict('기동 예약 또는 리더 신원이 일치하지 않습니다.')
                if row[3] is not None and (row[3], row[4], row[5]) != (process_record['worker_process_token'], process_record['boot_id'], process_record['pid_namespace']):
                    raise ProcessRegistryConflict('선행 예약의 리더 신원이 일치하지 않습니다.')
                self.db.execute('UPDATE independent_process_registry SET process_json=? WHERE singleton=1', (value,))
            return {'state': 'starting', 'leader_recorded': True}
        finally:
            os.close(fd)

    def register(self, launch_id, process_record, proof):
        """인증된 핸드오프 신원을 예약에 연결한다. 준비·작업 부재 증거는 아니다."""
        self._launch_id(launch_id)
        if not isinstance(proof, SandboxServerIdentity) or not isinstance(process_record, dict):
            raise ValueError('Hermes 프로세스 신원 오류')
        keys = {'worker_pgid', 'worker_start_token', 'worker_process_token', 'boot_id', 'pid_namespace'}
        if set(process_record) != keys:
            raise ValueError('Hermes 프로세스 기록 형식 오류')
        leader_fd = open_owned_hermes_process(process_record)
        if leader_fd is None:
            raise ValueError('Hermes 리더 신원을 확인할 수 없습니다.')
        server_fd = None
        try:
            server_fd = proof.open_server_pidfd(process_record['worker_pgid'])
            sandbox = proof.recovery_record()
            process_json = json.dumps(process_record, sort_keys=True, separators=(',', ':'))
            sandbox_json = json.dumps(sandbox, sort_keys=True, separators=(',', ':'))
            with self.db:
                self.db.execute('BEGIN IMMEDIATE')
                row = self.db.execute('SELECT launch_id, state, process_json, sandbox_json FROM independent_process_registry WHERE singleton=1').fetchone()
                if row is None or row[0] != launch_id:
                    raise ProcessRegistryConflict('현재 기동 예약과 일치하지 않습니다.')
                if row[1] == 'owned':
                    if row[2:] != (process_json, sandbox_json):
                        raise ProcessRegistryConflict('이미 등록된 서버 신원이 다릅니다.')
                    return {'state': 'owned', 'duplicate': True}
                if row[2] != process_json:
                    raise ProcessRegistryConflict('핸드오프 전 기록한 리더와 일치하지 않습니다.')
                self.db.execute("UPDATE independent_process_registry SET state='owned', process_json=?, sandbox_json=? WHERE singleton=1 AND state='starting'", (process_json, sandbox_json))
            return {'state': 'owned', 'duplicate': False}
        finally:
            if server_fd is not None:
                os.close(server_fd)
            os.close(leader_fd)

    def status(self):
        row = self.db.execute('SELECT state FROM independent_process_registry WHERE singleton=1').fetchone()
        return {'state': 'not_reserved' if row is None else row[0], 'restart_safe': False}

    def record_endpoint(self, launch_id, path, proof, *, readonly_mcp, bridge_directory=None):
        """확인된 서버 세대의 소켓 경로 신원을 기록한다. 연결 상대 증명은 별도다."""
        from workflow.domains.hermes_agent.independent_rpc import validate_private_unix_socket
        self._launch_id(launch_id)
        if type(readonly_mcp) is not bool or not isinstance(proof, SandboxServerIdentity):
            raise ValueError('Hermes 소켓 기록 형식 오류')
        path = validate_private_unix_socket(path)
        info = path.lstat()
        binding = proof.binding()
        if readonly_mcp:
            if bridge_directory is None:
                raise ValueError('조회 MCP 디렉터리 신원이 필요합니다.')
            bridge_info = Path(bridge_directory).lstat()
            if (not stat.S_ISDIR(bridge_info.st_mode) or bridge_info.st_uid != os.geteuid()
                    or stat.S_IMODE(bridge_info.st_mode) & 0o077):
                raise ValueError('조회 MCP 디렉터리 권한 오류')
            bridge_socket = validate_private_unix_socket(Path(bridge_directory) / 'slime-readonly.sock').lstat()
            bridge = {'device': bridge_info.st_dev, 'inode': bridge_info.st_ino,
                      'socket_device': bridge_socket.st_dev, 'socket_inode': bridge_socket.st_ino}
        else:
            if bridge_directory is not None:
                raise ValueError('비활성 MCP에 디렉터리를 기록할 수 없습니다.')
            bridge = None
        endpoint = {'device': info.st_dev, 'inode': info.st_ino, 'readonly_mcp': readonly_mcp, 'bridge_directory': bridge}
        encoded = json.dumps(endpoint, sort_keys=True, separators=(',', ':'))
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.db.execute('SELECT launch_id, state, sandbox_json, endpoint_json FROM independent_process_registry WHERE singleton=1').fetchone()
            try:
                sandbox = json.loads(row[2]) if row else None
            except (ValueError, TypeError):
                sandbox = None
            if (not row or row[:2] != (launch_id, 'owned') or not isinstance(sandbox, dict)
                    or sandbox.get('binding') != binding or row[3] not in (None, encoded)):
                raise ProcessRegistryConflict('기동 세대 또는 소켓 기록이 일치하지 않습니다.')
            current = path.lstat()
            if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino) or proof.binding() != binding:
                raise ProcessRegistryConflict('Hermes 소켓 또는 프로세스가 변경되었습니다.')
            if readonly_mcp:
                current_bridge = Path(bridge_directory).lstat()
                if (current_bridge.st_dev, current_bridge.st_ino) != (bridge_info.st_dev, bridge_info.st_ino):
                    raise ProcessRegistryConflict('조회 MCP 디렉터리가 변경되었습니다.')
                current_socket = (Path(bridge_directory) / 'slime-readonly.sock').lstat()
                if (current_socket.st_dev, current_socket.st_ino) != (bridge_socket.st_dev, bridge_socket.st_ino):
                    raise ProcessRegistryConflict('조회 MCP 소켓이 변경되었습니다.')
            self.db.execute('UPDATE independent_process_registry SET endpoint_json=? WHERE singleton=1', (encoded,))
        return {'state': 'recorded'}

    def recover_with_endpoint(self):
        """내부 호출용: 기록된 기동 ID·프로세스·소켓 신원을 함께 읽는다."""
        row = self.db.execute('SELECT launch_id, state, process_json, sandbox_json, endpoint_json FROM independent_process_registry WHERE singleton=1').fetchone()
        if row is None or row[1] != 'owned':
            return None
        try:
            self._launch_id(row[0])
            record, sandbox, endpoint = (json.loads(value) for value in row[2:])
            if (not isinstance(endpoint, dict) or set(endpoint) != {'device', 'inode', 'readonly_mcp', 'bridge_directory'}
                    or type(endpoint['device']) is not int or endpoint['device'] < 0
                    or type(endpoint['inode']) is not int or endpoint['inode'] <= 0
                    or type(endpoint['readonly_mcp']) is not bool):
                return None
            bridge = endpoint['bridge_directory']
            if endpoint['readonly_mcp']:
                if (not isinstance(bridge, dict) or set(bridge) != {'device', 'inode', 'socket_device', 'socket_inode'}
                        or type(bridge['device']) is not int or bridge['device'] < 0
                        or type(bridge['inode']) is not int or bridge['inode'] <= 0
                        or type(bridge['socket_device']) is not int or bridge['socket_device'] < 0
                        or type(bridge['socket_inode']) is not int or bridge['socket_inode'] <= 0):
                    return None
            elif bridge is not None:
                return None
        except (ValueError, TypeError):
            return None
        proof = recover_sandbox_identity(record, sandbox)
        return None if proof is None else (row[0], record, proof, endpoint)

    def update_bridge_socket(self, launch_id, previous, bridge_path, proof):
        """검증된 세대에서 브리지 교체 신원만 기록한다. 잠금은 호출자가 보유한다."""
        from workflow.domains.hermes_agent.independent_rpc import validate_private_unix_socket
        self._launch_id(launch_id)
        if not isinstance(proof, SandboxServerIdentity) or not isinstance(previous, dict):
            raise ValueError('조회 MCP 교체 신원 오류')
        path = validate_private_unix_socket(bridge_path)
        info, directory = path.lstat(), path.parent.lstat()
        binding = proof.binding()
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row = self.db.execute('SELECT launch_id, state, sandbox_json, endpoint_json FROM independent_process_registry WHERE singleton=1').fetchone()
            try:
                sandbox = json.loads(row[2]) if row else None
                stored = json.loads(row[3]) if row else None
            except (ValueError, TypeError):
                raise ProcessRegistryConflict('기존 조회 MCP 기록 오류') from None
            bridge = previous.get('bridge_directory')
            if (not row or row[:2] != (launch_id, 'owned') or not isinstance(sandbox, dict) or sandbox.get('binding') != binding
                    or stored != previous or not isinstance(bridge, dict)
                    or (directory.st_dev, directory.st_ino) != (bridge['device'], bridge['inode'])
                    or proof.binding() != binding):
                raise ProcessRegistryConflict('조회 MCP 교체 대상이 변경되었습니다.')
            updated = dict(previous)
            updated['bridge_directory'] = {**bridge, 'socket_device': info.st_dev, 'socket_inode': info.st_ino}
            self.db.execute('UPDATE independent_process_registry SET endpoint_json=? WHERE singleton=1',
                            (json.dumps(updated, sort_keys=True, separators=(',', ':')),))
        return {'state': 'recorded'}

    def recover(self):
        """내부 호출용: 저장된 신원의 pidfd를 다시 연다. 실패는 None이다."""
        row = self.db.execute('SELECT state, process_json, sandbox_json FROM independent_process_registry WHERE singleton=1').fetchone()
        if row is None or row[0] != 'owned':
            return None
        try:
            record, sandbox = json.loads(row[1]), json.loads(row[2])
        except (TypeError, ValueError):
            return None
        proof = recover_sandbox_identity(record, sandbox)
        return None if proof is None else (record, proof)

    def recover_starting_leader(self):
        """미완료 기동의 리더만 확인한다. 서버 소유·재기동 허가는 아니다."""
        row = self.db.execute('SELECT state, process_json FROM independent_process_registry WHERE singleton=1').fetchone()
        if row is None or row[0] != 'starting' or row[1] is None:
            return None
        try:
            record = json.loads(row[1])
        except (TypeError, ValueError):
            return None
        fd = open_owned_hermes_process(record)
        return None if fd is None else (record, fd)

    def find_unrecorded_leader(self):
        """선행 토큰과 일치하는 보이는 리더 후보를 찾는다. 확인 불가는 None이다.

        신뢰된 동일 UID와 /proc 가시성이 전제다. 숨겨진 프로세스를 포함한
        유일성, 프로세스 부재, 서버 신원, 정리 완료 또는 새 기동 허가를
        증명하지 않으며 자동으로 기록하거나 신호를 보내지 않는다.
        반환 pidfd는 호출자가 닫아야 한다.
        """
        row = self.db.execute('SELECT state, process_json, pending_token, pending_boot_id, pending_namespace FROM independent_process_registry WHERE singleton=1').fetchone()
        if row is None or row[0] != 'starting' or row[1] is not None:
            return None
        token, boot, namespace = row[2:]
        if not isinstance(token, str) or re.fullmatch(r'[0-9a-f]{32}', token) is None:
            return None
        try:
            if Path('/proc/sys/kernel/random/boot_id').read_text().strip() != boot or os.readlink('/proc/self/ns/pid') != namespace:
                return None
            candidates = []
            with os.scandir('/proc') as iterator:
                entries = list(iterator)
            for entry in entries:
                if not entry.name.isascii() or not entry.name.isdigit() or int(entry.name) <= 1:
                    continue
                try:
                    if entry.stat(follow_symlinks=False).st_uid != os.geteuid():
                        continue
                    fields = (Path(entry.path) / 'stat').read_text().rpartition(') ')[2].split()
                    pid = int(entry.name)
                    if fields[0] in ('Z', 'X') or int(fields[2]) != pid or int(fields[3]) != pid:
                        continue
                    with open(Path(entry.path) / 'environ', 'rb') as stream:
                        env = stream.read(1024 * 1024 + 1)
                    if len(env) > 1024 * 1024:
                        return None
                    if ('SLIME_HERMES_PROCESS_TOKEN=' + token).encode('ascii') not in env.split(b'\0'):
                        continue
                    record = {'worker_pgid': pid, 'worker_start_token': fields[19], 'worker_process_token': token,
                              'boot_id': boot, 'pid_namespace': namespace}
                    fd = open_owned_hermes_process(record)
                    if fd is None:
                        return None
                    candidates.append((record, fd))
                except (FileNotFoundError, ProcessLookupError):
                    continue
                except (OSError, ValueError, IndexError):
                    return None
            if len(candidates) != 1 or select.select([candidates[0][1]], [], [], 0)[0]:
                return None
            result = candidates.pop()
            return result
        except (OSError, ValueError):
            return None
        finally:
            for _record, descriptor in locals().get('candidates', []):
                os.close(descriptor)
