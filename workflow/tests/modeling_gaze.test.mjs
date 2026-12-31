import assert from 'node:assert/strict';
import test from 'node:test';
import { Bone, Group } from '../../gui/node_modules/three/build/three.module.js';
import {
  createGazePreview, dragGazeAnchor, stepGaze, hasGazeBones, neutralAnchor, gazePresets, selectedGazePreset,
} from '../../gui/ui/modeling_studio/GazeAnchor.mjs';

test('양쪽 안구 본이 같은 부모에 있을 때만 앵커가 활성화된다', () => {
  const left = { name: 'Eye_L', parent: 5 };
  assert.equal(hasGazeBones([left]), false);
  assert.equal(hasGazeBones([left, { name: 'Eye_R', parent: 4 }]), false);
  assert.equal(hasGazeBones([left, { name: 'Eye_R', parent: 5 }]), true);
  assert.equal(createGazePreview(new Group()), null);
});

test('방향 패드의 중심과 모서리를 반도 단위로 변환한다', () => {
  const bounds = { left: 10, top: 20, width: 240, height: 160 };
  assert.deepEqual(dragGazeAnchor({ clientX: 130, clientY: 100 }, bounds), { yaw: 0, pitch: 0 });
  assert.deepEqual(dragGazeAnchor({ clientX: 195, clientY: 15 }, bounds), { yaw: 6.5, pitch: 8 });
});

test('좌우 독립 회전과 반복 렌더, 양안 이동과 정면 초기화', () => {
  const head = new Bone();
  const left = new Bone();
  const right = new Bone();
  left.name = 'Eye_L';
  right.name = 'Eye_R';
  left.rotation.y = .12;
  right.rotation.y = -.02;
  head.add(left, right);
  const move = createGazePreview(head);
  move();
  assert.ok(left.quaternion.equals(new Bone().quaternion));
  assert.ok(right.quaternion.equals(left.quaternion));
  const initial = [left.quaternion.clone(), right.quaternion.clone()];
  move({ ...neutralAnchor, leftPitch: 4 });
  assert.ok(!left.quaternion.equals(initial[0]));
  assert.ok(right.quaternion.equals(initial[1]));
  const first = left.quaternion.clone();
  move({ ...neutralAnchor, leftPitch: 4 });
  assert.ok(left.quaternion.equals(first));
  move({ ...neutralAnchor, yaw: 5 });
  assert.ok(!right.quaternion.equals(initial[1]));
  move();
  assert.ok(left.quaternion.equals(initial[0]));
  assert.ok(right.quaternion.equals(initial[1]));
});

test('공통 주시점은 좌우 안구 위치와 깊이를 반영한다', () => {
  const head = new Bone();
  const left = new Bone();
  const right = new Bone();
  left.name = 'Eye_L';
  right.name = 'Eye_R';
  left.position.x = .045;
  right.position.x = -.045;
  head.add(left, right);
  const move = createGazePreview(head);
  for (const distance of [.4, 1, 3]) {
    move({ ...neutralAnchor, converge: true, distance });
    for (const eye of [left, right]) {
      assert.ok(Math.abs(eye.position.x + distance * Math.tan(eye.rotation.y)) < 1e-7);
    }
  }
});

test('웹 방향 선택은 좌우와 상하를 구분하고 정면으로 재설정한다', () => {
  const head = new Bone();
  const left = new Bone();
  const right = new Bone();
  left.name = 'Eye_L';
  right.name = 'Eye_R';
  head.add(left, right);
  const move = createGazePreview(head);
  for (const [key, preset] of Object.entries(gazePresets)) {
    move(preset.anchor);
    assert.equal(selectedGazePreset(preset.anchor), key);
    assert.ok(left.quaternion.equals(right.quaternion));
    assert.equal(Math.sign(left.rotation.y) || 0, key === 'right' ? 1 : key === 'left' ? -1 : 0);
    assert.equal(Math.sign(left.rotation.x) || 0, key === 'up' ? -1 : key === 'down' ? 1 : 0);
  }
  assert.equal(selectedGazePreset({ ...neutralAnchor, converge: true }), 'custom');
  move(gazePresets.forward.anchor);
  assert.ok(left.quaternion.equals(new Bone().quaternion));
});

test('단계별 이동은 반도 단위를 유지하고 상하·좌우 한계에서 멈춘다', () => {
  assert.equal(stepGaze(0, -.5, 8), -.5);
  assert.equal(stepGaze(1.5, 2, 12), 3.5);
  assert.equal(stepGaze(-7, -4, 8), -8);
  assert.equal(stepGaze(11.5, 1, 12), 12);
});
