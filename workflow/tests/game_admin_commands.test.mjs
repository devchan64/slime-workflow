import {test} from 'node:test';
import assert from 'node:assert/strict';
import {
  GAME_REVIEW_COMMANDS, REVIEW_ACCOUNT_NAMES, prepareReviewPayload, sendReviewCommand,
} from '../../gui/ui/game_admin/reviewCommands.mjs';

test('검수 계정 범위와 읽기 전용 명령에는 변경 확인이 필요 없다', () => {
  assert.deepEqual(REVIEW_ACCOUNT_NAMES, Array.from({length: 10}, (_, reviewAccountIndex) => 'test0' + reviewAccountIndex));
  const reviewAccountFields = [['account', 'test01']];
  assert.deepEqual(prepareReviewPayload(GAME_REVIEW_COMMANDS.status, reviewAccountFields, assert.fail), {account: 'test01'});
  assert.deepEqual(prepareReviewPayload(GAME_REVIEW_COMMANDS.ready, [], assert.fail), {});
});

test('변경 요청은 확인 취소 시 중단하고 도주에는 손실 위험을 알린다', () => {
  for (const reviewCommandEntry of Object.values(GAME_REVIEW_COMMANDS)) {
    if (['review-ready', 'review-status'].includes(reviewCommandEntry.id)) continue;
    const commandInputFields = [['account', 'test01']];
    const cancelledReviewPayload = prepareReviewPayload(reviewCommandEntry, commandInputFields, confirmationMessageText => {
      if (reviewCommandEntry.id === 'review-flee') assert.match(confirmationMessageText, /체력과 전리품/);
      return false;
    });
    assert.equal(cancelledReviewPayload, null);
  }
});

test('재기동은 연결 중단을 확인한 경우에만 전용 확인값을 만든다', () => {
  const restartRequestPayload = prepareReviewPayload(GAME_REVIEW_COMMANDS.restart, [], confirmationMessageText => {
    assert.match(confirmationMessageText, /연결.*끊깁니다/);
    return true;
  });
  assert.deepEqual(restartRequestPayload, {confirm: 'restart-local-game'});
});

test('검수 단계와 HP는 숫자로, 계정과 장면 ID는 문자열로 전달한다', async reviewTestContext => {
  const reviewFetchMock = reviewTestContext.mock.method(globalThis, 'fetch', async () => Response.json({}));
  const reviewStoryFields = [['account', 'test01'], ['step', '3'], ['sceneId', 'CS-GARAM-SC0011']];
  const reviewStoryPayload = prepareReviewPayload(GAME_REVIEW_COMMANDS.story, reviewStoryFields, () => true);
  await sendReviewCommand(GAME_REVIEW_COMMANDS.story, reviewStoryPayload);
  assert.deepEqual(JSON.parse(reviewFetchMock.mock.calls[0].arguments[1].body), {
    service: 'game-admin', command: 'review-story', payload: {account: 'test01', step: 3, sceneId: 'CS-GARAM-SC0011'},
  });
  const reviewHealthFields = [['account', 'test01'], ['hp', '0']];
  assert.deepEqual(prepareReviewPayload(GAME_REVIEW_COMMANDS.health, reviewHealthFields, () => true), {account: 'test01', hp: 0});
});
