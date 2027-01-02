import { Box3, Vector3 } from 'three';

const headBoneName = 'Head';
const minimumHeadWeight = 0.5;

// 전신 통합 메시에서는 본 원점이 턱이나 목에 있으므로 머리를 따라가는 표면의 월드 경계를 구한다.
export function skinnedHeadCenter(scene) {
  const bounds = new Box3();
  const point = new Vector3();
  scene.updateMatrixWorld(true);
  scene.traverse((mesh) => {
    if (!mesh.isSkinnedMesh) return;
    const headIndex = mesh.skeleton.bones.findIndex((bone) => bone.name === headBoneName);
    const { skinIndex, skinWeight } = mesh.geometry.attributes;
    if (headIndex < 0 || !skinIndex || !skinWeight) return;
    for (let vertex = 0; vertex < skinIndex.count; vertex++) {
      for (let slot = 0; slot < skinIndex.itemSize; slot++) {
        if (skinIndex.getComponent(vertex, slot) !== headIndex) continue;
        if (skinWeight.getComponent(vertex, slot) < minimumHeadWeight) continue;
        mesh.getVertexPosition(vertex, point);
        bounds.expandByPoint(point.applyMatrix4(mesh.matrixWorld));
        break;
      }
    }
  });
  return bounds.isEmpty() ? null : bounds.getCenter(point).toArray();
}
