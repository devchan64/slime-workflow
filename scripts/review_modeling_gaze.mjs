// Python 검수기가 제공한 표시용 GLB에 실제 스튜디오 조작을 순서대로 적용한다.
import { readFileSync, writeFileSync } from 'node:fs';
import { Vector3 } from '../gui/node_modules/three/build/three.module.js';
import { GLTFLoader } from '../gui/node_modules/three/examples/jsm/loaders/GLTFLoader.js';
import { createGazePreview, neutralAnchor } from '../gui/ui/modeling_studio/GazeAnchor.mjs';

const near = 'near';
const forward = 'forward';
const [path, request] = process.argv.slice(2);
const data = readFileSync(path);
const { parts, cases, distance } = JSON.parse(readFileSync(request, 'utf8'));
const { scene } = await new GLTFLoader().parseAsync(
  data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength), '',
);
const move = createGazePreview(scene);
if (!move) throw new Error('독립 안구 본을 찾지 못했습니다.');
const meshes = parts.map(name => {
  const mesh = scene.getObjectByName(name);
  if (!mesh?.isMesh) throw new Error('메시를 확인하세요. ' + name);
  return mesh;
});
const point = new Vector3();
for (const sample of cases) {
  if (sample.requested) {
    const [jawOpen, lipSmile, lipRound, lipSpread, blinkLeft, blinkRight, yaw, pitch] = sample.requested;
    move({ ...neutralAnchor, jawOpen, lipSmile, lipRound, lipSpread, blinkLeft, blinkRight, yaw, pitch });
  } else {
    const [[leftYaw, leftPitch], [rightYaw, rightPitch]] = sample.eyeAngles;
    const [blinkLeft, blinkRight] = sample.blink;
    if (sample.case === forward) move();
    else if (sample.case === near) move({ ...neutralAnchor, converge: true, distance });
    else move({ ...neutralAnchor, leftYaw, leftPitch, rightYaw, rightPitch, blinkLeft, blinkRight });
  }
  scene.updateMatrixWorld(true);
  for (const mesh of meshes) {
    const positions = new Float64Array(mesh.geometry.attributes.position.count * 3);
    for (let i = 0; i < positions.length; i += 3) {
      mesh.getVertexPosition(i / 3, point).applyMatrix4(mesh.matrixWorld).toArray(positions, i);
    }
    writeFileSync(1, positions);
  }
}
