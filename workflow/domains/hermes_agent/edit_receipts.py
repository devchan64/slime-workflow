"""편집이 접수된 시점의 원장 발행 상태를 보존한다."""

LEDGER_PUBLICATION_PENDING = 'pending'


def pending_ledger_fields(saved_generation_number, saved_ledger_status):
    """현재 발행 상태를 추정하지 않는다. 양의 정수 세대가 확인된 대기 기록만 노출한다."""
    if type(saved_generation_number) is not int or saved_generation_number < 1:
        return {}
    if saved_ledger_status != LEDGER_PUBLICATION_PENDING:
        return {}
    return {'generation': saved_generation_number, 'ledger_status_at_save': LEDGER_PUBLICATION_PENDING}
