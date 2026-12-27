import { generationStatus } from './generationIds.mjs';
export function liveJobStatus(job){return !job || [generationStatus.queued,generationStatus.running].includes(job.status);}
