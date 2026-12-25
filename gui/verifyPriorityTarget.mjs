import { untilAborted } from './managementCommand.js';

// 호출자가 Hermes 접두사를 붙인다. 여기서는 화면 콜백의 명령명만 관리한다.
export const priorityActionNames = Object.freeze({
  serviceReceipt: 'service-receipt',
  preview: 'priority-preview',
  receipt: 'priority-receipt',
  submit: 'priority-submit',
});

// unknown도 같은 티켓의 접수 기록이다. 완료를 확정할 때는 호출자가 상태를 추가로 확인한다.
export function matchesPriorityReceipt(receipt, service, jobId, request) {
  return (
    (receipt?.state === 'completed' || receipt?.state === 'unknown') &&
    receipt.request_id === request.request_id &&
    receipt.service === service &&
    receipt.job_id === jobId &&
    receipt.ticket_revision === request.ticket_revision
  );
}

export async function verifyPriorityTarget(verify, controller, timeoutMs = 30000) {
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  try {
    await untilAborted(
      Promise.resolve().then(() => {
        if (controller.signal.aborted) throw new DOMException('조회가 중단됐습니다.', 'AbortError');
        return verify?.();
      }),
      controller.signal,
    );
    if (controller.signal.aborted) throw new DOMException('조회가 중단됐습니다.', 'AbortError');
  } catch (error) {
    if (timedOut)
      throw new Error('요청 전 대상 확인 시간이 초과됐습니다. 순서 변경 요청은 보내지 않았습니다.');
    if (error.name === 'AbortError') throw error;
    throw new Error(error.message + ' · 순서 변경 요청은 보내지 않았습니다.');
  } finally {
    clearTimeout(timer);
  }
}
