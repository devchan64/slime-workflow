import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createMapReceiptLookup, prepareReceiptInput} from '../../gui/mapReceiptLookup.mjs';

const originalRequestHash = 'a'.repeat(64);
const validReceiptInput = prepareReceiptInput(' id ', ' ' + originalRequestHash.toUpperCase() + ' ');

function observeReceiptLookup() {
  const receivedLookupNotices = [];
  const lookupBusyChanges = [];
  const mapReceiptLookup = createMapReceiptLookup({
    setLookupBusy: isLookupBusy => lookupBusyChanges.push(isLookupBusy),
    setReceiptNotice: currentReceiptNotice => receivedLookupNotices.push(currentReceiptNotice),
  });
  return {...mapReceiptLookup, receivedLookupNotices, lookupBusyChanges};
}

test('빈 ID와 잘못된 해시는 보내지 않고 유효한 입력은 정규화해 조회한다', async receiptTestContext => {
  const receiptRequestFetch = receiptTestContext.mock.method(globalThis, 'fetch', async () =>
    Response.json({state: 'matched', request_sha256: originalRequestHash}));
  const {lookupMapReceipt} = observeReceiptLookup();
  await lookupMapReceipt(prepareReceiptInput(' ', originalRequestHash));
  await lookupMapReceipt(prepareReceiptInput('id', 'g'.repeat(64)));
  await lookupMapReceipt(validReceiptInput);
  assert.equal(receiptRequestFetch.mock.callCount(), 1);
  assert.deepEqual(JSON.parse(receiptRequestFetch.mock.calls[0].arguments[1].body), {
    service: 'hermes-agent', command: 'hermes-map-database-receipt',
    payload: {database_request_id: 'id', request_sha256: originalRequestHash},
  });
});

test('입력이 바뀌면 이전 조회의 성공과 실패를 모두 무시하고 중복 전송을 막는다', async receiptTestContext => {
  const receiptRequestFetch = receiptTestContext.mock.method(globalThis, 'fetch');
  for (const shouldRejectRequest of [true, false]) {
    const pendingReceiptResponse = Promise.withResolvers();
    receiptRequestFetch.mock.mockImplementation(() => pendingReceiptResponse.promise);
    receiptRequestFetch.mock.resetCalls();
    const receiptLookupState = observeReceiptLookup();
    const pendingReceiptLookup = receiptLookupState.lookupMapReceipt(validReceiptInput);
    await receiptLookupState.lookupMapReceipt(validReceiptInput);
    assert.equal(receiptRequestFetch.mock.callCount(), 1);
    receiptLookupState.invalidateReceiptInput();
    if (shouldRejectRequest) pendingReceiptResponse.reject(new Error('실패'));
    else pendingReceiptResponse.resolve(Response.json({state: 'matched', request_sha256: originalRequestHash}));
    await pendingReceiptLookup;
    assert.deepEqual(receiptLookupState.receivedLookupNotices.filter(Boolean), []);
    assert.deepEqual(receiptLookupState.lookupBusyChanges, [true, false]);
  }
});

test('접수 상태별 의미를 구분하고 해시나 상태가 잘못된 응답은 오류로 안내한다', async receiptTestContext => {
  const receiptRequestFetch = receiptTestContext.mock.method(globalThis, 'fetch');
  for (const [receiptStateCode, returnedRequestHash, expectedNoticeRole, expectedNoticeText] of [
    ['matched', originalRequestHash, 'status', /파일 동기화 상태는 별도/],
    ['mismatch', originalRequestHash, 'status', /기록이 다릅니다/],
    ['not_found', originalRequestHash, 'status', /재접수가 안전하다는 뜻은 아닙니다/],
    ['matched', 'b'.repeat(64), 'alert', /확인할 수 없습니다/],
    ['unknown', originalRequestHash, 'alert', /확인할 수 없습니다/],
  ]) {
    receiptRequestFetch.mock.mockImplementation(async () =>
      Response.json({state: receiptStateCode, request_sha256: returnedRequestHash}));
    const {lookupMapReceipt, receivedLookupNotices} = observeReceiptLookup();
    await lookupMapReceipt(validReceiptInput);
    const finalLookupNotice = receivedLookupNotices.at(-1);
    assert.equal(finalLookupNotice.role, expectedNoticeRole);
    assert.match(finalLookupNotice.message, expectedNoticeText);
  }
});

test('콘텐츠 서비스 주소 설정 오류는 입력 오류와 구분해 안내한다', async receiptTestContext => {
  receiptTestContext.mock.method(globalThis, 'fetch', async () => {
    throw Error('SLIME_CONTENT_SERVICE_ORIGIN에 콘텐츠 API origin을 지정하세요.');
  });
  const {lookupMapReceipt, receivedLookupNotices} = observeReceiptLookup();
  await lookupMapReceipt(validReceiptInput);
  const finalLookupNotice = receivedLookupNotices.at(-1);
  assert.equal(finalLookupNotice.role, 'alert');
  assert.match(finalLookupNotice.message, /콘텐츠 서비스 주소.*서비스 설정/);
  assert.doesNotMatch(finalLookupNotice.message, /SLIME_CONTENT_SERVICE_ORIGIN/);
});

test('시간 초과는 안내하고 화면 종료 후에는 상태를 갱신하지 않는다', async receiptTestContext => {
  receiptTestContext.mock.timers.enable({apis: ['setTimeout']});
  receiptTestContext.mock.method(globalThis, 'fetch', () => new Promise(() => {}));
  const receiptLookupState = observeReceiptLookup();
  const timedOutLookup = receiptLookupState.lookupMapReceipt(validReceiptInput);
  receiptTestContext.mock.timers.tick(30_000);
  await timedOutLookup;
  assert.match(receiptLookupState.receivedLookupNotices.at(-1).message, /시간이 초과/);
  const cancelledReceiptLookup = receiptLookupState.lookupMapReceipt(validReceiptInput);
  receiptLookupState.cancelReceiptLookup();
  await cancelledReceiptLookup;
  assert.equal(receiptLookupState.receivedLookupNotices.at(-1), null);
  assert.deepEqual(receiptLookupState.lookupBusyChanges, [true, false, true]);
});
