import { managementCommand, untilAborted } from './managementCommand.js';
import { managementCommandIds, managementServiceIds } from './managementIds.mjs';
import { requestErrorMessage } from './requestError.mjs';

export const keyframeReceipt = Object.freeze({
  completed: 'completed',
  unknown: 'unknown',
  notFound: 'not_found',
});

export function matchesKeyframeReceipt(value, requestId) {
  return value.request_id === requestId && Object.values(keyframeReceipt).includes(value.state);
}

// 저장 응답이 끊겨도 서버에서 이미 접수했을 수 있다. 재전송 전에 같은 요청 ID로 접수를 확인한다.
export async function requestKimodoKeyframe(command, payload, sendCommand = managementCommand) {
  const controller = new AbortController();
  const { signal } = controller;
  const timeout = setTimeout(() => controller.abort(), 30_000);
  try {
    const response = sendCommand(managementServiceIds.hermesAgent, command, payload, { signal });
    return await untilAborted(response, signal);
  } catch (problem) {
    if (command === managementCommandIds.hermesKimodoKeyframeSave) {
      const reason = signal.aborted ? '저장 응답 시간이 초과됐습니다.' : requestErrorMessage(problem);
      throw new Error(reason + ' 저장 접수 조회로 처리 여부를 확인하세요.');
    }
    if (signal.aborted) throw new Error('키프레임 조회 시간이 초과됐습니다. 다시 확인하세요.');
    throw problem;
  } finally {
    clearTimeout(timeout);
  }
}
