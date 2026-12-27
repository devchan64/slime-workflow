import test from 'node:test';
import assert from 'node:assert/strict';
import {saveSheet} from '../../gui/sheetUpdate.js';

test('시트 저장 응답이 유실되면 같은 요청 ID로 조회만 하고 미확인 응답에서 멈춘다', async () => {
  const calls = [];
  const command = async (service, action, payload) => {
    calls.push(payload);
    if (calls.length === 1) throw new TypeError('connection lost');
    return {status:'unconfirmed'};
  };
  await assert.rejects(saveSheet({path:'sheet.png'}, new AbortController().signal, () => {}, command), /완료 기록/);
  assert.equal(calls.length, 2);
  assert.ok(calls[0].requestId);
  assert.deepEqual(calls[1], {requestId:calls[0].requestId, path:'sheet.png', statusOnly:true});
});
