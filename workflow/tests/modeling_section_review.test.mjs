import assert from 'node:assert/strict';
import test from 'node:test';
import { DoubleSide, FrontSide, Mesh, MeshStandardMaterial, Scene, SphereGeometry, Vector3 } from '../../gui/node_modules/three/build/three.module.js';
import { attachReviewShaders } from '../../gui/ui/modeling_studio/ReviewShaders.mjs';
import { sectionEyes, sectionPlane, visibleHit } from '../../gui/ui/modeling_studio/SectionReview.mjs';

test('반쪽과 안구 단면은 화면 방향이 아닌 실제 월드 좌표를 사용한다', () => {
  const eyes = sectionEyes([{ name:'Eye_R', center:[-.039, 1.37, .065] }, { name:'Hair', center:[.04, 1.3, .1] }]);
  assert.equal(eyes.length, 1);
  assert.equal(eyes[0].mm, -39);
  const plane = sectionPlane(eyes[0]);
  assert.equal(plane.distanceToPoint(new Vector3(...eyes[0].center)), 0);
  assert.ok(plane.distanceToPoint(new Vector3(-.06, 1, 1)) > 0);
  assert.equal(sectionPlane(), null);
});

test('검수 전환은 원본과 정점을 유지하고 숨긴 쪽의 클릭을 건너뛴다', () => {
  const original = new MeshStandardMaterial();
  const mesh = new Mesh(new SphereGeometry(), original);
  const scene = new Scene();
  scene.add(mesh);
  const vertices = mesh.geometry.attributes.position.array.slice();
  const display = attachReviewShaders(scene);
  const section = {side:1, mm:0};
  display({section});
  assert.equal(mesh.material.side, DoubleSide);
  assert.equal(original.side, FrontSide);
  assert.equal(original.clippingPlanes, null);
  const hits = [-.1, .1].map(x => ({object:mesh, point:new Vector3(x,0,0)}));
  assert.equal(visibleHit(hits, section), hits[1]);
  const version = mesh.material.version;
  display({section:{side:-1, mm:10}});
  assert.equal(mesh.material.version, version);
  assert.ok(mesh.material.clippingPlanes[0].distanceToPoint(hits[0].point)>0);
  const shader = {uniforms:{},vertexShader:'',fragmentShader:'#include <opaque_fragment>'};
  mesh.material.onBeforeCompile(shader);
  assert.match(shader.fragmentShader,/!gl_FrontFacing/);
  display({});
  assert.equal(mesh.material.side, FrontSide);
  assert.equal(mesh.material.clippingPlanes,null);
  assert.deepEqual(mesh.geometry.attributes.position.array,vertices);
  assert.equal(visibleHit(hits),hits[0]);
});
