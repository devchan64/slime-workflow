import { WebGLProgram } from '../gui/node_modules/three/src/renderers/webgl/WebGLProgram.js';
import {
  Mesh,
  MeshStandardMaterial,
  NoToneMapping,
  ShaderLib,
  SRGBColorSpace,
} from '../gui/node_modules/three/build/three.module.js';
import { attachReviewShaders } from '../gui/ui/modeling_studio/ReviewShaders.mjs';

const programKey = 'studio-review-probe';
const vertex = 'vertex';
const fragment = 'fragment';

// Three.js가 청크와 접두사를 모두 합친 뒤 드라이버에 넘기는 소스를 수집한다.
// 실제 컴파일과 링크는 check_modeling_review_shaders.py에서 실행한다.
function assemble(skinning, morphTargets) {
  const mesh = new Mesh(undefined, new MeshStandardMaterial());
  mesh.name = 'EyePositiveX';
  attachReviewShaders(mesh);
  const shader = { ...ShaderLib.standard, uniforms: {} };
  mesh.material.onBeforeCompile(shader);
  const sources = { skinning, morphTargets };
  const capture = {
    VERTEX_SHADER: vertex,
    FRAGMENT_SHADER: fragment,
    createProgram() {
      return {};
    },
    createShader(kind) {
      return kind;
    },
    shaderSource(kind, source) {
      sources[kind] = source;
    },
    compileShader() {},
    attachShader() {},
    bindAttribLocation() {},
    linkProgram() {},
  };
  // 지정하지 않은 조명 개수와 선택 기능은 0으로 비활성화한다.
  const params = new Proxy(
    {
      ...shader,
      defines: {},
      precision: 'highp',
      shaderType: mesh.material.type,
      shaderName: mesh.name,
      outputColorSpace: SRGBColorSpace,
      toneMapping: NoToneMapping,
      skinning,
      morphTargets,
      morphNormals: morphTargets,
      morphTargetsCount: morphTargets ? 5 : 0,
      morphTextureStride: 2,
      vertexColors: true,
      numDirLights: 2,
      numClippingPlanes: 1,
      index0AttributeName: undefined,
    },
    { get: (target, key) => (key in target ? target[key] : 0) },
  );
  new WebGLProgram({ getContext: () => capture }, programKey, params, {});
  return sources;
}

const variants = [false, true];
process.stdout.write(
  JSON.stringify(
    variants.flatMap((skinning) => variants.map((morphTargets) => assemble(skinning, morphTargets))),
  ),
);
