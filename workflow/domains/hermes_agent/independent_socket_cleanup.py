"""종료가 증명된 시험 기동의 제어 소켓만 회수한다."""
import errno
import json
import os
from pathlib import Path
import socket
import stat

from workflow.domains.hermes_agent.independent_retirement_contract import (
    SOCKET_CLEANUP_COMPLETE,
    SOCKET_CLEANUP_IN_PROGRESS,
    SOCKET_CLEANUP_RECORDED,
)
from workflow.domains.hermes_agent.independent_admission_contract import (
    ADMISSION_DRAIN_MODE,
)
from workflow.domains.hermes_agent.independent_process_registry import (
    REGISTRY_STATE_OWNED,
)
from workflow.domains.hermes_agent.independent_admission import (
    count_unresolved_requests,
)
from workflow.domains.hermes_agent.independent_handoff_verify import SandboxServerIdentity

PROVISION_SOCKET_NAME = 'provision.sock'
RPC_SOCKET_NAME = 'rpc.sock'
CONTROL_SOCKET_NAMES = (PROVISION_SOCKET_NAME, RPC_SOCKET_NAME)


def _private_directory(path):
    info = Path(path).lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) & 0o077):
        raise ValueError('Hermes 소켓 디렉터리 권한 오류')
    return info


def _socket_info(path):
    info = Path(path).lstat()
    if (not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) & 0o077):
        raise ValueError('Hermes 소켓 권한 또는 형식 오류')
    return info


def _require_refused(path):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
        probe.settimeout(1)
        try:
            probe.connect(str(path))
        except OSError as exc:
            if exc.errno != errno.ECONNREFUSED:
                raise ValueError('소켓 연결 상태를 확인할 수 없습니다.') from None
        else:
            raise ValueError('소켓이 아직 연결을 받습니다.')


def record_cleanup_sockets(registry, launch_id, directory, created, proof):
    """생성 당시의 소켓 신원만 준비된 기동에 연결한다."""
    registry._launch_id(launch_id)
    if not isinstance(proof, SandboxServerIdentity) or not isinstance(created, dict) or set(created) != set(CONTROL_SOCKET_NAMES):
        raise ValueError('Hermes 소켓 기동 증거 오류')
    directory = Path(directory)
    parent = _private_directory(directory)
    entries = {}
    for name in CONTROL_SOCKET_NAMES:
        info = _socket_info(directory / name)
        if (info.st_dev, info.st_ino) != created[name]:
            raise ValueError('기동 소켓 신원이 변경되었습니다.')
        entries[name] = [info.st_dev, info.st_ino]
    expected = {'directory': [parent.st_dev, parent.st_ino], 'sockets': entries}
    encoded = json.dumps(expected, sort_keys=True, separators=(',', ':'))
    binding = proof.binding()
    with registry.db:
        registry.db.execute('BEGIN IMMEDIATE')
        row = registry.db.execute('SELECT launch_id, state, sandbox_json, endpoint_json FROM independent_process_registry WHERE singleton=1').fetchone()
        sandbox = json.loads(row[2]) if row and row[2] else None
        endpoint = json.loads(row[3]) if row and row[3] else None
        if (not row or row[:2] != (launch_id, REGISTRY_STATE_OWNED) or not isinstance(sandbox, dict)
                or sandbox.get('binding') != binding or not isinstance(endpoint, dict)
                or [endpoint.get('device'), endpoint.get('inode')] != entries['rpc.sock']):
            raise ValueError('기동 세대와 제어 소켓이 다릅니다.')
        current = _private_directory(directory)
        if [current.st_dev, current.st_ino] != expected['directory'] or proof.binding() != binding:
            raise ValueError('Hermes 소켓 디렉터리 또는 프로세스가 변경되었습니다.')
        for name in CONTROL_SOCKET_NAMES:
            current = _socket_info(directory / name)
            if [current.st_dev, current.st_ino] != entries[name]:
                raise ValueError('Hermes 제어 소켓이 변경되었습니다.')
        registry.db.execute(f'''CREATE TABLE IF NOT EXISTS independent_socket_cleanup (
            launch_id TEXT PRIMARY KEY, binding TEXT NOT NULL, sockets_json TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('{SOCKET_CLEANUP_RECORDED}','{SOCKET_CLEANUP_IN_PROGRESS}','{SOCKET_CLEANUP_COMPLETE}')))''')
        previous = registry.db.execute('SELECT binding, sockets_json FROM independent_socket_cleanup WHERE launch_id=?', (launch_id,)).fetchone()
        if previous is not None and previous != (binding, encoded):
            raise ValueError('기존 소켓 정리 증거가 다릅니다.')
        if previous is None:
            registry.db.execute('INSERT INTO independent_socket_cleanup VALUES (?, ?, ?, ?)', (launch_id, binding, encoded, SOCKET_CLEANUP_RECORDED))


