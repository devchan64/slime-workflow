import { untilAborted } from './managementCommand.js';

const ABORT_ERROR = 'AbortError';
export const PRIORITY_REQUEST_PREFIX = 'priority_';
export const priorityReceiptState = Object.freeze({
  notFound: 'not_found',
  completed: 'completed',
  unknown: 'unknown',
});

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
    (receipt?.state === priorityReceiptState.completed || receipt?.state === priorityReceiptState.unknown) &&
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
        if (controller.signal.aborted) throw new DOMException('조회가 중단됐습니다.', ABORT_ERROR);
        return verify?.();
      }),
      controller.signal,
    );
    if (controller.signal.aborted) throw new DOMException('조회가 중단됐습니다.', ABORT_ERROR);
  } catch (error) {
    if (timedOut)
      throw new Error('요청 전 대상 확인 시간이 초과됐습니다. 순서 변경 요청은 보내지 않았습니다.');
    if (error.name === ABORT_ERROR) throw error;
    throw new Error(error.message + ' · 순서 변경 요청은 보내지 않았습니다.');
  } finally {
    clearTimeout(timer);
  }
}

// 접수 완료 후 관측이 실패해도 이미 성공한 변경을 재전송하지 않는다.
export async function priorityReceiptNotice(request, readPreview, signal) {
  const accepted = "순서 변경 접수 완료 · " + request.request_id;
  try {
    const ticket = await untilAborted(readPreview(), signal);
    if (ticket?.service === request.service && ticket.job_id === request.id &&
        Number.isInteger(ticket.queue_position) && Number.isInteger(ticket.queue_count) &&
        ticket.queue_position > 0 && ticket.queue_position <= ticket.queue_count) {
      const reason = typeof ticket.wait_reason === "string" && ticket.wait_reason.trim()
        ? ticket.wait_reason : "확인 중";
      return accepted + " · 현재 대기 순위 " + ticket.queue_position + " / " + ticket.queue_count +
        " · 대기 사유 " + reason + (ticket.observed_at ? " · 조회 " + ticket.observed_at : "");
    }
  } catch {
    // 예약으로 넘어가면 대기 티켓이 사라질 수 있다.
  }
  return accepted + " · 현재 대기 순위와 사유를 확인할 수 없습니다. 작업 상태를 조회하세요.";
}
