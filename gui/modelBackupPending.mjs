import { backupJobState, backupOperation, backupTarget } from './modelBackupIds.mjs';
import { managementCommandIds } from './managementIds.mjs';

export const pendingBackupStorageKey = 'model-backup-pending';
const pendingBackupCommands = new Set([
  managementCommandIds.backupSync,
  managementCommandIds.backupVerify,
  managementCommandIds.backupResume,
]);
const backupVerificationTargets = new Set(Object.values(backupTarget));
const backupReceiptStates = new Set(Object.values(backupJobState));

// 새 접수는 요청 ID로, 중단된 동기화 재개는 기존 작업 ID로 복원한다.
export function readPendingBackupRequest(storage) {
  try {
    const request = JSON.parse(storage.getItem(pendingBackupStorageKey) || 'null');
    if (!request || !pendingBackupCommands.has(request.command)) return null;
    const payload = request.payload;
    if (request.command === managementCommandIds.backupResume) {
      if (
        !payload ||
        Object.keys(payload).length !== 1 ||
        !/^[0-9a-f]{32}$/.test(payload.job_id) ||
        typeof request.model !== 'string' ||
        !request.model
      )
        return null;
      return request;
    }
    if (
      !payload ||
      typeof payload.model !== 'string' ||
      !payload.model ||
      !/^[0-9a-f]{32}$/.test(payload.request_id)
    )
      return null;
    const allowed =
      request.command === managementCommandIds.backupSync
        ? ['model', 'request_id']
        : ['model', 'request_id', 'target'];
    if (Object.keys(payload).some((key) => !allowed.includes(key))) return null;
    if (
      request.command === managementCommandIds.backupVerify &&
      !backupVerificationTargets.has(payload.target)
    )
      return null;
    return request;
  } catch {
    return null;
  }
}

export function validateBackupReceipt(request, receipt) {
  const resume = request.command === managementCommandIds.backupResume;
  const expectedJobId = resume ? request.payload.job_id : request.payload.request_id;
  const expectedModel = resume ? request.model : request.payload.model;
  const expectedOperation = request.command === managementCommandIds.backupSync || resume ? backupOperation.sync : backupOperation.verify;
  if (
    !receipt ||
    receipt.job_id !== expectedJobId ||
    receipt.model !== expectedModel ||
    receipt.operation !== expectedOperation ||
    !backupReceiptStates.has(receipt.status)
  ) {
    throw new Error('접수 응답이 요청과 일치하지 않습니다. 이력에서 작업을 확인하세요.');
  }
  if (receipt.target !== undefined && receipt.target !== (request.payload.target || backupTarget.canonical)) {
    throw new Error('접수 응답의 검증 대상이 요청과 일치하지 않습니다. 이력에서 작업을 확인하세요.');
  }
  return receipt;
}
