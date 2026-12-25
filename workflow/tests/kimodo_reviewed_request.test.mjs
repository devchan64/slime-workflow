import test from 'node:test';
import assert from 'node:assert/strict';
import {submitReviewedKimodoRequest} from '../../gui/kimodoReviewedRequest.mjs';

test('Kimodo 검토 원문의 소수점과 메타데이터의 따옴표를 보존한다', async testContextValue => {
  const reviewedRequestJson = '{"scale":1.0,"angles":[-0.0, 3.00]}';
  const requestMetadataFields = {session_id:'a"b', resident_id:'model'};
  testContextValue.mock.method(globalThis, 'fetch', async (requestTargetUrl, requestBodyOptions) => {
    assert.equal(requestTargetUrl, '/management/command');
    assert.ok(requestBodyOptions.body.includes(reviewedRequestJson));
    assert.deepEqual(JSON.parse(requestBodyOptions.body), {
      service:'hermes-agent', command:'hermes-gpu-handoff-preview',
      payload:{...requestMetadataFields, request:JSON.parse(reviewedRequestJson)},
    });
    return {ok:true,json:async()=>({review:true})};
  });
  assert.deepEqual(await submitReviewedKimodoRequest('hermes-gpu-handoff-preview',requestMetadataFields,reviewedRequestJson),{review:true});
});

test('직접 접수 실패는 상태 조회를 안내하고 양도 실패는 서버 사유를 전달한다', async testContextValue => {
  testContextValue.mock.method(globalThis, 'fetch', async () => ({ok:false,json:async()=>({detail:'양도 불가'})}));
  await assert.rejects(submitReviewedKimodoRequest('hermes-delegate-kimodo',{request_id:'x'},'{}'),/접수 상태/);
  await assert.rejects(submitReviewedKimodoRequest('hermes-gpu-handoff-approve',{request_id:'x'},'{}'),/양도 불가/);
});
