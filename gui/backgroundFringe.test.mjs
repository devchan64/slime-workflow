import test from 'node:test';
import assert from 'node:assert/strict';
import {selectBackgroundFringe} from './ui/character_animation/palette/selectBackgroundFringe.mjs';

test('반대편 셀의 투명 영역과 대각선은 선택 근거가 되지 않는다', () => {
  const mask = selectBackgroundFringe({
    width: 6, height: 2, cellWidth: 3, cellHeight: 2,
    visible: i => i !== 3, protectedAt: () => false, colorAt: () => [255,255,255],
  });
  assert.deepEqual([...mask], [0,0,0,0,1,0,0,0,0,1,0,0]);
});

test('유지 색과 채도가 높은 픽셀은 보호하고 지정 경계값은 포함한다', () => {
  const mask = selectBackgroundFringe({
    width: 4, height: 2, cellWidth: 4, cellHeight: 2,
    visible: i => i >= 4, protectedAt: i => i === 4,
    colorAt: i => [[255,255,255],[190,222,190],[190,223,190],[189,189,189]][i-4],
  });
  assert.deepEqual([...mask], [0,0,0,0,0,1,0,0]);
});
