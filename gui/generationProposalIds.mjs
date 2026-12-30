export const proposalKind = Object.freeze({
  audio: 'audio',
  video: 'video',
  writer: 'writer',
});

export const proposalQuery = Object.freeze({
  proposalJob: 'proposal_job',
  proposalOffset: 'proposal_offset',
  proposalSnapshot: 'proposal_snapshot',
});

export const writerMode = Object.freeze({
  prepare: 'prepare',
  learn: 'learn',
  write: 'write',
  deduplicate: 'deduplicate',
  edit: 'edit',
});

export const imageSampler = Object.freeze({
  euler: 'euler',
  lcm: 'lcm',
});

export const videoFrameMode = Object.freeze({
  first: 'first',
  last: 'last',
  firstLast: 'first_last',
  artReference: 'ref2va',
  text: 'text',
});

export const videoInputField = Object.freeze({
  images: 'images',
  editVideo: 'edit_video',
});

export const generationFormState = Object.freeze({
  externalReceipt: 'external_receipt',
  submitting: 'submitting',
});

export const videoProposalMode = Object.freeze({
  firstFrame: 'first_frame',
  videoEdit: 'video_edit',
});

export const motionAdapter = Object.freeze({
  none: 'none',
  weaponCombat: 'weapon_combat',
  motionRepairV2: 'motion_repair_v2',
});

export const generationView = Object.freeze({
  history: 'history',
});

export const generationQuery = Object.freeze({
  session: 'session',
  service: 'service',
  form: 'form',
  view: 'view',
  job: 'job',
  restore: 'restore',
});

export const mannequinStage = Object.freeze({
  jointed: 'jointed',
});

export const policyFailure = Object.freeze({
  timeout: 'timeout',
});

// 복원할 때는 저장된 이미지 수를 확인하고, 입력·전송 시에는 첫 장과 마지막 장을 같은 순서로 사용한다.
export const frameImageCounts = Object.freeze({
  [videoFrameMode.text]: 0,
  [videoFrameMode.first]: 1,
  [videoFrameMode.last]: 1,
  [videoFrameMode.firstLast]: 2,
});

export function usesFirstFrame(mode) {
  return mode === videoFrameMode.first || mode === videoFrameMode.firstLast;
}

export function usesLastFrame(mode) {
  return mode === videoFrameMode.last || mode === videoFrameMode.firstLast;
}

export const maximumArtReferences = 9;
export const minimumArtFrames = 39;

export function validVideoReferenceCount(mode, count) {
  if (mode === videoFrameMode.artReference) return count >= 1 && count <= maximumArtReferences;
  return Object.hasOwn(frameImageCounts, mode) && frameImageCounts[mode] === count;
}
