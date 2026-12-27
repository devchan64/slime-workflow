"""생성기 모델 준비와 재개 미리보기에서 공유하는 상태."""

from workflow.common.management_commands import MODEL_PREPARATION_FAILED, MODEL_PREPARATION_RUNNING

MODEL_PREPARATION_IDLE = 'idle'
MODEL_PREPARATION_COMPLETED = 'completed'
DWPOSE_PREPARATION_PROFILE = 'dwpose-pose'
RESUME_INPUT_AVAILABLE = 'available'
RESUME_INPUT_UNKNOWN = 'unknown'
RESUME_DOWNLOAD_RUNNING = 'download_running'
RESUME_OTHER_PREPARATION = 'other_preparation'

INACTIVE_PREPARATION_STATES = (
    MODEL_PREPARATION_IDLE, MODEL_PREPARATION_COMPLETED, MODEL_PREPARATION_FAILED,
)


def preparation_resume_availability(state):
    '''준비 작업이 없다고 확인한 경우에만 재개 가능으로 표시한다.'''
    if state == MODEL_PREPARATION_RUNNING:
        return RESUME_DOWNLOAD_RUNNING
    if state in INACTIVE_PREPARATION_STATES:
        return RESUME_INPUT_AVAILABLE
    return RESUME_INPUT_UNKNOWN
