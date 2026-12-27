import { receiptState } from './proposalReceiptStatus.mjs';

export const writerStage = Object.freeze({
  queued: 'queued',
  preparing: 'preparing',
  indexing: 'indexing',
  searching: 'searching',
  reasoning: 'reasoning',
  review: 'review',
  completed: 'completed',
  applied: 'applied',
  failed: 'failed',
  interrupted: 'interrupted',
});

export const writerChangeKind = Object.freeze({ apply: 'apply', delete: 'delete' });
export const writerChangeStatus = Object.freeze({ applied: 'applied', deleted: 'deleted' });

// 제출 응답과 재조회 모두 유효한 작가 작업 ID가 있어야 결과 화면으로 이동한다.
export function hasAcceptedWriterJob(record) {
  return record.state === receiptState.accepted && /^\d{8}-\d{6}-[a-f0-9]{8}$/.test(record.job_id || '');
}
