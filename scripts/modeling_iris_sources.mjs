import { readFileSync } from 'node:fs';
import { GLTFLoader } from '../gui/node_modules/three/examples/jsm/loaders/GLTFLoader.js';
import { attachReviewShaders, irisMode } from '../gui/ui/modeling_studio/ReviewShaders.mjs';
import { irisFragment, irisVertex } from '../gui/ui/modeling_studio/IrisOptics.mjs';

const data = readFileSync(0);
const bytes = data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength);
const { scene } = await new GLTFLoader().parseAsync(bytes, '');
const update = attachReviewShaders(scene, null);
update({ shaderMode: irisMode });
const maps = {};
scene.traverse((mesh) => {
  if (!mesh.isMesh) return;
  const shader = {
    vertexShader: '#include <begin_vertex>\n#include <project_vertex>',
    fragmentShader: '#include <opaque_fragment>',
    uniforms: {},
  };
  mesh.material.onBeforeCompile(shader);
  if (!shader.uniforms.studioIrisEnabled?.value) return;
  const { width, height, data } = shader.uniforms.studioIrisMap.value.image;
  maps[mesh.name] = { width, height, rgba: Buffer.from(data).toString('base64') };
});
process.stdout.write(JSON.stringify({ irisFragment, irisVertex, maps }));
