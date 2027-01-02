import { Euler, MathUtils, Vector3 } from 'three';

export const jawBone = 'Jaw';
export const jawLimit = 14;
export const jawPreviewLimit = 4;
const jawSourceTag = 'garamJawSource';
export const lipControls = [
  { name: 'LipSmile', field: 'lipSmile', label: '미소' },
  { name: 'LipRound', field: 'lipRound', label: '입술 모으기' },
  { name: 'LipSpread', field: 'lipSpread', label: '입술 펼치기' },
];

export const mouthPresets = [
  { label: '다물기', jawOpen: 0 },
  { label: '미소', jawOpen: 3, lipSmile: 1 },
  { label: '아', jawOpen: 14 },
  { label: '이', jawOpen: 4, lipSpread: 1 },
  { label: '우', jawOpen: 6, lipRound: 1 },
  { label: '오', jawOpen: 11, lipRound: .78 },
];

export function applyMouthPreset(anchor, preset) {
  const next = { ...anchor, jawOpen: preset.jawOpen };
  for (const { field } of lipControls) next[field] = preset[field] ?? 0;
  return next;
}

export const blinkControls = [
  { name: 'Blink_L', field: 'blinkLeft', label: '왼눈 감기' },
  { name: 'Blink_R', field: 'blinkRight', label: '오른눈 감기' },
];

export const eyeBones = Object.freeze({ left: 'Eye_L', right: 'Eye_R' });
export const gazeLimits = Object.freeze({ yaw: 12, pitch: 8 });
export const gazeSteps = Object.freeze([0.5, 1, 2, 4]);
export const defaultGazeStep = 1;
export function stepGaze(value, increment, limit) {
  return MathUtils.clamp(value + increment, -limit, limit);
}

export const neutralAnchor = Object.freeze({
  converge: false, distance: 1, yaw: 0, pitch: 0, leftYaw: 0, leftPitch: 0, rightYaw: 0, rightPitch: 0,
});

export const gazePresets = Object.freeze({
  forward: { label: '정면', anchor: neutralAnchor },
  left: { label: '화면 왼쪽', anchor: { ...neutralAnchor, yaw: -8 } },
  right: { label: '화면 오른쪽', anchor: { ...neutralAnchor, yaw: 8 } },
  up: { label: '위', anchor: { ...neutralAnchor, pitch: 5 } },
  down: { label: '아래', anchor: { ...neutralAnchor, pitch: -5 } },
});
export const customGaze = 'custom';
export function selectedGazePreset(anchor) {
  return Object.keys(gazePresets).find((key) =>
    Object.keys(neutralAnchor).every((field) => gazePresets[key].anchor[field] === anchor[field]),
  ) ?? customGaze;
}

export function hasGazeBones(nodes) {
  const pair = Object.values(eyeBones).map((name) => nodes.find((node) => node.name === name));
  return pair.every((eye) => eye && Number.isInteger(eye.parent) && eye.parent === pair[0].parent);
}

// 화면 오른쪽과 위쪽을 양수로 표시한다. 머리 로컬 방향을 사용하므로 카메라 회전과 독립적이다.
export function dragGazeAnchor({ clientX, clientY }, { left, top, width, height }) {
  if (!(width > 0 && height > 0)) return {};
  const degrees = (ratio, limit) => Math.round(MathUtils.clamp(2 * ratio - 1, -1, 1) * limit * 2) / 2;
  return {
    yaw: degrees((clientX - left) / width, gazeLimits.yaw),
    pitch: degrees(1 - (clientY - top) / height, gazeLimits.pitch),
  };
}

// 머리 로컬 +Z를 정면으로 사용한다. 저장된 사선 회전을 더하지 않아 초기화와 재렌더가 일치한다.
export function createGazePreview(scene) {
  const left = scene.getObjectByName(eyeBones.left);
  const right = scene.getObjectByName(eyeBones.right);
  const jaw = scene.getObjectByName(jawBone);
  if (!left?.isBone || !right?.isBone || left.parent !== right.parent) {
    if (!jaw?.isBone || !jaw.userData[jawSourceTag]) return null;
    const rest = jaw.quaternion.clone();
    return (anchor = neutralAnchor) => {
      jaw.quaternion.copy(rest);
      jaw.rotateX(MathUtils.degToRad(MathUtils.clamp(anchor.jawOpen ?? 0, 0, jawPreviewLimit)));
    };
  }
  const jawRest = jaw?.isBone && jaw.parent === left.parent ? jaw.quaternion.clone() : null;
  const expressions = [];
  scene.traverse((mesh) => {
    for (const { name, field } of [...blinkControls, ...lipControls]) {
      const index = mesh.morphTargetDictionary?.[name];
      if (Number.isInteger(index) && mesh.morphTargetInfluences?.length > index) {
        expressions.push({ mesh, index, field });
      }
    }
  });
  const rotation = new Euler();
  const target = new Vector3();
  const ray = new Vector3();
  const midpoint = new Vector3().addVectors(left.position, right.position).multiplyScalar(.5);
  function rotate(eye, yaw, pitch) {
    const horizontal = MathUtils.clamp(yaw, -gazeLimits.yaw, gazeLimits.yaw);
    const vertical = MathUtils.clamp(pitch, -gazeLimits.pitch, gazeLimits.pitch);
    rotation.set(-MathUtils.degToRad(vertical), MathUtils.degToRad(horizontal), 0, 'YXZ');
    eye.quaternion.setFromEuler(rotation);
  }
  return (anchor = neutralAnchor) => {
    if (jawRest) {
      const opening = MathUtils.clamp(anchor.jawOpen ?? 0, 0, jawLimit);
      jaw.quaternion.copy(jawRest);
      jaw.rotateX(MathUtils.degToRad(opening));
    }
    for (const { mesh, index, field } of expressions) {
      mesh.morphTargetInfluences[index] = MathUtils.clamp(anchor[field] ?? 0, 0, 1);
    }
    if (anchor.converge) {
      // 두 눈 사이를 원점으로 하는 머리 로컬 좌표계에서 공통 주시점을 계산한다.
      target.set(
        Math.tan(MathUtils.degToRad(anchor.yaw)),
        Math.tan(MathUtils.degToRad(anchor.pitch)),
        1,
      ).multiplyScalar(anchor.distance).add(midpoint);
      function aim(eye, yawOffset, pitchOffset) {
        ray.subVectors(target, eye.position);
        const yaw = MathUtils.radToDeg(Math.atan2(ray.x, ray.z));
        const pitch = MathUtils.radToDeg(Math.atan2(ray.y, Math.hypot(ray.x, ray.z)));
        rotate(eye, yaw + yawOffset, pitch + pitchOffset);
      }
      aim(left, anchor.leftYaw, anchor.leftPitch);
      aim(right, anchor.rightYaw, anchor.rightPitch);
      return;
    }
    rotate(left, anchor.yaw + anchor.leftYaw, anchor.pitch + anchor.leftPitch);
    rotate(right, anchor.yaw + anchor.rightYaw, anchor.pitch + anchor.rightPitch);
  };
}
