import test from 'node:test';
import assert from 'node:assert/strict';
import { attachReviewShaders, studioReviewShaders } from '../../gui/ui/modeling_studio/ReviewShaders.mjs';
import {
  guideMode, guideDefaults, guideSettings, guideUniforms, surfaceGuides,
} from '../../gui/ui/modeling_studio/SurfaceGuides.mjs';

test('기존 표시 순서를 보존하며 모든 표면 가이드에 유효한 조절 범위를 제공한다', () => {
  assert.deepEqual(studioReviewShaders.slice(0, 5), ['기존 조명', '기본색', '툰 음영', '법선', '윤곽']);
  assert.equal(Object.keys(surfaceGuides).length, 8);
  for (const mode of Object.values(guideMode)) {
    const guide = surfaceGuides[mode];
    assert.equal(studioReviewShaders[mode], guide.label);
    for (const key of guide.controls) {
      const { min, max, step } = guideSettings[key];
      assert.ok(min <= guideDefaults[key] && guideDefaults[key] <= max && step > 0);
    }
  }
});

test('깊이 중심과 반경을 cm에서 m로, 줄무늬 각도를 라디안으로 변환한다', () => {
  const converted = guideUniforms({ offset: 25, span: 5, angle: 90 });
  assert.equal(converted.studioDepthCenter, 9.75);
  assert.equal(converted.studioDepthSpan, 0.05);
  assert.equal(converted.studioStripeAngle, Math.PI / 2);
  assert.equal(guideUniforms().studioDepthCenter, 10);
});

test('검수 설정은 복제한 재질에만 적용하며 재컴파일 없이 변경·복귀한다', () => {
  const original = { isMeshStandardMaterial: true, clone: () => ({}) };
  const mesh = { isMesh: true, material: original, name: 'Trunk', layers: { set() {} } };
  const weapon = { ...mesh, traverse: (visit) => visit(weapon) };
  const update = attachReviewShaders({ traverse: (visit) => [mesh, weapon].forEach(visit) }, weapon);
  assert.equal(weapon.material, original);
  assert.equal(original.onBeforeCompile, undefined);
  const shader = { uniforms: {}, vertexShader: '#include <begin_vertex>', fragmentShader: '#include <opaque_fragment>' };
  update({ shaderMode: guideMode.zebra, guideValues: { stripes: 22 } });
  mesh.material.onBeforeCompile(shader);
  assert.match(shader.fragmentShader, /studioSurfaceGuide\(-vViewPosition, nonPerturbedNormal/);
  assert.equal(shader.uniforms.studioStripeCount.value, 22);
  update({ shaderMode: guideMode.mean, guideValues: { sensitivity: 9 } });
  assert.equal(shader.uniforms.studioSensitivity.value, 0.09);
  update({ shaderMode: guideMode.zebra });
  assert.equal(shader.uniforms.studioStripeCount.value, guideDefaults.stripes);
  update({});
  assert.equal(shader.uniforms.studioReviewMode.value, 0);
});

test('검수 경계는 투영 후 가로 위치를 사용하고 기존 조명으로 돌아오면 해제된다', () => {
  const mesh = {
    name: 'Trunk', isMesh: true, layers: { set() {} },
    material: { isMeshStandardMaterial: true, clone: () => ({}) },
  };
  const update = attachReviewShaders({ traverse: (visit) => visit(mesh) });
  const shader = {
    uniforms: {},
    vertexShader: '#include <begin_vertex>\n#include <project_vertex>',
    fragmentShader: '#include <opaque_fragment>',
  };
  mesh.material.onBeforeCompile(shader);
  assert.match(shader.vertexShader, /studioScreenX = 0.5 \+ 0.5 \* gl_Position.x \/ gl_Position.w/);
  assert.match(shader.fragmentShader, /studioScreenX >= studioDivider/);
  for (const dividerPercent of [0, 50, 63, 100]) {
    update({ shaderMode: guideMode.mean, dividerPercent });
    assert.equal(shader.uniforms.studioDivider.value, dividerPercent / 100);
  }
  update({ shaderMode: 0, dividerPercent: 63 });
  assert.equal(shader.uniforms.studioDivider.value, 0);
});

test('단색 음영은 기하 법선과 카메라 기준 광원만 사용하며 좌우 반전과 비교 표시를 지원한다', () => {
  assert.equal(studioReviewShaders[12], '단색 음영');
  const mesh = {
    name: 'Head', isMesh: true, layers: { set() {} },
    material: { isMeshStandardMaterial: true, clone: () => ({}) },
  };
  const update = attachReviewShaders({ traverse: (visit) => visit(mesh) });
  const shader = { uniforms: {}, vertexShader: '', fragmentShader: '#include <opaque_fragment>' };
  mesh.material.onBeforeCompile(shader);
  assert.match(shader.fragmentShader, /studioSurfaceGuide\(-vViewPosition, nonPerturbedNormal/);
  assert.match(shader.fragmentShader, /mode == 12[^}]*vec3\(mix\(studioFillLight, 0.88, lambert\)\)/);
  for (const lightYaw of [-90, 0, 90]) {
    update({
      shaderMode: guideMode.monochrome, dividerPercent: 40,
      guideValues: { lightYaw, lightPitch: 0, fillLight: 15 },
    });
    const u = shader.uniforms;
    assert.equal(u.studioLightX.value, Math.sign(lightYaw));
    assert.equal(u.studioLightY.value, 0);
    assert.ok(Math.abs(u.studioLightZ.value - Number(!lightYaw)) < 1e-9);
    assert.equal(u.studioFillLight.value, 0.15);
    assert.equal(u.studioDivider.value, 0.4);
  }
  update({ shaderMode: 0 });
  assert.equal(shader.uniforms.studioReviewMode.value, 0);
  assert.equal(shader.uniforms.studioDivider.value, 0);
});
