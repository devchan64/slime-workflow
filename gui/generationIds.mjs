export const generationStatus = Object.freeze({
  queued: 'queued',
  running: 'running',
  completed: 'completed',
  failed: 'failed',
  paused: 'paused',
  cancelled: 'cancelled',
  canceled: 'canceled',
});

export const mediaKind = Object.freeze({
  audio: 'audio',
  video: 'video',
  image: 'image',
  character: 'character',
});

export const mediaResultStatus = Object.freeze({
  available: 'available',
  unavailable: 'unavailable',
  not_ready: 'not_ready',
  partial: 'partial',
});

export const fileObservation = Object.freeze({
  unavailable: 'unavailable',
});
