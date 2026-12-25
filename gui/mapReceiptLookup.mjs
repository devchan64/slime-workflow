import {HERMES_AGENT_SERVICE, MAP_DATABASE_RECEIPT_COMMAND} from "./contentQueryCommands.mjs";
import {managementCommand, untilAborted} from "./managementCommand.js";
import {isContentOriginError, requestErrorMessage} from "./requestError.mjs";

const RECEIPT_LOOKUP_TIMEOUT_MS = 30_000;
const RECEIPT_STATE_MESSAGES = new Map([
  ["matched", "DB 접수의 요청 해시가 일치합니다. 파일 동기화 상태는 별도로 확인하세요."],
  ["mismatch", "보관한 요청 해시와 DB 접수 기록이 다릅니다. 원래 요청을 확인하세요."],
  ["not_found", "조회 시점에 DB 접수 기록이 없습니다. 진행 중인 저장이 없거나 재접수가 안전하다는 뜻은 아닙니다. 작업 상태를 확인하세요."],
]);

export function validMapReceiptId(databaseRequestId) {
  if (typeof databaseRequestId !== "string") return false;
  // 서버와 동일하게 이모지 등도 유니코드 코드 포인트 단위로 센다.
  const requestIdLength = Array.from(databaseRequestId.trim()).length;
  return requestIdLength > 0 && requestIdLength <= 180;
}

export function prepareReceiptInput(databaseRequestId, originalRequestHash) {
  const normalizedRequestId = databaseRequestId.trim();
  const normalizedRequestHash = originalRequestHash.trim().toLowerCase();
  return {
    database_request_id: normalizedRequestId,
    request_sha256: normalizedRequestHash,
    validRequestId: validMapReceiptId(normalizedRequestId),
    validRequestHash: /^[a-f0-9]{64}$/.test(normalizedRequestHash),
  };
}

function receiptFailureMessage(receiptLookupError, requestTimedOut) {
  if (requestTimedOut) return "DB 접수 조회 시간이 초과됐습니다. 다시 확인하세요.";
  if (isContentOriginError(receiptLookupError)) {
    return requestErrorMessage(receiptLookupError);
  }
  return "DB 접수를 확인할 수 없습니다. 요청 ID·해시와 에셋 서비스 연결을 확인하세요.";
}

// 입력 변경은 결과 표시만 무효화한다. 화면을 떠날 때는 대기 중인 요청도 중단한다.
export function createMapReceiptLookup({setLookupBusy, setReceiptNotice}) {
  let activeReceiptRequest = null;

  function invalidateReceiptInput() {
    if (activeReceiptRequest) activeReceiptRequest.inputChanged = true;
    setReceiptNotice(null);
  }

  function cancelReceiptLookup() {
    activeReceiptRequest?.controller.abort();
    activeReceiptRequest = null;
  }

  async function lookupMapReceipt(receiptInputValues) {
    if (activeReceiptRequest || !receiptInputValues.validRequestId || !receiptInputValues.validRequestHash) return;
    const {database_request_id, request_sha256} = receiptInputValues;
    const currentReceiptRequest = {controller: new AbortController(), inputChanged: false};
    const {signal} = currentReceiptRequest.controller;
    const receiptTimeoutTimer = setTimeout(() => currentReceiptRequest.controller.abort(), RECEIPT_LOOKUP_TIMEOUT_MS);
    activeReceiptRequest = currentReceiptRequest;
    setLookupBusy(true);
    setReceiptNotice(null);

    try {
      const pendingReceiptRequest = managementCommand(
        HERMES_AGENT_SERVICE, MAP_DATABASE_RECEIPT_COMMAND, {database_request_id, request_sha256}, {signal}
      );
      const receiptLookupResponse = await untilAborted(pendingReceiptRequest, signal);
      const receiptStateMessage = RECEIPT_STATE_MESSAGES.get(receiptLookupResponse?.state);
      // mismatch도 정상 조회 결과다. 응답에는 이번 조회에 사용한 해시가 그대로 돌아와야 한다.
      if (!receiptStateMessage || receiptLookupResponse.request_sha256 !== request_sha256) throw new Error();
      if (activeReceiptRequest === currentReceiptRequest && !currentReceiptRequest.inputChanged) {
        setReceiptNotice({role: "status", message: receiptStateMessage});
      }
    } catch (receiptLookupError) {
      if (activeReceiptRequest === currentReceiptRequest && !currentReceiptRequest.inputChanged) {
        setReceiptNotice({role: "alert", message: receiptFailureMessage(receiptLookupError, signal.aborted)});
      }
    } finally {
      clearTimeout(receiptTimeoutTimer);
      if (activeReceiptRequest === currentReceiptRequest) {
        activeReceiptRequest = null;
        setLookupBusy(false);
      }
    }
  }

  return {lookupMapReceipt, invalidateReceiptInput, cancelReceiptLookup};
}