def cleanup_retired_sockets(registry, launch_id, drain_id, directory):
    """종료 증거가 있는 소켓만 정리한다. 프로세스 예약은 해제하지 않는다.

    상위 조상과 같은 UID의 다른 프로세스는 신뢰해야 한다. DB 예약이 새 기동을
    막는 동안 재시도할 수 있으며, 알 수 없는 경로는 보존한다.
    """
    registry._launch_id(launch_id)
    from workflow.domains.hermes_agent.independent_admission import IndependentAdmission
    IndependentAdmission._drain_id(drain_id)
    directory = Path(directory)
    db = registry.db
    with db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT binding, sockets_json, state FROM independent_socket_cleanup WHERE launch_id=?', (launch_id,)).fetchone()
        evidence = db.execute('SELECT drain_id, server_sha256 FROM independent_namespace_exit WHERE launch_id=?', (launch_id,)).fetchone()
        owner = db.execute('SELECT launch_id, state, sandbox_json FROM independent_process_registry WHERE singleton=1').fetchone()
        gate = db.execute('SELECT mode, drain_id FROM independent_gate WHERE singleton=1').fetchone()
        unresolved = count_unresolved_requests(db)
        sandbox = json.loads(owner[2]) if owner and owner[2] else None
        if (row is None or evidence != (drain_id, row[0]) or not owner or owner[:2] != (launch_id, REGISTRY_STATE_OWNED)
                or not isinstance(sandbox, dict) or sandbox.get('binding') != row[0]
                or gate != (ADMISSION_DRAIN_MODE, drain_id) or unresolved):
            raise ValueError('종료 증거 또는 접수 차단 상태가 다릅니다.')
        value = json.loads(row[1])
        if (not isinstance(value, dict) or set(value) != {'directory', 'sockets'}
                or not isinstance(value['directory'], list) or len(value['directory']) != 2
                or not isinstance(value['sockets'], dict) or set(value['sockets']) != set(CONTROL_SOCKET_NAMES)
                or any(not isinstance(item, list) or len(item) != 2 or any(type(n) is not int or n < 0 for n in item)
                       for item in [value['directory'], *value['sockets'].values()])):
            raise ValueError('소켓 정리 기록 형식 오류')
        info = _private_directory(directory)
        if [info.st_dev, info.st_ino] != value['directory']:
            raise ValueError('소켓 디렉터리 신원이 다릅니다.')
        if row[2] == SOCKET_CLEANUP_COMPLETE:
            return {'state': SOCKET_CLEANUP_COMPLETE, 'duplicate': True, 'restart_safe': False}
        for name in CONTROL_SOCKET_NAMES:
            path = directory / name
            try:
                current = _socket_info(path)
            except FileNotFoundError:
                if row[2] == SOCKET_CLEANUP_IN_PROGRESS:
                    continue
                raise ValueError('기록된 소켓이 없어 정리하지 않습니다.') from None
            if [current.st_dev, current.st_ino] != value['sockets'][name]:
                raise ValueError('기록된 소켓 신원이 다릅니다.')
            _require_refused(path)
        if row[2] == SOCKET_CLEANUP_RECORDED:
            db.execute("UPDATE independent_socket_cleanup SET state=? WHERE launch_id=?", (SOCKET_CLEANUP_IN_PROGRESS, launch_id))
    with db:
        db.execute('BEGIN IMMEDIATE')
        # 선행 단계가 종료 증거를 보유한 예약을 유지하므로 다른 기동은 불가능하다.
        row = db.execute('SELECT binding, sockets_json, state FROM independent_socket_cleanup WHERE launch_id=?', (launch_id,)).fetchone()
        owner = db.execute('SELECT launch_id, state FROM independent_process_registry WHERE singleton=1').fetchone()
        evidence = db.execute('SELECT drain_id, server_sha256 FROM independent_namespace_exit WHERE launch_id=?', (launch_id,)).fetchone()
        gate = db.execute('SELECT mode, drain_id FROM independent_gate WHERE singleton=1').fetchone()
        unresolved = count_unresolved_requests(db)
        if (row is None or owner != (launch_id, REGISTRY_STATE_OWNED) or evidence != (drain_id, row[0])
                or gate != (ADMISSION_DRAIN_MODE, drain_id) or unresolved):
            raise ValueError('소켓 정리 상태가 변경되었습니다.')
        if row[2] == SOCKET_CLEANUP_COMPLETE:
            return {'state': SOCKET_CLEANUP_COMPLETE, 'duplicate': True, 'restart_safe': False}
        if row[2] != SOCKET_CLEANUP_IN_PROGRESS:
            raise ValueError('소켓 정리 상태가 변경되었습니다.')
        value = json.loads(row[1])
        info = _private_directory(directory)
        if [info.st_dev, info.st_ino] != value['directory']:
            raise ValueError('소켓 디렉터리 신원이 변경되었습니다.')
        existing = []
        for name in CONTROL_SOCKET_NAMES:
            path = directory / name
            try:
                current = _socket_info(path)
            except FileNotFoundError:
                continue
            if [current.st_dev, current.st_ino] != value['sockets'][name]:
                raise ValueError('소켓 신원이 변경되었습니다.')
            _require_refused(path)
            existing.append((path, current))
        for path, prior in existing:
            current = _socket_info(path)
            if (current.st_dev, current.st_ino) != (prior.st_dev, prior.st_ino):
                raise ValueError('소켓 신원이 변경되었습니다.')
            path.unlink()
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            info = os.fstat(descriptor)
            if [info.st_dev, info.st_ino] != value['directory']:
                raise ValueError('소켓 디렉터리 신원이 변경되었습니다.')
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        db.execute("UPDATE independent_socket_cleanup SET state=? WHERE launch_id=?", (SOCKET_CLEANUP_COMPLETE, launch_id))
    return {'state': SOCKET_CLEANUP_COMPLETE, 'duplicate': False, 'restart_safe': False}
