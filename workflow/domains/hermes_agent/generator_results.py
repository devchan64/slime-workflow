"""작업 완료와 결과 파일 관측은 시점이 다르므로 따로 표시한다."""
from workflow.common.gpu_job_contract import (
    WORKER_CANCELLED_STATE, WORKER_COMPLETED_STATE, WORKER_FAILED_STATE,
    WORKER_PAUSED_STATE, WORKER_QUEUED_STATE, WORKER_RUNNING_STATE,
)

UNKNOWN_GENERATOR_STATUS = 'unknown'
KNOWN_GENERATOR_STATUSES = (
    WORKER_QUEUED_STATE, WORKER_RUNNING_STATE, WORKER_COMPLETED_STATE, WORKER_FAILED_STATE,
    WORKER_CANCELLED_STATE, 'canceled', WORKER_PAUSED_STATE, UNKNOWN_GENERATOR_STATUS,
)
GENERATOR_RESULT_AVAILABLE = 'available'
GENERATOR_RESULT_PARTIAL = 'partial'
GENERATOR_RESULT_UNAVAILABLE = 'unavailable'
GENERATOR_RESULT_NOT_READY = 'not_ready'


def audio_result_status(current_job_status, validated_audio_path):
    """검증된 오디오 경로가 있으면 완료 상태 전파 전에도 사용 가능하다."""
    if validated_audio_path:
        return GENERATOR_RESULT_AVAILABLE
    if current_job_status == WORKER_COMPLETED_STATE:
        return GENERATOR_RESULT_UNAVAILABLE
    return GENERATOR_RESULT_NOT_READY


def video_history_result_status(current_job_status, validated_result_paths):
    """저장 이력은 실시간 조회와 달리 일부 파일만 있으면 사용 불가로 표시한다."""
    if current_job_status != WORKER_COMPLETED_STATE:
        return GENERATOR_RESULT_NOT_READY
    return GENERATOR_RESULT_AVAILABLE if all(validated_result_paths.values()) else GENERATOR_RESULT_UNAVAILABLE
