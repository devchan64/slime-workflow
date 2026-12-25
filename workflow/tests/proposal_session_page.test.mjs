import test from 'node:test';
import assert from 'node:assert/strict';
import {
  hasUniqueSessionProposal,
  matchesProposalMarker,
  proposalPageRequest,
} from '../../gui/proposalSessionPage.mjs';

test('제안 작업이 중복되거나 검토한 대화 페이지가 바뀌면 저장 대상에서 제외한다', () => {
  const checkedProposalScope = { session: 'a', offset: 6, snapshot: 'b', job: 'c' };
  const originalProposalMessage = {
    job_id: 'c',
    session_job_unique: true,
    job: { status: { status: 'completed' }, final_response: 'HERMES_EFFECT_PROPOSAL' },
  };
  const reviewedSessionPage = { id: 'a', offset: 6, snapshot: 'b', messages: [originalProposalMessage] };
  const acceptsProposalPage = (candidateSessionPage) =>
    hasUniqueSessionProposal(candidateSessionPage, checkedProposalScope, matchesProposalMarker('EFFECT'));
  assert.deepEqual(proposalPageRequest(checkedProposalScope), {
    session_id: 'a',
    offset: 6,
    snapshot: 'b',
    limit: 6,
  });
  assert.equal(acceptsProposalPage(reviewedSessionPage), true);
  for (const changedPageFields of [
    { offset: 0 },
    { id: 'x' },
    { snapshot: 'x' },
    { messages: [] },
    { messages: [originalProposalMessage, originalProposalMessage] },
  ]) {
    assert.equal(acceptsProposalPage({ ...reviewedSessionPage, ...changedPageFields }), false);
  }
});
