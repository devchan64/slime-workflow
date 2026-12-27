"""작가의 내부 작업 단계를 세션 목록과 GPU 양도가 공통으로 해석한다."""
from workflow.common.gpu_job_contract import (
    WORKER_CANCELLED_STATE, WORKER_COMPLETED_STATE, WORKER_FAILED_STATE,
    WORKER_QUEUED_STATE, WORKER_RUNNING_STATE,
)

WRITER_REVIEW_STAGE = 'review'
WRITER_FAILED_STAGE = 'failed'
WRITER_INTERRUPTED_STAGE = 'interrupted'
WRITER_APPLIED_STAGE = 'applied'
WRITER_EDIT_MODE = 'edit'
WRITER_LEARN_MODE = 'learn'
TERMINAL_WRITER_STAGES = {
    WORKER_COMPLETED_STATE: (WRITER_REVIEW_STAGE, 'completed', WRITER_APPLIED_STAGE),
    WORKER_FAILED_STATE: (WRITER_FAILED_STAGE,),
    WORKER_CANCELLED_STATE: (WRITER_INTERRUPTED_STAGE,),
}
ACTIVE_WRITER_STAGES = {
    WORKER_QUEUED_STATE: ('queued',),
    WORKER_RUNNING_STATE: ('preparing', 'indexing', 'searching', 'reasoning'),
}
WRITER_STAGES_BY_STATUS = {**ACTIVE_WRITER_STAGES, **TERMINAL_WRITER_STAGES}
FINISHED_WRITER_STAGES = tuple(
    current_stage_name
    for current_stage_group in TERMINAL_WRITER_STAGES.values()
    for current_stage_name in current_stage_group
)
KNOWN_WRITER_STAGES = tuple(
    current_stage_name
    for current_stage_group in WRITER_STAGES_BY_STATUS.values()
    for current_stage_name in current_stage_group
)
UNKNOWN_WRITER_STATUS = 'unknown'


def writer_stage_job_status(current_writer_stage):
    """검토 대기부터 GPU 처리는 완료다. 알 수 없는 단계는 해제 근거가 되지 않는다."""
    for current_job_status, writer_stage_names in WRITER_STAGES_BY_STATUS.items():
        if current_writer_stage in writer_stage_names:
            return current_job_status
    return UNKNOWN_WRITER_STATUS
