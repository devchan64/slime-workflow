import test from 'node:test';
import assert from 'node:assert/strict';
import { OrthographicCamera, Vector3 } from '../../gui/node_modules/three/build/three.module.js';
import { bodyFit, headFit, headTransform, profileDefaults, projectProfile, readProfileLink } from '../../gui/ui/modeling_studio/SideProfile.mjs';

test('가람 전신 측면의 정수리와 코끝이 카메라 확대·이동 및 좌우 반전 후에도 월드 좌표에 맞는다', () => {
  const camera = new OrthographicCamera(-1, 1, 1, -1, 0.01, 100);
  const layer = { dataset: {}, setAttribute(_, value) { this.value = value; } };
  for (const side of [-1, 1]) {
    for (const zoom of [1, 6]) {
      camera.position.set(side * 4, 1.52, .03);
      camera.lookAt(0, 1.52, .03);
      camera.zoom = zoom;
      camera.updateProjectionMatrix();
      projectProfile(layer, camera, 800, 800);
      assert.equal(layer.dataset.referenceOnly, 'false');
      const [left, top, sx, sy] = layer.value.match(/[-.\d]+/g).map(Number);
      for (const [u, v] of [[1087.346, 12], [headFit.left + 425 * headFit.scale, headFit.top + 345 * headFit.scale]]) {
        const point = new Vector3(0, 1.700258 - (v - 12) * 1.70177 / 702, (u - 1087.346) * 1.70177 / 702).project(camera);
        assert.ok(Math.abs(left + sx * u - 400 * (1 + point.x)) < 1e-6);
        assert.ok(Math.abs(top + sy * v - 400 * (1 - point.y)) < 1e-6);
      }
    }
  }
  for (const position of [[2, 2, 4], [0, 0, 4], [0, 0, -4], [-2, 3, 4]]) {
    const target = new Vector3(0, 1.55, 0);
    camera.position.set(...position);
    camera.lookAt(target);
    projectProfile(layer, camera, 800, 800, target);
    assert.equal(layer.dataset.referenceOnly, 'true');
    const [left, top, sx, sy] = layer.value.match(/[-.\d]+/g).map(Number);
    assert.equal(Math.abs(sx), sy);
    assert.ok(sy > 0);
    assert.ok(Math.abs(left + sx * bodyFit.originX - 400) < 1e-6);
    assert.ok(Math.abs(top + sy * (12 + (bodyFit.height - target.y) / bodyFit.metresPerPixel) - 400) < 1e-6);
  }
  camera.position.set(-4, 0, 0);
  camera.lookAt(0, 0, 0);
  projectProfile(layer, camera, 800, 800);
  assert.equal(layer.dataset.referenceOnly, 'false');
});

test('두상 배율과 오프셋은 전신 기준을 유지한다', () => {
  const settings = { ...profileDefaults, horizontal: bodyFit.metresPerPixel * 1000, scale: 110 };
  assert.match(headTransform(settings), /^translate\(1040 13\).*scale\(1.1\)/);
  assert.match(headTransform(profileDefaults), /^translate\(1039 13\) scale\(0.2395\)/);
});

test('MCP 링크의 위치·배율과 불투명도는 요청한 검수본에만 적용한다', () => {
  const search = '?sideProfile=r27.14&body=35&lines=0&horizontal=-3&vertical=2&scale=104';
  assert.deepEqual(readProfileLink(search, 'r27.14'), {
    body: 35, head: 42, lines: 0, horizontal: -3, vertical: 2, scale: 104,
  });
  assert.equal(readProfileLink(search, 'r27.13'), null);
  assert.equal(readProfileLink('?sideProfile=r27.14&scale=500', 'r27.14'), null);
});

test('후면 가이드는 뒤에서 좌우를 유지하고 회전 시 참고용으로 표시한다', () => {
  const camera = new OrthographicCamera(-1, 1, 1, -1, 0.01, 100);
  const layer = { dataset: { rear: 'true', facing: '-1' }, setAttribute(_, value) { this.value = value; } };
  for (const z of [-4, 4]) {
    camera.position.set(0, 1.55, z);
    camera.lookAt(0, 1.55, 0);
    projectProfile(layer, camera, 800, 800);
    const [left, , sx] = layer.value.match(/[-.\d]+/g).map(Number);
    assert.equal(layer.dataset.referenceOnly, String(z > 0));
    assert.ok(sx > 0);
    assert.ok(Math.abs(left + sx * bodyFit.originX - 400) < 1e-6);
  }
});

test('후면 바로가기는 해당 검수본에서만 후면 가이드를 연다', () => {
  const search = '?sideProfile=r27.17&rearGuide=true';
  assert.equal(readProfileLink(search, 'r27.17').rear, true);
  assert.equal(readProfileLink(search, 'r27.16'), null);
});

test('정면·후면·측면과 독립적인 네 사선은 서로 다른 캐시를 선택한다', async () => {
  const { guideViews, guideAxis, guideKey } = await import('../../gui/ui/modeling_studio/SideProfile.mjs');
  assert.equal(Object.keys(guideViews).length, 10);
  assert.equal(guideKey({ rear: true }), 'registeredRear');
  assert.equal(guideKey({}), 'sideFace');
  assert.deepEqual(Object.keys(guideViews).filter(key => guideViews[key].angle == null),
    ['frontQuarterFace', 'frontQuarterBody', 'rearQuarterFace', 'rearQuarterBody']);
  assert.equal(guideAxis(90)[0], -1);
  assert.equal(guideAxis(180)[2], -1);
});
