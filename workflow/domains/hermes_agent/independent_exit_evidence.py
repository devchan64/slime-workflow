"""동일 기동의 PID 네임스페이스 종료 관측을 제한된 증거로 보존한다."""
import json
import time

from workflow.domains.hermes_agent.independent_retirement_contract import (
    NAMESPACE_EXIT_PENDING,
    NAMESPACE_EXIT_RECORDED,
    RETIREMENT_STOP_REQUESTED,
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
from workflow.domains.hermes_agent.independent_retirement import _identity_digest


def record_namespace_exit(registry, admission, launch_id, drain_id, process_record, proof):
    """종료 관측을 기록한다. 외부 작업 정리나 예약 해제는 수행하지 않는다.

    두 저장소는 같은 SQLite 연결이어야 한다. 보유한 pidfd가 종료를 관측하지
    못하거나 접수·종료 기록과 기동 신원이 다르면 기록하지 않는다.
    """
    registry._launch_id(launch_id)
    admission._drain_id(drain_id)
    if registry.db is not admission.db or not isinstance(proof, SandboxServerIdentity):
        raise ValueError('종료 증거의 저장소 또는 서버 신원이 다릅니다.')
    binding = proof.exited_binding()
    digest = _identity_digest(process_record)
    db = registry.db
    with db:
        db.execute('BEGIN IMMEDIATE')
        gate = db.execute('SELECT mode, drain_id FROM independent_gate WHERE singleton=1').fetchone()
        unresolved = count_unresolved_requests(db)
        owner = db.execute('SELECT launch_id, state, process_json, sandbox_json FROM independent_process_registry WHERE singleton=1').fetchone()
        retirement = db.execute('SELECT pid, state, identity_sha256, server_identity_sha256 FROM independent_retirement WHERE drain_id=?', (drain_id,)).fetchone()
        try:
            saved_process = json.loads(owner[2]) if owner is not None else None
            saved_sandbox = json.loads(owner[3]) if owner is not None else None
        except (TypeError, ValueError):
            raise ValueError('종료 대상 기록을 확인할 수 없습니다.') from None
        if (gate != (ADMISSION_DRAIN_MODE, drain_id) or unresolved or owner is None or owner[:2] != (launch_id, REGISTRY_STATE_OWNED)
                or saved_process != process_record or not isinstance(saved_sandbox, dict)
                or saved_sandbox.get('binding') != binding or retirement is None
                or retirement[0] != process_record.get('worker_pgid') or retirement[1] not in (RETIREMENT_STOP_REQUESTED, NAMESPACE_EXIT_PENDING)
                or retirement[2] != digest or retirement[3] != binding):
            raise ValueError('종료 요청과 격리 프로세스 기록이 일치하지 않습니다.')
        db.execute('''CREATE TABLE IF NOT EXISTS independent_namespace_exit (
            launch_id TEXT PRIMARY KEY, drain_id TEXT NOT NULL, identity_sha256 TEXT NOT NULL,
            server_sha256 TEXT NOT NULL, observed_at INTEGER NOT NULL
        )''')
        previous = db.execute('SELECT drain_id, identity_sha256, server_sha256 FROM independent_namespace_exit WHERE launch_id=?', (launch_id,)).fetchone()
        expected = (drain_id, digest, binding)
        if previous is not None:
            if previous != expected:
                raise ValueError('기존 네임스페이스 종료 증거가 다릅니다.')
            return {'state': NAMESPACE_EXIT_RECORDED, 'duplicate': True, 'external_cleanup_verified': False, 'restart_safe': False}
        # 기록 직전에도 같은 pidfd를 확인한다. 이후 재사용된 PID는 이 증거와 무관하다.
        if proof.exited_binding() != binding:
            raise ValueError('격리 종료 증거가 변경되었습니다.')
        db.execute('INSERT INTO independent_namespace_exit VALUES (?, ?, ?, ?, ?)', (launch_id, drain_id, digest, binding, int(time.time())))
    return {'state': NAMESPACE_EXIT_RECORDED, 'duplicate': False, 'external_cleanup_verified': False, 'restart_safe': False}
