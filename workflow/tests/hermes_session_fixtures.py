"""종료된 SLIME 대화의 기록과 접수된 대기 작업을 임시 저장소에 준비한다."""
from pathlib import Path
import tempfile

from workflow.common import gpu_job_queue
from workflow.common.hermes_model_routing import OPENAI_MODELS
from workflow.domains.hermes_agent.chat_queue_store import enqueue
from workflow.domains.hermes_agent.session_store import HermesSessionStore, write_record_atomically


def session_store(manager):
    assert manager.hermes_session_root is not None
    return HermesSessionStore(manager.hermes_session_root)


def stored_session(manager, payload):
    return session_store(manager).create_session_record(payload['session_id'])


def pending_turn(manager, payload):
    from workflow.common.gpu_chat_admission import register_chat_queue_intent
    if not Path(gpu_job_queue.GPU_QUEUE_DIRECTORY).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()):
        raise RuntimeError("임시 GPU 대기열이 필요합니다.")
    local = payload.get('model_profile') not in OPENAI_MODELS
    result = enqueue(session_store(manager), **payload, require_resident=local)
    row = result['request']
    queued = row['state'] in ('queued', 'dispatching')
    if queued and row.get('queue_order_ns') is not None:
        register_chat_queue_intent(gpu_job_queue.GPU_QUEUE_DIRECTORY, payload['session_id'],
                                   row['request_id'], row['queue_order_ns'])
    if queued:
        manager.chat_queue_wakeup.set()
    return {**result, 'queued': queued}


def recorded_turn(manager, payload):
    with manager.hold_hermes_service_lock():
        return manager.submit_hermes_session_message_locked(payload)


def seed_session_fields(store, session_id, **fields):
    """과거 버전이 저장한 필드를 임시 세션에만 재현한다."""
    if not store.session_storage_root.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve()):
        raise RuntimeError("임시 세션 저장소가 필요합니다.")
    with store.hold_session_storage_lock():
        record = store.read_session_record_locked(session_id)
        write_record_atomically(store.resolve_session_record_path(session_id), {**record, **fields})
