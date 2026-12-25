import { test } from 'node:test';
import assert from 'node:assert/strict';
import { loadDocumentRelationPage } from '../../gui/documentRelationPage.mjs';
import { managementCommandIds } from '../../gui/managementIds.mjs';

const approvalRequest = { offset: 20, command: managementCommandIds.hermesRelationApprove, id: 'row' };

test('승인 후 조회만 실패하면 이전 행을 폐기하고 목록만 다시 읽는다', async () => {
  const calls = [];
  const send = async (service, command, payload) => {
    calls.push([service, command, payload]);
    if (calls.length === 2) throw new Error('목록 조회 실패');
    return { items: [] };
  };
  const result = await loadDocumentRelationPage(approvalRequest, send);
  assert.equal(result.changeApplied, true);
  assert.equal(result.page, null);
  assert.match(result.refreshError.message, /목록 조회 실패/);
  const retry = await loadDocumentRelationPage({ offset: 20 }, send);
  assert.deepEqual(retry.page.items, []);
  assert.deepEqual(calls, [
    ['hermes-agent', 'hermes-relation-approve', { id: 'row' }],
    ['hermes-agent', 'hermes-relation-list', { offset: 20 }],
    ['hermes-agent', 'hermes-relation-list', { offset: 20 }],
  ]);
});

test('변경 실패를 목록 갱신 성공으로 덮지 않는다', async () => {
  const calls = [];
  await assert.rejects(
    loadDocumentRelationPage(approvalRequest, async (_, command) => {
      calls.push(command);
      throw new Error('승인 실패');
    }),
    /승인 실패/,
  );
  assert.deepEqual(calls, ['hermes-relation-approve']);
});
