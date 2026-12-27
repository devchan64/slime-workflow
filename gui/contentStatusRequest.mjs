import {databaseStatus, mapSourceStatus} from './contentStatusIds.mjs';
import {HERMES_AGENT_SERVICE, CONTENT_DATABASE_STATUS_COMMAND} from "./hermesQueryCommands.mjs";
import {managementCommand, untilAborted} from "./managementCommand.js";
import {requestErrorMessage} from "./requestError.mjs";

const CONTENT_STATUS_TIMEOUT_MS = 30_000;

function hasConsistentLedgerGeneration({generation, ledger_generation: ledgerGeneration, pending, latest}) {
  if (!Number.isInteger(generation) || generation < 0) return false;
  if (!Number.isInteger(ledgerGeneration) || ledgerGeneration < 0 || ledgerGeneration > generation) return false;
  // DB가 원장보다 앞선 경우에만 반영 대기 상태다.
  if (pending !== (generation > ledgerGeneration)) return false;
  return latest == null || (typeof latest.state === "string" && typeof latest.lease_expired === "boolean");
}

function hasConsistentMapCounts(source) {
  const checkedFileCount = source?.checked_files;
  const mismatchedFileCount = source?.mismatched_files;
  const hasComparisonResult = Object.values(mapSourceStatus).includes(source?.status);
  if (checkedFileCount == null) return !hasComparisonResult;
  if (!Number.isSafeInteger(checkedFileCount) || checkedFileCount < 0) return false;
  if (!Number.isSafeInteger(mismatchedFileCount) || mismatchedFileCount < 0 || mismatchedFileCount > checkedFileCount) {
    return false;
  }
  return !hasComparisonResult || (source.status === mapSourceStatus.matched) === (mismatchedFileCount === 0);
}

function hasValidFileDetails(mapSaveFiles) {
  if (mapSaveFiles == null) return true;
  return Array.isArray(mapSaveFiles) && mapSaveFiles.every(savedFileDetail =>
    typeof savedFileDetail?.path === "string"
    && typeof savedFileDetail.current === "string"
    && typeof savedFileDetail.backup === "string"
  );
}

// DB 연결이 끊겨도 로컬 맵 검사와 저장 중단 기록은 따로 제공된다.
export function validContentStatus(contentStatusRecord) {
  if (!Object.values(databaseStatus).includes(contentStatusRecord?.status)) return false;
  if (contentStatusRecord.note != null && typeof contentStatusRecord.note !== "string") return false;
  if (contentStatusRecord.status === databaseStatus.available && !hasConsistentLedgerGeneration(contentStatusRecord)) return false;
  return hasConsistentMapCounts(contentStatusRecord.map_sources) && hasValidFileDetails(contentStatusRecord.map_save?.file_details);
}

// 시간 초과는 사용자에게 알리고, 화면을 떠난 뒤에는 성공·실패 모두 무시한다.
export function startContentStatusRequest({onStatusReceived, onRequestFailed, onRequestFinished}) {
  const statusRequestController = new AbortController();
  const statusRequestSignal = statusRequestController.signal;
  let isRequestActive = true;
  const statusTimeoutTimer = setTimeout(() => statusRequestController.abort(), CONTENT_STATUS_TIMEOUT_MS);

  async function loadContentStatus() {
    try {
      const pendingStatusRequest = managementCommand(
        HERMES_AGENT_SERVICE, CONTENT_DATABASE_STATUS_COMMAND, {}, {signal: statusRequestSignal}
      );
      const contentStatusRecord = await untilAborted(pendingStatusRequest, statusRequestSignal);
      if (!validContentStatus(contentStatusRecord)) throw new Error("콘텐츠 DB 상태 형식을 확인할 수 없습니다.");
      if (isRequestActive && !statusRequestSignal.aborted) onStatusReceived(contentStatusRecord);
    } catch (statusRequestError) {
      if (!isRequestActive) return;
      onRequestFailed(statusRequestSignal.aborted
        ? "콘텐츠 DB 상태 조회 시간이 초과됐습니다. 다시 시도하세요."
        : requestErrorMessage(statusRequestError));
    } finally {
      clearTimeout(statusTimeoutTimer);
      if (isRequestActive) onRequestFinished();
    }
  }

  void loadContentStatus();
  return () => {
    isRequestActive = false;
    clearTimeout(statusTimeoutTimer);
    statusRequestController.abort();
  };
}
