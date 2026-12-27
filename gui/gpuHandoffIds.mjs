export const residentState = Object.freeze({ ready: 'ready', notFound: 'not_found' });

export const handoffState = Object.freeze({
  approved: 'approved',
  waitingRelease: 'waiting_release',
  submitting: 'submitting',
  running: 'running',
  reloadQueued: 'reload_queued',
  reloading: 'reloading',
  cancelWaitingRelease: 'cancel_waiting_release',
  cancelReloadQueued: 'cancel_reload_queued',
  cancelReloading: 'cancel_reloading',
  rejectedReloadQueued: 'rejected_reload_queued',
  rejectedReloading: 'rejected_reloading',
  rejected: 'rejected',
  ready: 'ready',
  cancelled: 'cancelled',
  withdrawn: 'withdrawn',
  needsAttention: 'needs_attention',
  notFound: 'not_found',
  checking: 'checking',
});
