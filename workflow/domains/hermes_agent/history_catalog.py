"""Hermes 작업 이력에서 사용하는 공통 상태 표시와 분류."""

HERMES_HISTORY_STATUS_LABELS = {
    'queued': '대기', 'running': '실행 중', 'completed': '완료',
    'failed': '실패', 'cancelled': '취소', 'paused': '일시정지', 'unknown': '확인 불가',
}


def normalize_hermes_history_status(current_status_value):
    """알 수 없거나 잘못된 상태를 확인 불가로 분류한다."""
    return current_status_value if isinstance(current_status_value,str) and current_status_value in HERMES_HISTORY_STATUS_LABELS else 'unknown'


HISTORY_SERVICE_FIELD = 'service'
HISTORY_PAGE_FIELDS = {HISTORY_SERVICE_FIELD, 'offset', 'limit', 'snapshot', 'query'}


def split_history_page_request(request_record: dict, error_message: str) -> tuple[str, dict]:
    """서비스 이름은 조회 대상을 정할 때만 사용하고 원 서비스의 페이지 입력에서 제외한다."""
    if HISTORY_SERVICE_FIELD not in request_record or set(request_record) - HISTORY_PAGE_FIELDS:
        raise ValueError(error_message)
    page_request = {key: value for key, value in request_record.items() if key != HISTORY_SERVICE_FIELD}
    return request_record[HISTORY_SERVICE_FIELD], page_request
