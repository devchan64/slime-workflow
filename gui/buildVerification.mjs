export const buildState = Object.freeze({
  idle: 'idle',
  queued: 'queued',
  running: 'running',
  completed: 'completed',
  failed: 'failed',
  cancelled: 'cancelled',
  checking: 'checking',
  ready: 'ready',
  rebuildRequired: 'rebuild_required',
  unavailable: 'unavailable',
});

export function isBuildVerificationFresh(verification,now=Date.now()){
  return Boolean(verification && verification.record?.status===buildState.rebuildRequired &&
    Number.isFinite(verification.checkedAt) && now>=verification.checkedAt && now-verification.checkedAt<30000);
}
