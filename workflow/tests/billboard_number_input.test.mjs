import {test} from 'node:test';
import assert from 'node:assert/strict';
import {billboardEditValue, billboardNumberInput, shadowScaleMinimum} from '../../gui/billboardNumberInput.mjs';

test('그림자 크기 버전과 축에 따라 입력과 저장 검증의 하한이 일치한다', () => {
  for (const [key, legacy] of [['shadowScaleX', 0.1], ['shadowScaleY', 0.05]]) {
    for (const shadowVersion of [undefined, 1, 2, 3]) {
      const expected = shadowVersion === 2 ? 0.001 : legacy;
      assert.equal(shadowScaleMinimum(key, shadowVersion), expected);
      assert.deepEqual(billboardNumberInput(key, {shadowVersion}), {min: expected, max: 4, step: 'any'});
    }
  }
});

test('타일 앵커와 일반 앵커, 점유 칸, 미등록 필드의 범위를 구분한다', () => {
  for (const key of ['anchorX', 'anchorY']) {
    assert.deepEqual(billboardNumberInput(key), {min: 0, max: 1, step: 'any'});
    assert.deepEqual(billboardNumberInput(key, {tileAnchor: true}), {min: -16, max: 16, step: 'any'});
  }
  assert.deepEqual(billboardNumberInput('groundFootprintRows'), {min: 1, max: 8, step: 1});
  assert.deepEqual(billboardNumberInput('unknown'), {step: 'any'});
});

test('미리보기의 빈 칸과 숫자 변환에서 제외하는 두 속성을 구분한다', () => {
  assert.equal(billboardEditValue('billboardBlocksMovement', false), false);
  assert.equal(billboardEditValue('billboardPlacementAnchor', 'top'), 'top');
  assert.equal(billboardEditValue('futureProperty', '2.5'), 2.5);
  assert.equal(billboardEditValue('displayHeight', '', {preview: true}), NaN);
  assert.equal(billboardEditValue('displayHeight', ''), 0);
});
