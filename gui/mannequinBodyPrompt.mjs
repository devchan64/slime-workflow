// 공통 지침은 관절 신체 조정에만 적용한다. 화풍은 이미지 서비스가 별도로 결합한다.
export const mannequinBodyCommon =
  'Edit image 1 as an articulated body mannequin. Preserve the reference head size, overall height, limb lengths, joint positions, neutral stance, materials and illustration style. Keep consistent proportions in all four views: front, front-quarter, profile, back, in the same 2x2 layout. Full body, plain background.';
export const mannequinBodyOptions = {
  neutral: 'Preserve the reference body proportions and pose.',
  female: 'Adjust the torso, chest, waist and pelvis to a feminine body shape.',
  male: 'Adjust the torso, chest, waist and pelvis to a masculine body shape.',
};
export function composeMannequinBodyPrompt(option) {
  return [mannequinBodyCommon, option.trim()].filter(Boolean).join(' ');
}
