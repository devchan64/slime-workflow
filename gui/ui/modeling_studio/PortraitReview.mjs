// GLTFLoader는 공백을 정리하기 전 원래 노드 이름을 userData.name에 보존한다.
export const portraitParts = Object.freeze({
  face: { label: '얼굴', names: ['Head and ears', 'Portrait', 'Head', 'SkullMesh'] },
  eyes: { label: '안구', names: ['Eyes', 'Eye_L', 'Eye_R', 'EyePositiveX', 'EyeNegativeX'] },
  lashes: { label: '속눈썹', names: ['UpperLash_L', 'UpperLash_R'] },
  hair: { label: '머리카락', names: ['Hair', 'Hair and ears'] },
});

export function portraitPartForName(nodeName) {
  return Object.keys(portraitParts).find((key) => portraitParts[key].names.includes(nodeName));
}

export const portraitModes = Object.freeze({ color: 'color', clay: 'clay', hidden: 'hidden' });
export const portraitLabels = Object.freeze({
  [portraitModes.color]: '텍스처',
  [portraitModes.clay]: '무채색',
  [portraitModes.hidden]: '숨김',
});
export const portraitDirections = Object.freeze({
  '얼굴 정면': [0, 0, 1],
  '얼굴 좌사선': [0.8, 0, 1],
  '얼굴 우사선': [-0.8, 0, 1],
});

export function portraitCamera(center, direction) {
  // 안구 높이보다 약간 아래를 축으로 돌려 사선 전환 시 얼굴이 화면에서 밀리지 않게 한다.
  return [direction, [center[0], center[1] - 0.035, center[2] + 0.055], 8];
}
