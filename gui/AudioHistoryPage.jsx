import { generationQuery } from './generationProposalIds.mjs';
import { AUDIO_HISTORY } from './generationHistoryRoutes.mjs';
import { managementServiceIds } from './managementIds.mjs';
import HistoryServiceSelect from './HistoryServiceSelect.jsx';
import InvalidHistoryJobNotice from './InvalidHistoryJobNotice.jsx';
import React, { useEffect, useRef, useState } from 'react';
import GeneratorHistory from './GeneratorHistory.jsx';
import GeneratorJobResult from './GeneratorJobResult.jsx';
import { untilAborted } from './managementCommand.js';
import { validGenerationJobId } from './generationJobId.mjs';

const services = {
  [managementServiceIds.musicMinimax]: { label: 'MiniMax Music 3', path: 'minimax-music-input' },
  [managementServiceIds.sfxDashengAudiogen]: { label: '효과음', path: 'sfx-input' },
  [managementServiceIds.musicHeartmula]: { label: 'HeartMuLa 3B · 사용 중단', path: 'heartmula-input' },
};
export { AUDIO_HISTORY };
export function audioHistoryUrl(service, session, id) {
  const q = new URLSearchParams({ service });
  if (session) q.set(generationQuery.session, session);
  if (validGenerationJobId(id)) q.set(generationQuery.job, id);
  return AUDIO_HISTORY + '?' + q;
}
export default function AudioHistoryPage({ service: legacyService, session: providedSession } = {}) {
  const q = new URLSearchParams(location.search),
    service = legacyService || q.get(generationQuery.service) || managementServiceIds.sfxDashengAudiogen,
    profile = Object.hasOwn(services, service) ? services[service] : null,
    session = providedSession ?? q.get(generationQuery.session) ?? '';
  const [job, setJob] = useState(validGenerationJobId(q.get(generationQuery.job)) ? q.get(generationQuery.job) : ''),
    [revision, setRevision] = useState(0),
    [notice, setNotice] = useState('');
  const historyRef = useRef(null),
    resultRef = useRef(null);
  function cleaned(message) {
    setJob('');
    setNotice(message);
    setRevision((n) => n + 1);
  }
  async function readJob(id, { signal } = {}) {
    const response = await untilAborted(
      fetch('/management/assistant/' + profile.path + '/' + encodeURIComponent(id), {
        cache: 'no-store',
        signal,
      }),
      signal,
    );
    const record = await untilAborted(response.json(), signal);
    if (!response.ok)
      throw Error(
        typeof record?.detail === 'string' ? record.detail : '저장된 오디오 입력을 확인할 수 없습니다.',
      );
    if (record?.id !== id || !record.request || typeof record.request !== 'object')
      throw Error('저장된 오디오 입력 형식을 확인할 수 없습니다.');
    return record;
  }
  function restore(_input, record) {
    if (!validGenerationJobId(record.id)) throw Error('작업 ID를 확인하세요.');
    const p = new URLSearchParams({ restore: record.id });
    if (session) p.set(generationQuery.session, session);
    location.assign('/management/frame/' + service + '/?' + p);
  }
  useEffect(() => {
    document.title = '오디오 생성이력';
    const d = historyRef.current?.querySelector('details.generator-history');
    if (d) d.open = true;
  }, [service]);
  const archived = service === managementServiceIds.musicHeartmula;
  const serviceSelector = (
    <HistoryServiceSelect
      service={profile ? service : ''}
      options={Object.entries(services).map(([id, profile]) => [id, profile.label])}
      urlForService={(id) => audioHistoryUrl(id, session)}
    />
  );
  if (!profile)
    return (
      <article className="generator-page-common history-standalone">
        <h1>오디오 생성이력</h1>
        {serviceSelector}
      </article>
    );
  return (
    <article
      className={
        'generator-page-common history-standalone' +
        (service === managementServiceIds.musicMinimax ? ' minimax-music-page' : '')
      }
    >
      <h1>오디오 생성이력</h1>
      <nav className="generator-section-navigation" aria-label="생성기 페이지 이동">
        <a
          href={
            '/management/frame/' +
            (archived ? managementServiceIds.musicMinimax : service) +
            '/' +
            (session ? '?' + new URLSearchParams({ session }) : '')
          }
        >
          {archived ? 'MiniMax 음악 생성' : '생성기 입력폼'}
        </a>
        <span aria-current="page">생성기 생성이력</span>
      </nav>
      <InvalidHistoryJobNotice />
      {serviceSelector}
      <p>
        {archived
          ? 'HeartMuLa는 사용 중단되었습니다. 기존 작업의 입력과 결과는 계속 확인할 수 있습니다.'
          : '선택한 생성기의 이력만 표시합니다.'}
      </p>
      <div ref={historyRef}>
        <GeneratorHistory
          allowMarkerFilter
          resultFirst={service === managementServiceIds.musicMinimax}
          card
          allowPriority={!archived}
          showInputs
          toggleResult
          key={service + ':' + revision}
          service={service}
          readJobWithSignal={readJob}
          resultId={job}
          openResult={setJob}
          onCloseResult={() => setJob('')}
          restore={archived ? undefined : restore}
          onSelectedDeleted={(id, message) => {
            if (job === id) setJob('');
            setNotice(message);
            setRevision((n) => n + 1);
          }}
          renderResult={(id) => (
            <section ref={resultRef} tabIndex={-1} aria-label="선택한 오디오 작업 결과">
              <GeneratorJobResult
                showSavedInputs={service !== managementServiceIds.musicMinimax}
                selectionControls
                job={id}
                service={service}
                kind="audio"
                readJobWithSignal={readJob}
                onDeleted={cleaned}
              />
            </section>
          )}
        />
      </div>
      {notice && <p role="status">{notice}</p>}
      <GeneratorJobResult selectionControls job="" service={service} kind="audio" onDeleted={cleaned} />
    </article>
  );
}
