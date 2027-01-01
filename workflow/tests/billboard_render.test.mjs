import assert from 'node:assert/strict';
import test from 'node:test';
import * as renderer from '../../gui/ui/map/vendor/field-renderer/field-renderer.mjs';
import { renderBillboard } from '../../gui/billboardRender.mjs';
import { drawAssetGroundPreview } from '../../gui/ui/map/source-size-preview.js';

test('정적 본체와 그림자는 같은 필드 배치 결과를 사용하며 본체만 숨길 수 있다', () => {
  const values = {
    displayHeight: 160, anchorX: .12, anchorY: -.23, billboardAnchorMode: 'tile-intersection',
    groundFootprintColumns: 2, groundFootprintRows: 1, shadowScaleX: .6, shadowScaleY: .4,
    shadowOffsetColumn: -.1, shadowOffsetRow: -.1, shadowSizeVersion: 2, shadowCoordinateVersion: 2,
  };
  const image = { width: 180, height: 256 };
  const options = renderer.resolveMapRenderOptions();
  const model = renderBillboard(renderer, values, image, { x: 0, y: 0 }, options);
  assert.ok(model.layers.length > 0);
  assert.equal(model.height, 160 * options.billboardScale);
  const draws = [];
  const context = new Proxy({ drawImage: (...args) => draws.push(args) }, {
    get: (target, key) => target[key] ?? (() => {}),
  });
  const canvas = { getContext: () => context };
  globalThis.Path2D = class { moveTo() {} lineTo() {} closePath() {} };
  try {
    for (const shadowOnly of [false, true]) {
      const preview = drawAssetGroundPreview(canvas, image, values, {
        ...options, shadowOnly, renderBillboard: () => model,
      });
      assert.deepEqual(preview.shadow, model.shadow);
      assert.equal(draws.length, 1);
      assert.deepEqual(draws[0], [image, canvas.width / 2 + model.left, model.top, model.width, model.height]);
    }
  } finally {
    delete globalThis.Path2D;
  }
});

import { contactProfile, inspectContacts, measureContact, proposeContactFit } from '../../gui/billboardContact.mjs';

test('분리된 지점의 평균과 빈 반쪽은 미측정으로 남긴다', () => {
  const profile = contactProfile([255, 32, 255, 0, 0, 0], 6, 1);
  assert.deepEqual(profile.points, [{ reason: 'split' }, { reason: 'empty' }]);
});

test('경계 상자 안의 빈 공간, 모서리와 누적 농도를 구별한다', () => {
  const points = [{x:0,y:0},{x:4,y:0},{x:0,y:4}];
  const layers = [{ points, alpha:.5 }, { points, alpha:.4 }];
  assert.equal(measureContact({x:0,y:0}, layers).opacity, .7);
  assert.equal(measureContact({x:4,y:3}, layers).distance, Math.hypot(1.5,1.5));
  assert.equal(measureContact({x:0,y:0}, []).distance, null);
});

const props = {
  displayHeight: 100, anchorX: 0, anchorY: 0, billboardAnchorMode: 'tile-intersection',
  groundFootprintColumns: 1, groundFootprintRows: 1, shadowScaleX: .6, shadowScaleY: .6,
  shadowOffsetColumn: 0, shadowOffsetRow: 0, shadowSizeVersion: 2, shadowCoordinateVersion: 2,
};
const profile = contactProfile(new Uint8Array(10000).fill(255), 100, 100);

test('명시한 받침에만 보정을 제안하고 양쪽 이격과 돌출이 커지지 않는다', () => {
  const settings = { points: profile.points };
  assert.equal(proposeContactFit(renderer, props, profile, {}), null);
  const patch = proposeContactFit(renderer, props, profile, settings);
  assert.ok(patch);
  const before = inspectContacts(renderer, props, profile, settings);
  const after = inspectContacts(renderer, { ...props, ...patch }, profile, settings);
  assert.ok(after.contacts.some((p,i) => p.distance < before.contacts[i].distance));
  assert.ok(after.contacts.every((p,i) => p.distance <= before.contacts[i].distance));
  assert.ok(after.leftOverflow <= before.leftOverflow && after.rightOverflow <= before.rightOverflow);
  assert.equal(inspectContacts(renderer, {...props,shadowOpacity:0}, profile).contacts[0].reason,'invisible');
});

