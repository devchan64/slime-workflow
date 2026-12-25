export const hubAgentIds = Object.freeze({codex: 'codex', antigravity: 'antigravity', hermes: 'hermes'});
export const hubMessageKinds = Object.freeze({question: 'question', info: 'info', review: 'review_result'});
export const hubFilterModes = Object.freeze({all: 'all', unread: 'unread', sessions: 'sessions'});
export const hubDisplayTypes = Object.freeze({single: 'single', session: 'session'});
const ALL_AGENT_RECIPIENT = 'all';
const MESSAGE_REF_PATTERN = /^message:(\d+)$/;
const cliCallerAgents = new Set([hubAgentIds.codex, hubAgentIds.antigravity]);
const cliResponseKinds = new Set([hubMessageKinds.info, hubMessageKinds.review]);

export function isUnreadHubMessage(boardMessageRecord, selectedAgentId) {
  return !boardMessageRecord.read_at && (boardMessageRecord.to_agent === selectedAgentId || boardMessageRecord.to_agent === ALL_AGENT_RECIPIENT);
}

/** 메시지의 refs에서 참조된 원본 메시지 ID 목록을 추출한다. */
function extractReferencedMessageIds(boardMessageRecord) {
  const messageReferenceList = Array.isArray(boardMessageRecord?.refs) ? boardMessageRecord.refs : [];
  const referencedMessageIds = [];
  for (const messageReferenceValue of messageReferenceList) {
    const messageReferenceMatch = typeof messageReferenceValue === 'string' ? MESSAGE_REF_PATTERN.exec(messageReferenceValue.trim()) : null;
    if (messageReferenceMatch) referencedMessageIds.push(Number(messageReferenceMatch[1]));
  }
  return referencedMessageIds;
}

/**
 * peer_session_id와 message:ID 참조를 이용해 같은 CLI 세션의 질문·답변을 묶는다.
 * 답변에만 기록된 session_id를 원본 질문 메시지로 역전파해 스레드 단위로 조회한다.
 */
export function buildSessionThreadIndex(boardMessageList) {
  const messageSessionMap = new Map();
  for (const boardMessageRecord of boardMessageList) {
    const peerSessionId = (boardMessageRecord.peer_session_id || '').trim();
    if (peerSessionId) {
      messageSessionMap.set(boardMessageRecord.id, peerSessionId);
      for (const parentMessageId of extractReferencedMessageIds(boardMessageRecord)) {
        if (!messageSessionMap.has(parentMessageId)) {
          messageSessionMap.set(parentMessageId, peerSessionId);
        }
      }
    }
  }
  return messageSessionMap;
}

/** CLI 세션 스레드의 응답 주체(피어 CLI)와 호출 주체를 추정한다. */
export function resolveSessionCallerAgent(sessionThreadMessages) {
  for (const boardMessageRecord of sessionThreadMessages) {
    if (boardMessageRecord.kind === hubMessageKinds.question && cliCallerAgents.has(boardMessageRecord.from_agent)) {
      return {callerAgent: boardMessageRecord.from_agent, peerCliAgent: boardMessageRecord.to_agent};
    }
    if (cliResponseKinds.has(boardMessageRecord.kind) && cliCallerAgents.has(boardMessageRecord.to_agent)) {
      return {callerAgent: boardMessageRecord.to_agent, peerCliAgent: boardMessageRecord.from_agent};
    }
  }
  return {callerAgent: '', peerCliAgent: ''};
}

// 선택을 바꿨다가 돌아와도 이전 요청의 성공·실패·완료 콜백은 새 보드를 변경하지 않는다.
export async function runBoardOperation({isCurrentSelection, requestBoardData, applyBoardData, reportBoardError, finishBoardRequest}) {
  if (!isCurrentSelection()) return;
  try {
    const boardOperationResult = await requestBoardData();
    if (isCurrentSelection()) await applyBoardData(boardOperationResult);
  } catch (boardOperationError) {
    if (isCurrentSelection()) reportBoardError(boardOperationError.message);
  } finally {
    if (isCurrentSelection()) finishBoardRequest();
  }
}
