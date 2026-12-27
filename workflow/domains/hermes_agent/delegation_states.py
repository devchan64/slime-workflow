"""위임 접수 결과를 작업 실행 상태와 구분한다."""

DELEGATION_RECEIPT_ACCEPTED = 'accepted'
DELEGATION_RECEIPT_REJECTED = 'rejected'
DELEGATION_RECEIPT_NOT_FOUND = 'not_found'
DELEGATION_RECEIPT_UNKNOWN = 'unknown'
DELEGATION_RECEIPT_DISPATCHING = 'dispatching'
DELEGATION_RECEIPT_COMPLETED = 'completed'
DELEGATION_RECEIPT_UNAVAILABLE = 'unavailable'


def visible_delegation_state(stored_receipt_state: str) -> str:
    """검증한 영수증의 전송 중 표시는 응답 유실일 수 있으므로 자동 재접수하지 않는다."""
    if stored_receipt_state == DELEGATION_RECEIPT_DISPATCHING:
        return DELEGATION_RECEIPT_UNKNOWN
    return stored_receipt_state
