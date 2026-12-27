import { generationQuery } from './generationProposalIds.mjs';
import { MINI_MAX_IMAGE_HISTORY, imageHistoryForm } from './generationHistoryRoutes.mjs';
import { minimaxProfiles } from './minimaxProfiles.mjs';
import InvalidHistoryJobNotice from './InvalidHistoryJobNotice.jsx';
import React, { useEffect, useRef, useState } from 'react';
import { SendBuildingReview } from './BuildingReviewCandidate.jsx';
import GeneratorHistory from './GeneratorHistory.jsx';
import HistoryCleanup from './HistoryCleanup.jsx';
import MediaJobResult from './MediaJobResult.jsx';
import GeneratorJobControls from './GeneratorJobControls.jsx';
import { validGenerationJobId } from './generationJobId.mjs';
import { untilAborted } from './managementCommand.js';

export { MINI_MAX_IMAGE_HISTORY };
export function minimaxImageHistoryUrl(building, id, session = '', mannequin = false, profile = '') {
  const q = new URLSearchParams();
  if (building) q.set(generationQuery.form, imageHistoryForm.building);
  else if (mannequin) q.set(generationQuery.form, imageHistoryForm.mannequin);
  if (Object.hasOwn(minimaxProfiles, profile)) q.set(generationQuery.form, profile);
  if (session) q.set(generationQuery.session, session);
  if (id) q.set(generationQuery.job, id);
  return MINI_MAX_IMAGE_HISTORY + (q.size ? '?' + q : '') + (id ? '#job-result' : '');
}
export function MiniMaxImageHistory({
  job,
  setJob,
  revision,
  setRevision,
  readJob,
  restore,
  historyRef,
  resultRef,
  profile,
  building = false,
}) {
  useEffect(() => {
    const details = historyRef.current?.querySelector('details.generator-history');
    if (details) details.open = true;
  }, [historyRef]);
  return (
    <div ref={historyRef} tabIndex={-1}>
      <GeneratorHistory
        key={revision}
        service="minimax-h3-image"
        statusCommand="status"
        card
        allowPriority
        toggleResult
        renderSelectionAction={
          building
            ? (record) => (
                <SendBuildingReview key={record.id} id={record.id} status={record.recorded_status} />
              )
            : undefined
        }
        readJobWithSignal={readJob}
        restore={restore}
        openResult={setJob}
        resultId={job}
        onCloseResult={() => setJob('')}
        onSelectedDeleted={(id) => {
          if (id === job) setJob('');
          setRevision((n) => n + 1);
        }}
        footer={
          <HistoryCleanup
            service="minimax-h3-image"
            allowSelected={false}
            onDeleted={() => {
              setJob('');
              setRevision((n) => n + 1);
            }}
          />
        }
        renderResult={(id) => (
          <section
            id={id === job ? 'job-result' : undefined}
            ref={id === job ? resultRef : undefined}
            tabIndex={-1}
            aria-label="선택한 이미지 작업 결과"
          >
            <MediaJobResult
              kind="image"
              service="minimax-h3-image"
              id={id}
              historyOrder
              tilePreview={profile === imageHistoryForm.seamless}
            >
              {(record, refresh, { stale }) =>
                record && (
                  <GeneratorJobControls
                    service="minimax-h3-image"
                    id={id}
                    state={record.status}
                    refresh={refresh}
                    disabled={stale}
                    showActions={false}
                  />
                )
              }
            </MediaJobResult>
          </section>
        )}
      />
    </div>
  );
}
export default function MiniMaxImageHistoryPage({
  building: legacyBuilding = false,
  mannequin: legacyMannequin = false,
  profile: legacyProfile = '',
} = {}) {
  const q = new URLSearchParams(location.search),
    building = legacyBuilding || q.get(generationQuery.form) === imageHistoryForm.building,
    mannequin = legacyMannequin || q.get(generationQuery.form) === imageHistoryForm.mannequin,
    session = q.get(generationQuery.session) || '';
  const profile = legacyProfile || q.get(generationQuery.form);
  const title = Object.hasOwn(minimaxProfiles, profile)
    ? 'MiniMax H3 ' + minimaxProfiles[profile].label + ' 생성이력'
    : building
      ? 'MiniMax H3 건물 생성이력'
      : mannequin
        ? 'MiniMax H3 마네킨 생성이력'
        : 'MiniMax H3 이미지 생성이력';
  const form = Object.hasOwn(minimaxProfiles, profile)
    ? '/management/frame/minimax-h3-' + profile + '-generator/'
    : building
      ? '/management/frame/minimax-h3-building-generator/'
      : mannequin
        ? '/management/frame/minimax-h3-mannequin-generator/'
        : '/management/frame/minimax-h3-image-generator/';
  const [job, setJob] = useState(validGenerationJobId(q.get(generationQuery.job)) ? q.get(generationQuery.job) : ''),
    [revision, setRevision] = useState(0);
  const historyRef = useRef(null),
    resultRef = useRef(null);
  useEffect(() => {
    document.title = title;
  }, [title]);
  // 선택한 결과를 새로고침하거나 주소를 공유해도 같은 작업을 연다.
  useEffect(() => {
    const url = new URL(location.href);
    if (job) {
      url.searchParams.set(generationQuery.job, job);
      url.hash = 'job-result';
    } else if (validGenerationJobId(url.searchParams.get(generationQuery.job))) {
      url.searchParams.delete(generationQuery.job);
      if (url.hash === '#job-result') url.hash = '';
      if (url.pathname !== MINI_MAX_IMAGE_HISTORY) url.searchParams.set('view', 'history');
    } else return;
    if (url.href !== location.href) history.replaceState(history.state, '', url);
  }, [job]);
  async function readJob(id, { signal } = {}) {
    const response = await untilAborted(
      fetch('/management/assistant/minimax-h3-image-input/' + encodeURIComponent(id), {
        signal,
        cache: 'no-store',
      }),
      signal,
    );
    if (!response.ok) throw Error('저장된 입력을 읽을 수 없습니다.');
    const record = await untilAborted(response.json(), signal);
    if (record?.id !== id || !record?.request || typeof record.request !== 'object')
      throw Error('저장된 입력을 확인할 수 없습니다.');
    return record;
  }
  function restore(request, record) {
    if (!validGenerationJobId(record.id)) throw Error('작업 ID를 확인할 수 없습니다.');
    const params = new URLSearchParams({ restore: record.id });
    if (session) params.set(generationQuery.session, session);
    location.assign(form + '?' + params);
  }
  return (
    <article className="media-generator-page generator-page-common history-standalone">
      <h1>{title}</h1>
      <nav className="generator-section-navigation" aria-label="생성기 페이지 이동">
        <a href={form + (session ? '?' + new URLSearchParams({ session }) : '')}>생성기 입력폼</a>
        <span aria-current="page">생성기 생성이력</span>
        {job && (
          <a
            href={minimaxImageHistoryUrl(building, job, session, mannequin, profile)}
            target="_blank"
            rel="noopener"
          >
            선택한 작업 열기 (새 탭)
          </a>
        )}
        {building && (
          <a href="/management/frame/building-editor/" target="_blank" rel="noopener">
            건물 검수 페이지 (새 탭)
          </a>
        )}
      </nav>
      <InvalidHistoryJobNotice />
      <p>MiniMax 이미지 생성기의 전체 이력을 함께 표시합니다.</p>
      <MiniMaxImageHistory
        job={job}
        setJob={setJob}
        revision={revision}
        setRevision={setRevision}
        readJob={readJob}
        restore={restore}
        historyRef={historyRef}
        resultRef={resultRef}
        building={building}
        profile={profile}
      />
    </article>
  );
}
