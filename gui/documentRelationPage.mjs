import { managementCommand } from './managementCommand.js';
import { managementCommandIds, managementServiceIds } from './managementIds.mjs';

// 변경이 끝난 뒤 목록 조회만 실패하면 이전 행을 재사용하지 않도록 두 결과를 구분한다.
export async function loadDocumentRelationPage({ offset, command, id }, sendCommand = managementCommand) {
  if (command) await sendCommand(managementServiceIds.hermesAgent, command, { id });
  try {
    const page = await sendCommand(
      managementServiceIds.hermesAgent,
      managementCommandIds.hermesRelationList,
      { offset },
    );
    if (!Array.isArray(page?.items)) throw new Error('검토 목록 응답을 확인할 수 없습니다.');
    return { page, changeApplied: Boolean(command) };
  } catch (refreshError) {
    if (!command) throw refreshError;
    return { page: null, changeApplied: true, refreshError };
  }
}
