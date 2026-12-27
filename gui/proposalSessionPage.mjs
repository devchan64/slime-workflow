const COMPLETED_JOB_STATUS = 'completed';
export const SESSION_PAGE_LIMIT = 6;

export function proposalPageRequest({ session, offset, snapshot }) {
  return { session_id: session, offset, limit: SESSION_PAGE_LIMIT, snapshot };
}

export function isCompleteProposalMessage(sessionMessageRecord) {
  const sourceJobRecord = sessionMessageRecord.job;
  return (
    sessionMessageRecord.session_job_unique === true &&
    sourceJobRecord?.status?.status === COMPLETED_JOB_STATUS &&
    !sourceJobRecord.final_response_truncated
  );
}

// 같은 작업 번호라도 스냅샷이나 페이지가 달라지면 이전 화면의 제안으로 저장하지 않는다.
export function hasUniqueSessionProposal(
  sessionHistoryPage,
  { session, offset, snapshot, job },
  matchesProposalBody,
) {
  if (
    sessionHistoryPage.id !== session ||
    sessionHistoryPage.offset !== offset ||
    sessionHistoryPage.snapshot !== snapshot ||
    !Array.isArray(sessionHistoryPage.messages)
  )
    return false;
  const matchingProposalMessages = sessionHistoryPage.messages.filter((sessionMessageRecord) => {
    const sourceJobRecord = sessionMessageRecord.job;
    return (
      sessionMessageRecord.job_id === job &&
      isCompleteProposalMessage(sessionMessageRecord) &&
      matchesProposalBody(sourceJobRecord.final_response)
    );
  });
  return matchingProposalMessages.length === 1;
}

export function matchesProposalMarker(proposalMarkerName) {
  const expectedProposalMarker = `HERMES_${proposalMarkerName}_PROPOSAL`;
  return (finalResponseText) =>
    typeof finalResponseText === 'string' && finalResponseText.includes(expectedProposalMarker);
}
