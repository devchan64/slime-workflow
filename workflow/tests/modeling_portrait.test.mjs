import test from 'node:test';
import assert from 'node:assert/strict';
import { Bone, BufferGeometry, Float32BufferAttribute, Group, Skeleton, SkinnedMesh, Uint16BufferAttribute } from "../../gui/node_modules/three/build/three.module.js";
import { skinnedHeadCenter } from "../../gui/ui/modeling_studio/SkinnedHead.mjs";
import { portraitCamera, portraitDirections, portraitPartForName, portraitModes } from '../../gui/ui/modeling_studio/PortraitReview.mjs';
import { attachReviewShaders } from '../../gui/ui/modeling_studio/ReviewShaders.mjs';

test('얼굴 정면과 양 사선은 같은 중심과 배율을 유지한다', () => {
  const views = Object.values(portraitDirections).map((axis) => portraitCamera([0, 1.47, 0], axis));
  assert.equal(views.length, 3);
  assert.deepEqual(views[0].slice(1), views[1].slice(1));
  assert.deepEqual(views[0].slice(1), views[2].slice(1));
  assert.equal(views[1][0][0], -views[2][0][0]);
  assert.equal(portraitPartForName('Portrait'), 'face');
});

test('얼굴과 안구의 셰이더 및 머리카락 표시를 독립적으로 바꾸고 복구한다', () => {
  const meshes = ['Head and ears', 'Eyes', 'Hair', 'Clothing'].map((name) => ({
    isMesh: true, userData: { name },
    layers: { set(index) { this.index = index; } },
    material: { isMeshStandardMaterial: true, clone: () => ({}) },
  }));
  const update = attachReviewShaders({ traverse: (visit) => meshes.forEach(visit) });
  const shaders = meshes.map(({ material }) => {
    const shader = { uniforms: {}, vertexShader: '#include <begin_vertex>', fragmentShader: '#include <opaque_fragment>' };
    material.onBeforeCompile(shader);
    return shader;
  });
  update({ eyeMarkers: true });
  assert.deepEqual(shaders.map((shader) => shader.uniforms.studioEyeMarkers.value), [false, true, false, false]);
  assert.match(shaders[1].vertexShader, /studioRestNormal = normal/);
  update({ portraitDisplay: { eyes: portraitModes.clay, hair: portraitModes.hidden } });
  assert.deepEqual(meshes.map((mesh) => mesh.layers.index), [0, 0, 1, 0]);
  assert.deepEqual(shaders.map((shader) => shader.uniforms.studioClay.value), [false, true, false, false]);
  update({ skeletonOnly: true });
  assert.ok(meshes.every((mesh) => mesh.layers.index === 1));
  update({});
  assert.ok(meshes.every((mesh) => mesh.layers.index === 0));
  assert.ok(shaders.every((shader) => !shader.uniforms.studioClay.value));
});

test('프로젝트별 두상과 분리형 안구를 동일한 검수 도구에 연결한다', () => {
  for (const name of ['Head and ears', 'Portrait', 'Head', 'SkullMesh']) {
    assert.equal(portraitPartForName(name), 'face');
  }
  for (const name of ['Eyes', 'Eye_L', 'Eye_R']) {
    assert.equal(portraitPartForName(name), 'eyes');
  }
  assert.equal(portraitPartForName('Hair and ears'), 'hair');
  assert.equal(portraitPartForName('Body'), undefined);
});

test('속눈썹은 얼굴과 안구 표시에서 독립한다', () => {
  assert.equal(portraitPartForName('UpperLash_L'), 'lashes');
  assert.equal(portraitPartForName('UpperLash_R'), 'lashes');
  assert.equal(portraitPartForName('EyePositiveX'), 'eyes');
  assert.equal(portraitPartForName('Head'), 'face');
});

test('통합 전신의 얼굴 카메라는 머리 본의 영향을 받는 정점만 월드 좌표로 추적한다', () => {
  const body = new BufferGeometry();
  body.setAttribute('position', new Float32BufferAttribute([0, 0, 0, -1, 2, 0, 1, 4, 0], 3));
  body.setAttribute('skinIndex', new Uint16BufferAttribute([0,1,0,0, 0,1,0,0, 1,0,0,0], 4));
  body.setAttribute('skinWeight', new Float32BufferAttribute([1,0,0,0, 0.25,0.75,0,0, 1,0,0,0], 4));
  const mesh = new SkinnedMesh(body);
  const hips = new Bone();
  const head = new Bone();
  head.name = 'Head';
  hips.add(head);
  mesh.add(hips);
  mesh.bind(new Skeleton([hips, head]));
  mesh.position.x = 2;
  head.position.z = 1;
  assert.deepEqual(skinnedHeadCenter(mesh), [2, 3, 0.875]);
  head.name = 'Other';
  assert.equal(skinnedHeadCenter(mesh), null);
  assert.equal(skinnedHeadCenter(new Group()), null);
});
