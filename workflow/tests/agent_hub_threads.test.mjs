import test from 'node:test';
import assert from 'node:assert/strict';
import {buildSessionThreadIndex, resolveSessionCallerAgent, isUnreadHubMessage, runBoardOperation} from '../../gui/agentHubThreads.mjs';

test('답변은 원본 질문을 같은 세션에 묶되 직접 기록된 세션을 덮지 않는다', () => {
  const messageThreadIndex = buildSessionThreadIndex([
    {id: 1, peer_session_id: 'original'},
    {id: 3, peer_session_id: 'reply', refs: ['message:1', 'message:2', 'other:4']},
  ]);
  assert.deepEqual([...messageThreadIndex], [[1, 'original'], [3, 'reply'], [2, 'reply']]);
  assert.deepEqual(resolveSessionCallerAgent([{kind: 'review_result', from_agent: 'hermes', to_agent: 'codex'}]),
    {callerAgent: 'codex', peerCliAgent: 'hermes'});
  assert.equal(isUnreadHubMessage({to_agent: 'all'}, 'codex'), true);
  assert.equal(isUnreadHubMessage({to_agent: 'hermes'}, 'codex'), false);
});

test('보드 전환 후 도착한 응답은 목록과 오류 및 대기 상태를 갱신하지 않는다', async () => {
  for (const shouldRejectRequest of [true, false]) {
    let selectionStillCurrent = true;
    const unexpectedBoardUpdates = [];
    const pendingBoardRequest = runBoardOperation({
      isCurrentSelection: () => selectionStillCurrent,
      requestBoardData: async () => {
        if (shouldRejectRequest) throw new Error('stale');
        return ['old'];
      },
      applyBoardData: () => unexpectedBoardUpdates.push('messages'),
      reportBoardError: () => unexpectedBoardUpdates.push('error'),
      finishBoardRequest: () => unexpectedBoardUpdates.push('finish'),
    });
    selectionStillCurrent = false;
    await pendingBoardRequest;
    assert.deepEqual(unexpectedBoardUpdates, []);
  }
});
