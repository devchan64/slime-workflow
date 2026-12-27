export const catalogOrder = Object.freeze({ catalog: 'catalog', allocated: 'allocated' });
export const comparisonState = Object.freeze({
  matches: 'matches',
  different: 'different',
  unavailable: 'unavailable',
});
export const copyEvidence = Object.freeze({
  recordedSource: 'recorded_source_copy_sha256',
  recordedFixed: 'recorded_fixed_sha256',
});

const ACTIVITY_AVAILABLE = 'available';

export function activityAvailable(observation) {
  return observation?.status === ACTIVITY_AVAILABLE;
}
