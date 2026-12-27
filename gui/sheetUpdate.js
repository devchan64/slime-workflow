import { managementCommandIds, managementServiceIds } from './managementIds.mjs';
import { managementCommand, untilAborted } from './managementCommand.js';

const UNCONFIRMED_RECEIPT = 'unconfirmed';
const MAX_RECEIPT_CHECKS = 10;

// 응답 유실 시 최초 요청 ID로 상태만 확인한다. 저장 명령은 재전송하지 않는다.
export async function saveSheet(request, signal, onCheck, command = managementCommand) {
  const requestId = crypto.randomUUID().replaceAll('-', '');
  const send = (payload, abort) =>
    untilAborted(
      command(managementServiceIds.characterAnimation, managementCommandIds.sheetUpdate, payload, {
        signal: abort,
      }),
      abort,
    );
  const deadline = AbortSignal.timeout(90000);
  try {
    return await send({ ...request, requestId }, AbortSignal.any([signal, deadline]));
  } catch (problem) {
    signal.throwIfAborted();
    if (
      !deadline.aborted &&
      !(problem instanceof TypeError) &&
      !/시간 초과|시간이 초과|응답을 확인할 수 없|게이트웨이 연결 실패|timeout/i.test(problem.message)
    )
      throw problem;
  }
  onCheck();
  const check = AbortSignal.any([signal, AbortSignal.timeout(30000)]);
  for (let attempt = 0; attempt < MAX_RECEIPT_CHECKS; attempt++) {
    try {
      const result = await send({ requestId, path: request.path, statusOnly: true }, check);
      if (result.id && result.path === request.path) return result;
      if (result.status === UNCONFIRMED_RECEIPT) break;
    } catch {
      if (check.aborted) break;
    }
    if (attempt + 1 < MAX_RECEIPT_CHECKS)
      await untilAborted(new Promise((resolve) => setTimeout(resolve, 2000)), check).catch(() => {});
    if (check.aborted) break;
  }
  throw new Error('자동 조회에서 완료 기록을 확인하지 못했습니다. 요청 ID ' + requestId);
}
