import assert from 'node:assert/strict';
import {test} from 'node:test';
import {inspectFieldLayers} from '../../gui/ui/map/field-occlusion.mjs';

function createPixelLayer(displayLayerId, pixelAlphaList, layerOverrideValues = {}) {
  return {id: displayLayerId, left: -2, top: 10, width: pixelAlphaList.length,
    height: 1, pixels: Uint8Array.from(pixelAlphaList), alpha: 1, ...layerOverrideValues};
}

test('투명 여백과 뒤쪽 건물은 제외하고 같은 깊이의 실제 표시 순서를 유지한다', () => {
  const {measuredLayerRecords: [measuredPropRecord]} = inspectFieldLayers([
    createPixelLayer('house', [255, 255, 255]),
    createPixelLayer('cart', [0, 255, 255], {target: true}),
    createPixelLayer('sign', [255, 0, 255]),
    createPixelLayer('exit', [255], {left: 1}),
  ]);
  assert.equal(measuredPropRecord.coveredRatio, .5);
  assert.deepEqual(measuredPropRecord.coveringLayerAreas, [{id: 'sign', area: 1}]);
});

test('감쇠한 두 건물의 겹침과 배우 자체의 알파를 분리한다', () => {
  const {measuredLayerRecords: [measuredActorRecord]} = inspectFieldLayers([
    createPixelLayer('actor', [255], {target: true, alpha: .8}),
    createPixelLayer('inn', [255], {alpha: .5}),
    createPixelLayer('shop', [0, 255], {left: -3, alpha: .5}),
  ]);
  assert.equal(measuredActorRecord.coveredRatio, .75);
  assert.equal(measuredActorRecord.visiblePixelArea, .2);
  assert.deepEqual(measuredActorRecord.coveringLayerAreas, [{id:'shop', area:.5}, {id:'inn', area:.25}]);
});

test('누락된 그림 뒤와 빈 윤곽은 미판정으로 두고 숨겨진 표식은 제외한다', () => {
  const {measuredLayerRecords, unavailableLayerIds} = inspectFieldLayers([
    createPixelLayer('road', [255], {target: true}),
    {id:'missing'}, {id:'hidden', visible:false},
    createPixelLayer('exit', [255], {target: true}),
    createPixelLayer('empty', [0], {target: true}),
  ]);
  assert.deepEqual(unavailableLayerIds, ['missing']);
  assert.deepEqual(measuredLayerRecords.map(currentLayerRecord => currentLayerRecord.incomplete), [true,false,true]);
});
