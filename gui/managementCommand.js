import {managementRequestPaths} from './managementPaths.mjs';
import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";

const WRITER_COMMAND_PREFIX = "writer-";
const WRITER_TOKEN_HEADER = "X-Writer-Token";
const JSON_MEDIA_TYPE = "application/json";
const queuedSheetReadCommands = new Set([managementCommandIds.sheetSearch, managementCommandIds.sheetImage]);
const publicWriterCommands = new Set([managementCommandIds.writerState, managementCommandIds.writerToken]);

// 편집기와 전투 미리보기가 공유하는 시트 조회만 동시 실행 수를 제한한다.
const MAX_CONCURRENT_SHEET_READS = 2;
const pendingSheetReads = [];
let runningSheetReadCount = 0;
const WRITER_SESSION_ERROR = "작가 세션을 확인하지 못했습니다. 화면을 다시 열고 시도하세요.";

// 화면의 대기만 끝낸다. 이미 시작한 작업의 중단은 호출자가 전달한 signal에 달려 있다.
export async function untilAborted(pendingOperationPromise, abortSignalSource) {
  const createAbortError = () => new DOMException("시간 초과 또는 화면 종료", "AbortError");
  if (abortSignalSource.aborted) {
    // 이미 시작된 작업이 나중에 실패해도 처리되지 않은 거부로 남기지 않는다.
    Promise.resolve(pendingOperationPromise).catch(() => {});
    throw createAbortError();
  }

  let handleOperationAbort;
  const waitForAbort = new Promise((_, rejectOnAbort) => {
    handleOperationAbort = () => rejectOnAbort(createAbortError());
    abortSignalSource.addEventListener("abort", handleOperationAbort, {once: true});
  });
  try {
    return await Promise.race([pendingOperationPromise, waitForAbort]);
  } finally {
    abortSignalSource.removeEventListener("abort", handleOperationAbort);
  }
}

function drainSheetReadQueue() {
  while (runningSheetReadCount < MAX_CONCURRENT_SHEET_READS && pendingSheetReads.length) {
    const {startSheetRead, resolveSheetRead, rejectSheetRead} = pendingSheetReads.shift();
    runningSheetReadCount++;
    startSheetRead().then(resolveSheetRead, rejectSheetRead).finally(() => {
      runningSheetReadCount--;
      drainSheetReadQueue();
    });
  }
}

export async function managementCommand(service, command, payload = {}, {signal, shouldStart} = {}) {
  // 대기 중 선택이 바뀔 수 있으므로 실제 실행 시점에 검사한다.
  async function startSelectedCommand() {
    if (shouldStart && !shouldStart()) throw new DOMException("선택 변경", "AbortError");
    return sendManagementCommand(service, command, payload, signal);
  }

  const isSheetRead = service === managementServiceIds.characterAnimation && queuedSheetReadCommands.has(command);
  if (!isSheetRead) return startSelectedCommand();

  signal?.throwIfAborted();
  const pendingSheetRead = new Promise((resolveSheetRead, rejectSheetRead) => {
    pendingSheetReads.push({startSheetRead: startSelectedCommand, resolveSheetRead, rejectSheetRead});
    drainSheetReadQueue();
  });
  return signal ? untilAborted(pendingSheetRead, signal) : pendingSheetRead;
}

async function sendManagementCommand(service, command, payload, signal) {
  signal?.throwIfAborted();
  const commandRequestHeaders = {"Content-Type": JSON_MEDIA_TYPE};
  const requiresWriterToken = service === managementServiceIds.writerAgent
    && command.startsWith(WRITER_COMMAND_PREFIX) && !publicWriterCommands.has(command);
  if (requiresWriterToken) {
    commandRequestHeaders[WRITER_TOKEN_HEADER] = await requestWriterToken(commandRequestHeaders, signal);
  }

  const commandHttpResponse = await fetch(managementRequestPaths.command, {
    method: "POST",
    headers: commandRequestHeaders,
    body: JSON.stringify({service, command, payload}),
    signal
  });
  return readManagementResponse(commandHttpResponse, command, signal);
}

// 세션 확인에 실패하면 원래 명령을 전송하지 않는다.
async function requestWriterToken(commandRequestHeaders, signal) {
  const writerTokenResponse = await fetch(managementRequestPaths.command, {
    method: "POST",
    headers: commandRequestHeaders,
    body: JSON.stringify({service: managementServiceIds.writerAgent, command: managementCommandIds.writerToken, payload: {}}),
    signal
  });
  let writerSessionData;
  try {
    writerSessionData = await writerTokenResponse.json();
  } catch {
    signal?.throwIfAborted();
    throw new Error(WRITER_SESSION_ERROR);
  }
  signal?.throwIfAborted();
  const writerSessionToken = writerSessionData?.csrf_token;
  if (!writerTokenResponse.ok || typeof writerSessionToken !== "string" || !writerSessionToken) {
    throw new Error(WRITER_SESSION_ERROR);
  }
  return writerSessionToken;
}

async function readManagementResponse(commandHttpResponse, command, signal) {
  // 일부 서비스는 성공한 로그 조회에만 일반 텍스트를 반환한다.
  if (commandHttpResponse.ok && command === managementCommandIds.logs
      && !commandHttpResponse.headers.get("content-type")?.includes(JSON_MEDIA_TYPE)) {
    return {log: await commandHttpResponse.text()};
  }

  let commandResponseBody;
  try {
    commandResponseBody = await commandHttpResponse.json();
  } catch {
    signal?.throwIfAborted();
    throw new Error("서버 응답을 확인할 수 없습니다. 다시 시도하세요.");
  }
  if (commandHttpResponse.ok) return commandResponseBody;

  const serverErrorMessage = [commandResponseBody?.error, commandResponseBody?.detail]
    .find(errorMessageField => typeof errorMessageField === "string" && errorMessageField.trim());
  throw new Error(serverErrorMessage || "요청을 처리할 수 없습니다.");
}
