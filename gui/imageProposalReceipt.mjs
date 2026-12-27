import {
  hasUniqueSessionProposal,
  proposalPageRequest,
  matchesProposalMarker,
} from './proposalSessionPage.mjs';
import { managementCommandIds, managementServiceIds } from './managementIds.mjs';
// A proposal has one receipt across tabs; the gateway also locks this ID.
const IMAGE_PROPOSAL_KIND = 'IMAGE';
export async function imageProposalRequestId(session, job, service) {
  if (
    !/^[a-f0-9]{32}$/.test(session || '') ||
    !/^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}$/.test(job || '') ||
    !/^(?:minimax-h3-image|minimax-h3-i2v)$/.test(service || '')
  )
    throw new Error('대화 또는 제안의 식별자를 확인할 수 없습니다.');
  if (!globalThis.crypto?.subtle)
    throw new Error(
      '안전한 접수 확인을 사용할 수 없습니다. localhost 또는 HTTPS 주소로 워크플로 화면을 열어 주세요.',
    );
  const bytes = new TextEncoder().encode(JSON.stringify([session, job, service]));
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  return (
    'flux_' + Array.from(new Uint8Array(digest), (value) => value.toString(16).padStart(2, '0')).join('')
  );
}

export async function verifyImageProposal(command, scope, proposal) {
  const { session, job, snapshot, offset } = scope || {};
  if (
    !/^[a-f0-9]{32}$/.test(session || '') ||
    !/^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}$/.test(job || '') ||
    !/^[a-f0-9]{64}$/.test(snapshot || '') ||
    !Number.isInteger(offset) ||
    offset < 0
  )
    throw new Error('대화 이력 정보를 확인할 수 없습니다. 대화를 다시 조회하세요.');
  const page = await command(
    managementServiceIds.hermesAgent,
    managementCommandIds.hermesSessionView,
    proposalPageRequest({ session, offset, snapshot }),
  );
  if (
    !hasUniqueSessionProposal(
      page,
      { session, offset, snapshot, job },
      matchesProposalMarker(IMAGE_PROPOSAL_KIND),
    )
  )
    throw new Error(
      '대화 이력이 변경되었거나 이미지 제안 작업을 확인할 수 없습니다. 대화를 다시 조회하세요.',
    );
  const result = await command(managementServiceIds.hermesAgent, managementCommandIds.hermesImageProposal, {
    id: job,
  });
  if (
    result.job_id !== job ||
    !result.proposal ||
    (proposal && JSON.stringify(result.proposal) !== JSON.stringify(proposal))
  )
    throw new Error('이미지 제안이 변경되었습니다. 대화를 다시 조회하세요.');
  return result.proposal;
}
