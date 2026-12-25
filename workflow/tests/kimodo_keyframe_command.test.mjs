import { test } from 'node:test';
import assert from 'node:assert/strict';
import { requestKimodoKeyframe } from '../../gui/kimodoKeyframeCommand.mjs';
import { managementCommandIds } from '../../gui/managementIds.mjs';

test('저장 응답이 없으면 재전송하지 않고 같은 요청의 접수 조회를 안내한다', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const calls = [];
  const send = (service, command, payload) => {
    calls.push([service, command, payload.request_id]);
    return new Promise(() => {});
  };
  const payload = { request_id: 'request_001' };
  const pending = requestKimodoKeyframe(managementCommandIds.hermesKimodoKeyframeSave, payload, send);
  t.mock.timers.tick(30_000);
  await assert.rejects(pending, /저장 응답 시간이 초과.*저장 접수 조회/);
  assert.deepEqual(calls, [['hermes-agent', 'hermes-kimodo-keyframe-save', payload.request_id]]);
  const result = await requestKimodoKeyframe(
    managementCommandIds.hermesKimodoKeyframeReceipt,
    payload,
    async (_, command, request) => {
      assert.equal(command, 'hermes-kimodo-keyframe-receipt');
      assert.equal(request.request_id, payload.request_id);
      return { state: 'completed' };
    },
  );
  assert.equal(result.state, 'completed');
});
