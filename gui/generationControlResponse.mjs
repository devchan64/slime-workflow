import { generationStatus } from './generationIds.mjs';
import { managementCommandIds } from './managementIds.mjs';
// HTTP 성공 후에도 대상 작업과 재개·취소 접수 결과를 확인한다.
export function validateGenerationControlResponse(command, id, response) {
  if (!response || typeof response !== 'object' || Array.isArray(response) ||
      ('id' in response && response.id !== id)) return false;
  if (command === managementCommandIds.cancel) return response.cancel_requested === true;
  if (command === managementCommandIds.resume) return response.id === id && response.status === generationStatus.queued;
  return false;
}
