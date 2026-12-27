export const DWPOSE_INPUT_ROOT = '/management/assistant/dwpose-input/';
const HANDS_HEADER = 'X-Pose-Hands';
const FACE_HEADER = 'X-Pose-Face';
const headerFlags = new Map([['true', true], ['false', false]]);

function readPoseFlag(headers, name) {
  const flag = headerFlags.get(headers.get(name));
  if (flag === undefined) throw Error('저장된 포즈 옵션을 확인할 수 없습니다.');
  return flag;
}

export function readPoseOptions(headers) {
  return {
    pose_include_hands: readPoseFlag(headers, HANDS_HEADER),
    pose_include_face: readPoseFlag(headers, FACE_HEADER),
  };
}
