import { proposalKind, proposalQuery, writerMode } from './generationProposalIds.mjs';
import {
  hasUniqueSessionProposal,
  proposalPageRequest,
  matchesProposalMarker,
} from './proposalSessionPage.mjs';
import { managementCommandIds, managementServiceIds } from './managementIds.mjs';
import { untilAborted } from './managementCommand.js';

const generationProposalTypes = new Map([
  [proposalKind.audio, { marker: 'AUDIO', command: managementCommandIds.hermesAudioProposal }],
  [proposalKind.video, { marker: 'VIDEO', command: managementCommandIds.hermesVideoProposal }],
  [proposalKind.writer, { marker: 'WRITER', command: managementCommandIds.hermesWriterProposal }],
]);

export function generationProposalScope(search, session, kind) {
  const query = new URLSearchParams(search),
    job = query.get(proposalQuery.proposalJob);
  if (!job) return null;
  const offset = query.get(proposalQuery.proposalOffset);
  if (!/^\d+$/.test(offset || '')) throw new Error('대화 이력 정보를 확인할 수 없습니다.');
  return { session, job, snapshot: query.get(proposalQuery.proposalSnapshot), offset: Number(offset), kind };
}
export async function writerProposalId(session, job) {
  if (
    !/^[a-f0-9]{32}$/.test(session || '') ||
    !/^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}$/.test(job || '') ||
    !globalThis.crypto?.subtle
  )
    throw new Error('안전한 작가 제안 접수를 확인할 수 없습니다.');
  const digest = await crypto.subtle.digest(
    'SHA-256',
    new TextEncoder().encode(JSON.stringify([session, job])),
  );
  return (
    'writer_' + Array.from(new Uint8Array(digest), (value) => value.toString(16).padStart(2, '0')).join('')
  );
}
export async function readGenerationProposal(
  command,
  { session, job, snapshot, offset, kind },
  { signal } = {},
) {
  const proposalType = generationProposalTypes.get(kind);
  if (
    !proposalType ||
    !/^[a-f0-9]{32}$/.test(session || '') ||
    !/^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}$/.test(job || '') ||
    !/^[a-f0-9]{64}$/.test(snapshot || '') ||
    !Number.isInteger(offset) ||
    offset < 0
  )
    throw new Error('대화 이력 정보를 확인할 수 없습니다.');
  const controller = new AbortController();
  let timedOut = false;
  const abort = () => controller.abort();
  if (signal?.aborted) controller.abort();
  else signal?.addEventListener('abort', abort, { once: true });
  const timeout = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, 30000);
  try {
    if (controller.signal.aborted) throw new DOMException('대화 제안 조회가 중단됐습니다.', 'AbortError');
    const page = await untilAborted(
      command(
        managementServiceIds.hermesAgent,
        managementCommandIds.hermesSessionView,
        proposalPageRequest({ session, offset, snapshot }),
        { signal: controller.signal },
      ),
      controller.signal,
    );
    if (
      !hasUniqueSessionProposal(
        page,
        { session, offset, snapshot, job },
        matchesProposalMarker(proposalType.marker),
      )
    )
      throw new Error('대화 이력이 변경되었거나 제안 작업을 확인할 수 없습니다.');
    if (controller.signal.aborted) throw new DOMException('대화 제안 조회가 중단됐습니다.', 'AbortError');
    const response = await untilAborted(
      command(
        managementServiceIds.hermesAgent,
        proposalType.command,
        { id: job },
        { signal: controller.signal },
      ),
      controller.signal,
    );
    if (response.job_id !== job || !response.proposal || typeof response.proposal !== 'object')
      throw new Error('제안을 확인할 수 없습니다.');
    const p = response.proposal;
    if (
      kind === proposalKind.audio &&
      (p.service !== managementServiceIds.sfxDashengAudiogen ||
        !p.request ||
        typeof p.request.prompt !== 'string')
    )
      throw new Error('오디오 제안을 확인할 수 없습니다.');
    if (
      kind === proposalKind.video &&
      (![
        managementServiceIds.dwpose,
        managementServiceIds.minimaxH3I2v,
        managementServiceIds.minimaxH3Ref2va,
      ].includes(p.service) ||
        typeof p.mode !== 'string' ||
        typeof p.prompt !== 'string')
    )
      throw new Error('영상 제안을 확인할 수 없습니다.');
    if (
      kind === proposalKind.writer &&
      (typeof p.mode !== 'string' ||
        typeof p.prompt !== 'string' ||
        (p.mode === writerMode.edit && typeof p.target_path !== 'string'))
    )
      throw new Error('작가 제안을 확인할 수 없습니다.');
    return p;
  } catch (error) {
    if (timedOut) throw new Error('대화 제안 조회 시간이 초과됐습니다.');
    throw error;
  } finally {
    clearTimeout(timeout);
    signal?.removeEventListener('abort', abort);
  }
}
export function audioProposalInputs(defaults, proposal, service) {
  if (
    !defaults ||
    typeof defaults !== 'object' ||
    proposal?.service !== service ||
    !proposal.request ||
    proposal.request.action !== managementCommandIds.generate
  )
    throw new Error('제안한 생성기와 현재 도구가 다릅니다.');
  const fields =
    service === managementServiceIds.musicHeartmula
      ? ['prompt', 'lyrics', 'duration_seconds', 'seed', 'loop_request']
      : service === managementServiceIds.sfxDashengAudiogen
        ? ['prompt', 'seed', 'loop_request']
        : [];
  if (!fields.length || fields.some((field) => !(field in proposal.request)))
    throw new Error('제안 입력을 확인할 수 없습니다.');
  return { ...defaults, ...Object.fromEntries(fields.map((field) => [field, proposal.request[field]])) };
}
