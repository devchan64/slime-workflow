import test from 'node:test';
import assert from 'node:assert/strict';
import { verifiedRows, regressionDetails } from './ui/modeling_studio/LidComparison.mjs';

function response() {
  return {
    stage: 'lidBalance', registered: false,
    candidates: [0.25, 0.5, 0.75, 1].map(eyeStrength => ({
      eyeStrength, stages: [{reviewId: 'replay-eyeSpacing-r27.86'}],
      blinkCheck: {poses: 13}, silhouettePassed: false, meanIoU: 0.95,
      iou: Array(8).fill(0.95),
      openings: [150, 264, 214, 333, 80, 194].map((centerX, i) => ({
        centerX, slot: [0, 0, 1, 1, 7, 7][i], iou: 0.8, cornerIoU: 0.7, noLashesIoU: 0.82,
      })),
    })),
  };
}

test('하한 미달도 순서대로 표시한다', () => {
  const data = response();
  assert.equal(verifiedRows(data), data.candidates);
});

test('등록 응답과 시점·좌우·강도·검사 기록이 잘못된 응답을 제외한다', () => {
  for (const change of [
    value => {value.registered = true;},
    value => value.candidates.reverse(),
    value => value.candidates[0].iou.pop(),
    value => value.candidates[0].openings.pop(),
    value => {value.candidates[0].openings[0].centerX = 264;},
    value => {value.candidates[0].openings[1].cornerIoU = NaN;},
    value => {value.candidates[0].blinkCheck.poses = 12;},
  ]) {
    const data = response();
    change(data);
    assert.throws(() => verifiedRows(data));
  }
});

test('비교 자료 누락을 퇴행 0건으로 처리하지 않는다', () => {
  assert.throws(() => verifiedRows(response(), true));
  const record = {
    baselineHash: '59a15a7a017c8eb0d368a461c0883dfe6b5efbee8520110a5d6e0adeaa264ed5',
    measurements: {skin: [{slot: 7, side: -1}]},
    regressions: [
      {metric: 'cornerIoU', crop: 1, before: 0.81, after: 0.8},
      {metric: 'depthMm', region: 'skin', sample: 0, before: 1, after: 1.2},
    ],
  };
  const rows = regressionDetails(record);
  assert.equal(rows[0].location, '정면 오른쪽');
  assert.equal(rows[0].after, '80.000%');
  assert.equal(rows[1].location, '눈두덩 · 시점 7 · X -1');
  assert.equal(rows[1].after, '1.20000 mm');
  assert.throws(() => regressionDetails({...record, baselineHash: '다른 검수본'}));
});
