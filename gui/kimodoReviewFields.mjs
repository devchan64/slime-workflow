export const jointField = Object.freeze({weight: 'weight', reason: 'reason'});
export const viewFile = Object.freeze({
  observations: 'observations',
  skeleton: 'skeleton',
  heldout: 'heldout',
  image: 'image',
});

export function jointInputKey(joint, field) {
  return joint + ':' + field;
}

export function validJointWeight(value) {
  return Number.isFinite(value) && value >= 0 && value <= 1;
}

const jointKeys = ['joint', jointField.weight, jointField.reason];

function matchesObservation(row, expected) {
  if (!row || Object.keys(row).length !== 2 || row.observation !== expected.observation) return false;
  if (!Array.isArray(row.joints) || row.joints.length !== expected.joints.length) return false;
  return row.joints.every((joint, index) =>
    joint && Object.keys(joint).length === jointKeys.length &&
    jointKeys.every(key => joint[key] === expected.joints[index][key]));
}

// 관측과 관절의 순서까지 요청과 일치하는 검증 결과만 내려받을 수 있다.
export function matchesJointWeights(checked, weights) {
  if (!checked || Object.keys(checked).length !== 2 || checked.schema !== weights.schema) return false;
  if (!Array.isArray(checked.views) || checked.views.length !== weights.views.length) return false;
  return checked.views.every((row, index) => matchesObservation(row, weights.views[index]));
}
