import {test} from 'node:test';
import assert from 'node:assert/strict';
import {startContentStatusRequest, validContentStatus} from '../../gui/contentStatusRequest.mjs';

function observeContentStatus() {
  const statusRequestEvents = [];
  const cancelStatusRequest = startContentStatusRequest({
    onStatusReceived: contentStatusRecord => statusRequestEvents.push(contentStatusRecord),
    onRequestFailed: statusErrorMessage => statusRequestEvents.push(statusErrorMessage),
    onRequestFinished: () => statusRequestEvents.push('완료'),
  });
  return {statusRequestEvents, cancelStatusRequest};
}

test('콘텐츠 DB 조회가 메시지 없이 실패해도 오류를 표시하고 대기를 해제한다', async statusTestContext => {
  statusTestContext.mock.method(globalThis, 'fetch', async () => { throw null; });
  const {statusRequestEvents} = observeContentStatus();
  await new Promise(resolveNextTurn => setImmediate(resolveNextTurn));
  assert.match(statusRequestEvents[0], /요청을 처리할 수 없습니다/);
  assert.equal(statusRequestEvents[1], '완료');
});

test('DB 연결 실패 시에도 유효한 로컬 맵 결과를 전달한다', async statusTestContext => {
  const localMapStatus = {status: 'unavailable', map_sources: {status: 'matched', checked_files: 3, mismatched_files: 0}};
  statusTestContext.mock.method(globalThis, 'fetch', async () => Response.json(localMapStatus));
  const {statusRequestEvents} = observeContentStatus();
  await new Promise(resolveNextTurn => setImmediate(resolveNextTurn));
  assert.deepEqual(statusRequestEvents, [localMapStatus, '완료']);
});

test('잘못된 세대·맵 검사 수·중단 파일은 이전 조회 결과를 대체할 수 없다', () => {
  const pendingLedgerStatus = {status: 'available', generation: 5, ledger_generation: 4, pending: true};
  assert.ok(validContentStatus(pendingLedgerStatus));
  for (const invalidStatusFields of [
    {pending: false}, {ledger_generation: 6}, {latest: {state: 'running'}},
    {map_sources: {status: 'matched', checked_files: 2, mismatched_files: 1}},
    {map_sources: {status: 'mismatch', checked_files: 1, mismatched_files: 2}},
    {map_sources: {status: 'matched'}}, {map_save: {file_details: [{path: 'map'}]}},
  ]) assert.equal(validContentStatus({...pendingLedgerStatus, ...invalidStatusFields}), false);
});

test('화면을 떠난 뒤 도착한 응답은 새 화면의 상태를 변경하지 않는다', async statusTestContext => {
  const pendingStatusResponse = Promise.withResolvers();
  statusTestContext.mock.method(globalThis, 'fetch', () => pendingStatusResponse.promise);
  const {statusRequestEvents, cancelStatusRequest} = observeContentStatus();
  cancelStatusRequest();
  pendingStatusResponse.resolve(Response.json({status: 'unavailable'}));
  await new Promise(resolveNextTurn => setImmediate(resolveNextTurn));
  assert.deepEqual(statusRequestEvents, []);
});

test('화면을 보고 있는 동안 30초가 지나면 시간 초과를 알리고 대기를 해제한다', async statusTestContext => {
  statusTestContext.mock.timers.enable({apis: ['setTimeout']});
  statusTestContext.mock.method(globalThis, 'fetch', () => new Promise(() => {}));
  const {statusRequestEvents} = observeContentStatus();
  statusTestContext.mock.timers.tick(29_999);
  await new Promise(resolveNextTurn => setImmediate(resolveNextTurn));
  assert.deepEqual(statusRequestEvents, []);
  statusTestContext.mock.timers.tick(1);
  await new Promise(resolveNextTurn => setImmediate(resolveNextTurn));
  assert.match(statusRequestEvents[0], /시간이 초과/);
  assert.equal(statusRequestEvents[1], '완료');
});
