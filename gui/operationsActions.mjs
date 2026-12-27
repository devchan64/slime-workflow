import {priorityReceiptState} from './verifyPriorityTarget.mjs';

export const operationFocus = Object.freeze({
  receipt:'receipt', review:'review', submit:'submit',
  capture:'capture', recovery:'recovery', inspection:'inspection',
});
export const operationEndpoint = Object.freeze({
  capture:'/management/assistant/operations-capture-status',
  inspection:'/management/assistant/operations-reservation-inspect',
});
const RECOVERY_PREFIX = 'recovery_';
const RECOVERY_RECEIPT = '/management/assistant/operations-recovery-receipt/';
const PRIORITY_RECEIPT = '/management/assistant/operations-priority-receipt/';

export function operationReceiptPath(requestId) {
  const id = requestId.trim();
  const base = id.startsWith(RECOVERY_PREFIX) ? RECOVERY_RECEIPT : PRIORITY_RECEIPT;
  return base + encodeURIComponent(id);
}

// 우선순위 변경은 접수 시점의 대기표 리비전까지 일치해야 완료로 표시한다.
export function completedPriority(receipt, request) {
  return receipt.state === priorityReceiptState.completed &&
    receipt.request_id === request.request_id && receipt.job_id === request.id &&
    receipt.service === request.service && receipt.ticket_revision === request.ticket_revision;
}

export function completedRecovery(receipt, request) {
  return receipt.state === priorityReceiptState.completed &&
    receipt.request_id === request.request_id && receipt.service === request.service &&
    receipt.job_id === request.job_id;
}
