"""Track one previously authorized TRELLIS.2 job through the GPU handoff."""
import hashlib
import json
import sys
from threading import Event
from workflow.common.gpu_job_contract import (
    TRELLIS_EXPERIMENT_SERVICE, WORKER_QUEUED_STATE, WORKER_STATUS_FILENAME,
)
from workflow.domains.hermes_agent.gpu_handoff_existing_job import fingerprint
from workflow.domains.hermes_agent.gpu_handoff_trellis2 import ROOT
from workflow.domains.hermes_agent.gpu_handoff_scheduler import HandoffServiceAdapter, run_gpu_handoff_scheduler
from workflow.domains.hermes_agent.gpu_handoff_store import GpuHandoffStore


HANDOFF_REQUEST_PREFIX = 'trellis2_'


def queued_handoff_target(job_id):
    """기존 대기 작업의 입력을 고정한다. 확인에 실패하면 승인 기록을 만들지 않는다."""
    job = ROOT / job_id
    if job.is_symlink() or job.parent != ROOT or not job.is_dir():
        raise ValueError('TRELLIS.2 작업 경로 오류')
    if json.loads((job / WORKER_STATUS_FILENAME).read_text()).get('status') != WORKER_QUEUED_STATE:
        raise ValueError('대기 중인 TRELLIS.2 작업이 아닙니다.')
    return {'job_id': job_id, 'fingerprint': fingerprint(job)}


def main():
    job_id, resident_id, session_id = sys.argv[1:]
    target = queued_handoff_target(job_id)
    digest = hashlib.sha256(json.dumps(target, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    request_id = HANDOFF_REQUEST_PREFIX + hashlib.sha256(job_id.encode()).hexdigest()
    store = GpuHandoffStore()
    store.approve(request_id, session_id, TRELLIS_EXPERIMENT_SERVICE, digest, target_request=target, resident_id=resident_id, confirmed=True)
    run_gpu_handoff_scheduler(store, HandoffServiceAdapter(), Event())


if __name__ == '__main__': main()
