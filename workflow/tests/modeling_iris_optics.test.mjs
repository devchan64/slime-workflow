import test from 'node:test';
import assert from 'node:assert/strict';
import {
  BufferAttribute,
  Mesh,
  MeshStandardMaterial,
  SphereGeometry,
} from '../../gui/node_modules/three/build/three.module.js';
import { projectIris } from '../../gui/ui/modeling_studio/IrisOptics.mjs';
import {
  attachReviewShaders,
  irisMode,
  insetIrisMode,
  studioReviewShaders,
} from '../../gui/ui/modeling_studio/ReviewShaders.mjs';

function eye() {
  const geometry = new SphereGeometry(1, 80, 40);
  const position = geometry.attributes.position;
  const colors = new Float32Array(position.count * 3);
  for (let i = 0; i < position.count; i++) {
    colors[3 * i] = position.getZ(i) > 0 ? 1 : 0;
    colors[3 * i + 1] = (position.getX(i) + 1) / 2;
  }
  geometry.translate(1, 2, 3);
  geometry.setAttribute('color', new BufferAttribute(colors, 3));
  const mesh = new Mesh(geometry, new MeshStandardMaterial({ vertexColors: true }));
  mesh.name = 'EyePositiveX';
  return mesh;
}

test('구면의 앞쪽 색만 투영하고 비구형 또는 무채색 입력은 건너뛴다', () => {
  assert.equal(projectIris(new SphereGeometry()), null);
  const { geometry } = eye();
  const { texture, center } = projectIris(geometry);
  assert.deepEqual(center.toArray(), [1, 2, 3]);
  const { width, data } = texture.image;
  const mid = ((width * width) / 2 + width / 2) * 4;
  assert.equal(data[mid], 255);
  assert.ok(data[mid - 128 + 1] < data[mid + 128 + 1]);
  assert.equal(data[mid + 3], 255);
  geometry.scale(1, 1.2, 1);
  assert.equal(projectIris(geometry), null);
  texture.dispose();
});

test('굴절 재질을 처음 선택할 때만 생성하고 모드 복귀 및 해제를 지원한다', () => {
  const mesh = eye();
  const original = mesh.geometry.attributes.color.array.slice();
  const update = attachReviewShaders(mesh);
  const shader = {
    uniforms: {},
    vertexShader: '#include <project_vertex>',
    fragmentShader: '#include <opaque_fragment>',
  };
  mesh.material.onBeforeCompile(shader);
  assert.equal(studioReviewShaders[irisMode], '홍채 굴절 비교');
  assert.equal(shader.uniforms.studioIrisMap.value, null);
  assert.equal(studioReviewShaders[insetIrisMode], '홍채 굴절 비교 · 깊은 평면');
  update({ shaderMode: insetIrisMode });
  assert.equal(shader.uniforms.studioInsetIris.value, true);
  assert.match(shader.fragmentShader, /studioInsetIris \? 0\.53 : 0\.66/);
  const texture = shader.uniforms.studioIrisMap.value;
  assert.ok(texture.isDataTexture);
  assert.match(shader.vertexShader, /mat3\(skinMatrix\)/);
  assert.match(shader.fragmentShader, /refract\(-viewRay/);
  update({ shaderMode: 1 });
  assert.equal(shader.uniforms.studioReviewMode.value, 1);
  update({ shaderMode: irisMode });
  assert.equal(shader.uniforms.studioInsetIris.value, false);
  assert.equal(shader.uniforms.studioIrisMap.value, texture);
  assert.deepEqual(mesh.geometry.attributes.color.array, original);
  let disposed = false;
  texture.addEventListener('dispose', () => {
    disposed = true;
  });
  mesh.material.dispose();
  assert.ok(disposed);
});

test('표준 재질에 조립된 정점·조각 셰이더는 실제 줄바꿈으로 선언을 분리한다', async () => {
  const { ShaderLib } = await import('../../gui/node_modules/three/build/three.module.js');
  const mesh = eye();
  attachReviewShaders(mesh);
  const shader = { ...ShaderLib.standard, uniforms: {} };
  mesh.material.onBeforeCompile(shader);
  for (const source of [shader.vertexShader, shader.fragmentShader]) {
    assert.equal(source.includes('\\n'), false);
    assert.match(source, /varying vec3 studioEyeOffset;\n/);
    assert.equal(source.match(/varying vec3 studioEyeView;/g).length, 1);
  }
  const skin = shader.vertexShader.indexOf('#include <skinnormal_vertex>');
  assert.ok(skin >= 0 && shader.vertexShader.indexOf('mat3(skinMatrix)') > skin);
  assert.ok(shader.fragmentShader.includes('studioIris(diffuseColor.rgb'));
});
