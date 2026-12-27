export const backupTarget = Object.freeze({
  canonical: 'canonical',
  latestSnapshot: 'latest_snapshot',
  snapshotManifest: 'snapshot_manifest',
  legacy: 'legacy',
});

export const backupBasis = Object.freeze({
  sha256: 'sha256',
  sizeAndMtime: 'size_and_mtime',
});

export const backupOperation = Object.freeze({
  sync: 'sync',
  verify: 'verify',
});

export const backupFileState = Object.freeze({
  verified: 'verified',
  backupOnly: 'backup_only',
});

export const backupFilter = Object.freeze({
  all: 'all',
});

export const backupJobState = Object.freeze({
  running: 'running',
  completed: 'completed',
  failed: 'failed',
  interrupted: 'interrupted',
  unknown: 'unknown',
});

export const metadataOrigin = Object.freeze({
  backupSnapshot: 'backup_snapshot',
  backupDirectory: 'backup_directory',
  local: 'local',
});

export const comparisonSource = Object.freeze({
  history: 'history',
  comparison: 'comparison',
});

export function canResumeBackup(job) {
  return job.operation === backupOperation.sync &&
    (job.status === backupJobState.failed || job.status === backupJobState.interrupted);
}