test('마을·필드 네 방향의 단차와 맵 끝에서 엔진 클리핑을 따른다', () => {
  const large = { ...props, shadowScaleX: 3, shadowScaleY: 3 };
  for (const kind of ['town','field']) for (const rotation of [0,1,2,3]) {
    const terrain = { kind, position:{column:0,row:0}, elevations:[[0,1],[1,1]] };
    const inspect = elevations => inspectContacts(renderer,large,profile,{rotation,terrain:{...terrain,elevations}}).model;
    const clipped = inspect(terrain.elevations);
    assert.deepEqual(clipped.layers, inspect([[0]]).layers);
    assert.ok(clipped.layers.length > 0);
    assert.ok(inspect([[0,0],[0,0]]).layers.length > clipped.layers.length);
    assert.ok(clipped.shadow.right - clipped.shadow.left <= 80.00001);
  }
});

test('채택 번들의 긴 장식은 회전해도 양쪽 받침이 붙어 있다', () => {
  const board = {...props, displayHeight:200, groundFootprintColumns:2, anchorY:-.23,
    shadowScaleX:.89, shadowScaleY:.3, shadowOffsetColumn:-.16, shadowOffsetRow:-.17};
  const source = { width:202,height:256,left:3,right:199,points:[{x:29.5,y:176.5},{x:175.5,y:253.5}] };
  const terrain = { kind:'town',position:{column:2,row:2},elevations:Array.from({length:5},()=>Array(5).fill(0)) };
  for (const rotation of [0,1,2,3]) {
    const result = inspectContacts(renderer,board,source,{rotation,terrain});
    assert.ok(result.contacts.every(point => point.distance === 0 && point.opacity > 0));
  }
});

import { reviewPlacements } from '../../gui/billboardTerrain.mjs';

test('같은 접지점의 맵 외곽·고도차·평지 이격을 네 방향에서 분리한다', () => {
  const properties = { ...props, anchorY: .1, shadowScaleX: 2, shadowScaleY: 2 };
  const points = [{ x: 50, y: 99.5 }];
  const placements = [{ id: 'post', column: 0, row: 0 }];
  const surface = elevations => ({ kind: 'field', elevations, placements });
  const result = reviewPlacements(renderer, properties, profile, points, {
    edge: surface([[0]]), step: surface([[0,1],[1,1]]), flat: surface([[0,0],[0,0]]),
  });
  const [edge, step, level] = result.placements.map(p => p.directions);
  assert.deepEqual(edge.map(d => d.rotation), [0,1,2,3]);
  assert.deepEqual(edge[0].boundaryPoints, [1]);
  assert.deepEqual(step[0].elevationPoints, [1]);
  assert.deepEqual(level[0].lostPoints, []);
  assert.ok(edge[0].retainedPercent < level[0].retainedPercent);
  const outside = reviewPlacements(renderer, props, profile, points, { edge: surface([[0]]) });
  assert.equal(outside.lostCount, 0);
  assert.equal(outside.gapCount, 1);
});

test('연속 돌담은 네 시점에서 본체와 그림자가 같은 열을 따르고 원본 접지점을 유지한다', () => {
  const wall = {
    ...props, groundFootprintColumns: 3, anchorX: -.27, anchorY: .64, displayHeight: 320,
    shadowScaleX: 1.01, shadowScaleY: .88,
  };
  const image = { textureKey: 'field-dry-wall-v1', width: 256, height: 256, left: 0, right: 256,
    points: [{ x: 40.5, y: 136.5 }, { x: 190.5, y: 212.5 }] };
  const terrain = { kind: 'field', position: { column: 0, row: 0 }, elevations: [[0,0,0]] };
  for (const rotation of [0,1,2,3]) {
    const { model, contacts } = inspectContacts(renderer, wall, image, { rotation, terrain });
    assert.equal(model.flipX, rotation % 2 === 1);
    assert.deepEqual(contacts.map(p => p.distance), [0,0]);
    assert.deepEqual(contacts.map(p => p.pixelX), [40.5,190.5]);
    assert.equal(contacts[0].x > contacts[1].x, model.flipX);
    const other = inspectContacts(renderer, wall, { ...image, textureKey:'other' }, { rotation });
    assert.equal(other.model.flipX, false);
  }
});
