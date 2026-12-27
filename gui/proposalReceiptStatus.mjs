export const PROPOSAL_RECEIPT_MISSING = 'not_found';
export const PROPOSAL_RECEIPT_COMPLETED = 'completed';
const PROPOSAL_LEDGER_PENDING = 'pending';

// 접수 처리가 끝나도 저장에 실패할 수 있다. 대상 검증은 제안 유형별로 먼저 수행한다.
export function isConfirmedProposalSave(receivedSaveRecord) {
  return receivedSaveRecord.state === PROPOSAL_RECEIPT_COMPLETED && receivedSaveRecord.saved === true;
}

export function proposalLedgerNotice(receivedSaveRecord) {
  return receivedSaveRecord?.ledger_status_at_save === PROPOSAL_LEDGER_PENDING
    ? ' · 저장 당시 원장 반영 대기' : '';
}
