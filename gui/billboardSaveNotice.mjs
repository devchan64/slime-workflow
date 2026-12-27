const BILLBOARD_RECEIPT_COMPLETED = 'completed';
const BILLBOARD_RECEIPT_MISSING = 'not_found';
const BILLBOARD_LEDGER_PENDING = 'pending';

// 구형 접수에는 대상 목록이 없다. 목록이 있으면 문자열 부분 일치가 아닌 항목 단위로 비교한다.
export function isCompletedBillboardReceipt(receivedSaveRecord, expectedRequestIdentifier, selectedBillboardTexture) {
  if (receivedSaveRecord?.state === BILLBOARD_RECEIPT_MISSING) return false;
  const receivedTargetTextures = receivedSaveRecord?.textures;
  if (receivedSaveRecord?.request_id !== expectedRequestIdentifier
      || (receivedTargetTextures !== undefined && (!Array.isArray(receivedTargetTextures)
        || !receivedTargetTextures.includes(selectedBillboardTexture)))) {
    throw new Error('접수 대상이 일치하지 않습니다.');
  }
  if (receivedSaveRecord.state !== BILLBOARD_RECEIPT_COMPLETED) return false;
  if (typeof receivedSaveRecord.saved !== 'boolean') throw new Error('접수 기록의 저장 여부를 확인할 수 없습니다.');
  return true;
}

export function receiptLabel(receivedSaveRecord) {
  if (receivedSaveRecord.state === BILLBOARD_RECEIPT_MISSING) return '접수 기록 미확인';
  if (receivedSaveRecord.state !== BILLBOARD_RECEIPT_COMPLETED || typeof receivedSaveRecord.saved !== 'boolean') {
    return '저장 결과 미확인';
  }
  return receivedSaveRecord.saved ? '저장 완료' : '저장되지 않음';
}

export function billboardSaveNotice(receivedSaveRecord, currentRequestIdentifier) {
  const ledgerStatusNotice = receivedSaveRecord?.ledger_status_at_save === BILLBOARD_LEDGER_PENDING
    ? ' · 저장 당시 원장 반영 대기' : '';
  return `속성 저장 완료 · 접수 ${currentRequestIdentifier}${ledgerStatusNotice}`;
}
