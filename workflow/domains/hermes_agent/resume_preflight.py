"""재개 검토 시점과 실제 접수 시점 사이의 변경을 확인한다."""
from workflow.common.preparation_contract import (
    RESUME_INPUT_AVAILABLE,
    RESUME_INPUT_UNKNOWN,
    RESUME_DOWNLOAD_RUNNING,
    RESUME_OTHER_PREPARATION,
)

RESUME_INPUT_UNAVAILABLE = 'unavailable'
RESUME_FINGERPRINT_CHANGED = 'fingerprint_changed'
RESUME_BLOCKING_REASONS = (
    RESUME_DOWNLOAD_RUNNING, RESUME_OTHER_PREPARATION, RESUME_INPUT_UNAVAILABLE, RESUME_FINGERPRINT_CHANGED,
)


def resume_blocking_reason(current_preview_record, expected_resume_fingerprint, *, check_audio_preparation=False):
    """입력 변경을 먼저 알린다. 준비 작업 충돌은 오디오 서비스에서만 구분한다."""
    if current_preview_record['expected_resume_fingerprint'] != expected_resume_fingerprint:
        return RESUME_FINGERPRINT_CHANGED
    current_resume_availability = current_preview_record.get('resume_availability')
    if current_resume_availability == RESUME_DOWNLOAD_RUNNING:
        return RESUME_DOWNLOAD_RUNNING
    if check_audio_preparation and current_resume_availability == RESUME_OTHER_PREPARATION:
        return RESUME_OTHER_PREPARATION
    if current_resume_availability != RESUME_INPUT_AVAILABLE:
        return RESUME_INPUT_UNAVAILABLE
    return None
