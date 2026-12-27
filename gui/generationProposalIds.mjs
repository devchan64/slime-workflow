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
