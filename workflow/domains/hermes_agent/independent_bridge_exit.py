"""조회 브리지 종료 전후에 같은 기동과 접수 차단 상태가 유지되는지 검증한다."""
import json
import os
from pathlib import Path
import sqlite3
from typing import NamedTuple

from workflow.domains.hermes_agent.independent_admission_contract import (
    ADMISSION_DRAIN_MODE,
    ADMISSION_TERMINAL_STATE,
)

from workflow.domains.hermes_agent.readonly_mcp_bridge import READONLY_BRIDGE_SOCKET_NAME

REGISTRY_OWNER_STATE = 'owned'
BRIDGE_IDENTITY_FIELDS = {'device', 'inode', 'socket_device', 'socket_inode'}
BEGIN_EXIT_TRANSACTION = 'BEGIN IMMEDIATE'


class BridgeExitEvidence(NamedTuple):
    sandbox_process_binding: str
    registered_endpoint_json: str


def _read_exit_evidence(registry_database_connection, launch_id, drain_id) -> BridgeExitEvidence:
    """호출자가 연 쓰기 트랜잭션 안에서 소유권과 종료 증거, 미완료 요청을 함께 확인한다."""
    registered_owner_row = registry_database_connection.execute(
        'SELECT launch_id, state, sandbox_json, endpoint_json FROM independent_process_registry WHERE singleton=1'
    ).fetchone()
    if not registered_owner_row or registered_owner_row[:2] != (launch_id, REGISTRY_OWNER_STATE):
        raise ValueError('조회 브리지 소유 기동이 다릅니다.')
    saved_sandbox_json, registered_endpoint_json = registered_owner_row[2:]
    saved_sandbox_data = json.loads(saved_sandbox_json) if saved_sandbox_json else None
    if not isinstance(saved_sandbox_data, dict) or not saved_sandbox_data.get('binding') or not registered_endpoint_json:
        raise ValueError('조회 브리지 기동 기록이 불완전합니다.')
    sandbox_process_binding = saved_sandbox_data['binding']
    namespace_exit_record = registry_database_connection.execute(
        'SELECT drain_id, server_sha256 FROM independent_namespace_exit WHERE launch_id=?', (launch_id,)
    ).fetchone()
    if namespace_exit_record != (drain_id, sandbox_process_binding):
        raise ValueError('네임스페이스 종료 증거가 다릅니다.')
    current_admission_gate = registry_database_connection.execute(
        'SELECT mode, drain_id FROM independent_gate WHERE singleton=1'
    ).fetchone()
    unresolved_admission_exists = registry_database_connection.execute(
        'SELECT 1 FROM independent_admission WHERE state != ? LIMIT 1', (ADMISSION_TERMINAL_STATE,)
    ).fetchone()
    if current_admission_gate != (ADMISSION_DRAIN_MODE, drain_id) or unresolved_admission_exists:
        raise ValueError('접수 차단 또는 요청 종료를 확인할 수 없습니다.')
    return BridgeExitEvidence(sandbox_process_binding, registered_endpoint_json)


def read_bridge_exit_evidence(registry_database_connection: sqlite3.Connection, launch_id, drain_id) -> BridgeExitEvidence:
    """브리지 중단을 기다리는 동안 DB 쓰기 잠금을 유지하지 않는다."""
    with registry_database_connection:
        registry_database_connection.execute(BEGIN_EXIT_TRANSACTION)
        return _read_exit_evidence(registry_database_connection, launch_id, drain_id)


def registered_bridge_identity(bridge_exit_evidence: BridgeExitEvidence) -> dict | None:
    """조회 브리지를 사용하지 않은 기동만 None을 반환한다."""
    saved_endpoint_data = json.loads(bridge_exit_evidence.registered_endpoint_json)
    if not isinstance(saved_endpoint_data, dict) or type(saved_endpoint_data.get('readonly_mcp')) is not bool:
        raise ValueError('조회 브리지 설정이 다릅니다.')
    saved_bridge_identity = saved_endpoint_data.get('bridge_directory')
    if not saved_endpoint_data['readonly_mcp']:
        if saved_bridge_identity is not None:
            raise ValueError('미사용 브리지에 경로가 기록되어 있습니다.')
        return None
    if not isinstance(saved_bridge_identity, dict) or set(saved_bridge_identity) != BRIDGE_IDENTITY_FIELDS:
        raise ValueError('조회 브리지 신원 필드 오류')
    if any(type(value) is not int or value < 0 for value in saved_bridge_identity.values()):
        raise ValueError('조회 브리지 신원 값 오류')
    return saved_bridge_identity


def verify_bridge_socket_removal(readonly_bridge_directory: Path, saved_bridge_identity: dict) -> None:
    """등록된 디렉터리에서 소켓이 사라진 경우에만 변경을 디스크에 동기화한다."""
    bridge_directory_descriptor = os.open(
        readonly_bridge_directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    )
    try:
        bridge_directory_stat = os.fstat(bridge_directory_descriptor)
        if (bridge_directory_stat.st_dev, bridge_directory_stat.st_ino) != (
            saved_bridge_identity['device'], saved_bridge_identity['inode']
        ):
            raise ValueError('조회 브리지 디렉터리가 변경되었습니다.')
        try:
            os.stat(READONLY_BRIDGE_SOCKET_NAME, dir_fd=bridge_directory_descriptor, follow_symlinks=False)
        except FileNotFoundError:
            os.fsync(bridge_directory_descriptor)
        else:
            raise ValueError('조회 브리지 소켓이 남아 있습니다.')
    finally:
        os.close(bridge_directory_descriptor)


def record_bridge_exit(registry_database_connection, launch_id, drain_id, original_exit_evidence: BridgeExitEvidence):
    """중단 전후의 증거가 같은 경우만 기록한다. 동일한 재시도는 기존 기록을 유지한다."""
    with registry_database_connection:
        registry_database_connection.execute(BEGIN_EXIT_TRANSACTION)
        if _read_exit_evidence(registry_database_connection, launch_id, drain_id) != original_exit_evidence:
            raise ValueError('조회 브리지 종료 기록 중 기동이 변경되었습니다.')
        registry_database_connection.execute('''CREATE TABLE IF NOT EXISTS independent_bridge_exit (
            launch_id TEXT PRIMARY KEY, drain_id TEXT NOT NULL, binding TEXT NOT NULL, endpoint_json TEXT NOT NULL)''')
        prior_exit_record = registry_database_connection.execute(
            'SELECT drain_id, binding, endpoint_json FROM independent_bridge_exit WHERE launch_id=?', (launch_id,)
        ).fetchone()
        expected_exit_record = (drain_id, *original_exit_evidence)
        if prior_exit_record is None:
            registry_database_connection.execute(
                'INSERT INTO independent_bridge_exit VALUES (?, ?, ?, ?)', (launch_id, *expected_exit_record)
            )
        elif prior_exit_record != expected_exit_record:
            raise ValueError('기존 조회 브리지 종료 증거가 다릅니다.')
