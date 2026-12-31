import React, { useEffect, useRef, useState } from 'react';
import GeneratorPageIdentity from '../../GeneratorPageIdentity.jsx';
import GeneratorUsage from '../../GeneratorUsage.jsx';
import GeneratorSectionCard from '../../GeneratorSectionCard.jsx';
import { managementCommand } from '../../managementCommand.js';
import { managementServiceIds, managementCommandIds } from '../../managementIds.mjs';
import { generationStatus } from '../../generationIds.mjs';
import {
  studioServiceName,
  studioCommandNames as commands,
  studioFileKinds as kinds,
  studioProjectQuery,
  executeStudioCommand,
  readStudioFile,
  decodeStudioBytes,
  encodeStudioFile,
  downloadStudioBlob,
} from './studioClient.mjs';
import StudioViewport from './Viewport.jsx';
import './studio.css';
const animationGeneratorPath = '/management/frame/animationgpt-generator/';
const studioFileExtensions = {
  model: 'glb',
  baked: 'glb',
  report: 'json',
  tracks: 'json',
  mask: 'png',
};
const studioDownloadLabels = {
  model: '모델 GLB',
  baked: '베이크 GLB',
  report: '검수 JSON',
  tracks: '궤적 JSON',
  mask: '윤곽 비교 PNG',
};
const referencePngPrefix = 'data:image/png;base64,';
const formatPercentageValue = (selectedInputValue) => (selectedInputValue * 100).toFixed(2) + '%';
async function loadStudioRevision(projectNameValue, projectRevisionNumber) {
  const revisionManifestData = await executeStudioCommand(commands.read, {
    project: projectNameValue,
    revision: projectRevisionNumber,
  });
  const [originalModelBytes, bakedModelBytes, motionTrackData, silhouetteMaskBytes] = await Promise.all(
    [kinds.model, kinds.baked, kinds.tracks, kinds.mask].map((studioFileKind) =>
      revisionManifestData.files[studioFileKind]
        ? readStudioFile(revisionManifestData, studioFileKind)
        : null,
    ),
  );
  return {
    ...revisionManifestData,
    sourceModel: originalModelBytes,
    model: bakedModelBytes ?? originalModelBytes,
    mask: silhouetteMaskBytes,
    tracks: motionTrackData ? JSON.parse(new TextDecoder().decode(decodeStudioBytes(motionTrackData))) : null,
  };
}
export default function ModelingStudioPage() {
  const [availableStudioProjects, setAvailableStudioProjects] = useState([]),
    [availableMotionJobs, setAvailableMotionJobs] = useState([]);
  const [studioRevisionData, setStudioRevisionData] = useState(null),
    [studioErrorMessage, setStudioErrorMessage] = useState('');
  const [isCommandRunning, setIsCommandRunning] = useState(false),
    [projectNameInput, setProjectNameInput] = useState(''),
    [selectedMotionJob, setSelectedMotionJob] = useState('');
  const [showCreationForm, setShowCreationForm] = useState(false);
  const modelFileInput = useRef(),
    referenceFileInput = useRef(),
    studioOperationLock = useRef(false);
  const [isExportRunning, setIsExportRunning] = useState(false);
  const isStudioBusy = isCommandRunning || isExportRunning;
  const latestRevisionNumber = studioRevisionData?.revisions.at(-1);
  async function performStudioOperation(studioOperationTask) {
    if (studioOperationLock.current) return;
    studioOperationLock.current = true;
    setIsCommandRunning(true);
    setStudioErrorMessage('');
    try {
      await studioOperationTask();
    } catch (failureReasonValue) {
      setStudioErrorMessage(failureReasonValue.message || String(failureReasonValue));
    } finally {
      setIsCommandRunning(false);
      studioOperationLock.current = false;
    }
  }
  async function openStudioProject(projectNameValue, projectRevisionNumber) {
    if (!projectNameValue) return;
    const loadedRevisionData = await loadStudioRevision(projectNameValue, projectRevisionNumber);
    setStudioRevisionData(loadedRevisionData);
    setSelectedMotionJob(loadedRevisionData.job ?? '');
    const projectPageUrl = new URL(location.href);
    projectPageUrl.searchParams.set(studioProjectQuery, projectNameValue);
    history.replaceState(null, '', projectPageUrl);
  }
  async function refreshStudioProjects(projectNameValue) {
    const availableProjectList = (await executeStudioCommand(commands.list)).projects;
    setAvailableStudioProjects(availableProjectList);
    if (availableProjectList.length)
      await openStudioProject(projectNameValue || availableProjectList[0].project);
    else setShowCreationForm(true);
  }
  async function refreshMotionHistory() {
    const historyResponseData = await managementCommand(
      managementServiceIds.animationGpt,
      managementCommandIds.history,
    );
    setAvailableMotionJobs(
      historyResponseData.jobs.filter(
        (motionJobRecord) => motionJobRecord.status === generationStatus.completed,
      ),
    );
  }
  useEffect(() => {
    performStudioOperation(async () => {
      await refreshStudioProjects(new URLSearchParams(location.search).get(studioProjectQuery));
      await refreshMotionHistory();
    });
  }, []);
  const createStudioProject = () =>
    performStudioOperation(async () => {
      const selectedModelFile = modelFileInput.current.files[0];
      const createdProjectData = await executeStudioCommand(commands.create, {
        project: projectNameInput.trim(),
        ...(selectedModelFile
          ? {
              model: await encodeStudioFile(selectedModelFile),
            }
          : {}),
      });
      setShowCreationForm(false);
      setProjectNameInput('');
      await refreshStudioProjects(createdProjectData.project);
    });
  const saveStudioRevision = (studioCommandName, buildCommandPayload) =>
    performStudioOperation(async () => {
      const commandPayloadData = await buildCommandPayload();
      const commandResultData = await executeStudioCommand(studioCommandName, {
        project: studioRevisionData.project,
        base: studioCommandName === commands.restore ? latestRevisionNumber : studioRevisionData.revision,
        ...commandPayloadData,
      });
      await refreshStudioProjects(commandResultData.project);
    });
  const downloadRevisionFile = (studioFileKind) =>
    performStudioOperation(async () => {
      const encodedFileData = await readStudioFile(studioRevisionData, studioFileKind);
      downloadStudioBlob(
        studioRevisionData.project +
          '-r' +
          studioRevisionData.revision +
          '-' +
          studioFileKind +
          '.' +
          studioFileExtensions[studioFileKind],
        new Blob([decodeStudioBytes(encodedFileData)]),
      );
    });
  return (
    <main className="single-generator-shell generator-page-standalone-shell">
      <article className="single-generator-page generator-page-common studio-page">
        <GeneratorPageIdentity
          service={studioServiceName}
          changelogCard
          description="한 모델에서 조형과 리깅을 편집하고 원본 손목선, 자동 궤적, 양팔 IK를 비교합니다."
        />
        <GeneratorUsage generator={studioServiceName} />
        <fieldset disabled={isStudioBusy} className="studio-row">
          <label>
            프로젝트
            <select
              value={studioRevisionData?.project ?? ''}
              onChange={(inputChangeEvent) =>
                performStudioOperation(() => openStudioProject(inputChangeEvent.target.value))
              }
            >
              <option value="" disabled>
                선택
              </option>
              {availableStudioProjects.map((projectListEntry) => (
                <option key={projectListEntry.project} value={projectListEntry.project}>
                  {projectListEntry.project}
                </option>
              ))}
            </select>
          </label>
          {studioRevisionData && (
            <label>
              리비전
              <select
                value={studioRevisionData.revision}
                onChange={(inputChangeEvent) =>
                  performStudioOperation(() =>
                    openStudioProject(studioRevisionData.project, +inputChangeEvent.target.value),
                  )
                }
              >
                {[...studioRevisionData.revisions].reverse().map((revisionNumberValue) => (
                  <option key={revisionNumberValue} value={revisionNumberValue}>
                    r{revisionNumberValue}
                    {revisionNumberValue === latestRevisionNumber ? ' · 최신' : ''}
                  </option>
                ))}
              </select>
            </label>
          )}
          <button
            onClick={() => performStudioOperation(() => refreshStudioProjects(studioRevisionData?.project))}
          >
            최신 불러오기
          </button>
          <button onClick={() => setShowCreationForm(!showCreationForm)}>
            {showCreationForm ? '닫기' : '새 프로젝트'}
          </button>
          {studioRevisionData && latestRevisionNumber !== studioRevisionData.revision && (
            <button
              onClick={() =>
                saveStudioRevision(commands.restore, () => ({
                  target: studioRevisionData.revision,
                }))
              }
            >
              이 버전으로 새 리비전 만들기
            </button>
          )}
        </fieldset>
        {showCreationForm && (
          <fieldset className="studio-row" disabled={isStudioBusy}>
            <label>
              프로젝트 이름
              <input
                maxLength={64}
                value={projectNameInput}
                onChange={(inputChangeEvent) => setProjectNameInput(inputChangeEvent.target.value)}
                placeholder="가람-기본복장"
              />
            </label>
            <label>
              GLB · 생략하면 기본 인체
              <input ref={modelFileInput} type="file" accept=".glb" />
            </label>
            <button disabled={!projectNameInput.trim()} onClick={createStudioProject}>
              프로젝트 만들기
            </button>
          </fieldset>
        )}
        {studioErrorMessage && <p role="alert">{studioErrorMessage}</p>}
        {isCommandRunning && <p role="status">프로젝트 처리 중 · 소요 시간 계산 중</p>}
        {studioRevisionData && (
          <>
            <div className="studio-row">
              <h2>
                {studioRevisionData.project} · r{studioRevisionData.revision}
              </h2>
              <span>
                {studioRevisionData.structure.parts.length}개 메시 · 삼각형{' '}
                {studioRevisionData.structure.triangles.toLocaleString()}개 · 스킨{' '}
                {studioRevisionData.structure.skins}개
              </span>
              {studioRevisionData.metrics && (
                <span>
                  {studioRevisionData.metrics.frames}F · {studioRevisionData.metrics.fps}fps · 수정{' '}
                  {studioRevisionData.curves.length}회
                </span>
              )}
            </div>
            <StudioViewport
              onExport={setIsExportRunning}
              key={JSON.stringify([
                studioRevisionData.project,
                studioRevisionData.job,
                studioRevisionData.metrics?.frames,
              ])}
              asset={studioRevisionData}
              save={saveStudioRevision}
              reportError={setStudioErrorMessage}
              disabled={isStudioBusy || latestRevisionNumber !== studioRevisionData.revision}
            />
            <GeneratorSectionCard
              title="AnimationGPT 모션 연결"
              summary={studioRevisionData.job || '20fps · 22관절'}
              defaultOpen={!studioRevisionData.tracks}
            >
              <p>
                기존 생성기에서 새 동작을 만들거나 완료한 이력을 선택합니다. 새 모션은 기존 수정 키를 제외한
                새 리비전으로 시작합니다.
              </p>
              <div className="studio-row">
                <a href={animationGeneratorPath} target="_blank" rel="noreferrer">
                  모션 생성기 열기
                </a>
                <button disabled={isStudioBusy} onClick={() => performStudioOperation(refreshMotionHistory)}>
                  완료 이력 갱신
                </button>
              </div>
              <label>
                완료 모션
                <select
                  value={selectedMotionJob}
                  onChange={(inputChangeEvent) => setSelectedMotionJob(inputChangeEvent.target.value)}
                >
                  <option value="">작업 선택</option>
                  {availableMotionJobs.map((currentListItem) => (
                    <option value={currentListItem.id} key={currentListItem.id}>
                      {currentListItem.history_tag} · {currentListItem.id}
                    </option>
                  ))}
                </select>
              </label>
              <button
                disabled={
                  isStudioBusy || !selectedMotionJob || latestRevisionNumber !== studioRevisionData.revision
                }
                onClick={() =>
                  saveStudioRevision(commands.motion, () => ({
                    job: selectedMotionJob,
                  }))
                }
              >
                리타기팅 · 궤적 생성
              </button>
            </GeneratorSectionCard>
            <GeneratorSectionCard
              title="8방향 실루엣"
              summary={
                studioRevisionData.silhouette
                  ? '평균 ' + formatPercentageValue(studioRevisionData.silhouette.mean) + ' / 목표 95%'
                  : '정면부터 45° 간격 · 목표 95%'
              }
              defaultOpen={!!studioRevisionData.silhouette}
            >
              <p>
                장비 없는 대기 모델을 4열 2행 원화와 비교합니다. 주황은 부족, 청록은 초과, 남색은 일치한
                영역입니다.
              </p>
              <div className="studio-row">
                <input aria-label="8방향 원화" type="file" accept="image/png" ref={referenceFileInput} />
                <button
                  disabled={isStudioBusy || latestRevisionNumber !== studioRevisionData.revision}
                  onClick={() =>
                    saveStudioRevision(commands.silhouette, async () => ({
                      reference: await encodeStudioFile(referenceFileInput.current.files[0]),
                    }))
                  }
                >
                  원화 대조
                </button>
              </div>
              {studioRevisionData.silhouette && (
                <>
                  <button
                    disabled={isStudioBusy || latestRevisionNumber !== studioRevisionData.revision}
                    onClick={() => saveStudioRevision(commands.optimize, () => ({}))}
                  >
                    단일 모델 윤곽 최적화
                  </button>
                  <strong>
                    {studioRevisionData.silhouette.passed ? '목표 달성' : '목표 미달'} · 현재 정렬의 반대 방향
                    비교 상한 {formatPercentageValue(studioRevisionData.silhouette.alignedBound)}
                  </strong>
                  <p>
                    {studioRevisionData.silhouette.views
                      .map(
                        (selectedInputValue, currentItemIndex) =>
                          currentItemIndex * 45 + '° ' + formatPercentageValue(selectedInputValue),
                      )
                      .join('　')}
                  </p>
                  <img
                    src={referencePngPrefix + studioRevisionData.mask}
                    alt="여덟 방향의 원화와 모델 윤곽 차이"
                  />
                </>
              )}
            </GeneratorSectionCard>
            <GeneratorSectionCard title="검수 · 내보내기" summary="로컬 후보 · 자동 등록 없음" defaultOpen>
              {studioRevisionData.quality_warnings?.length > 0 && (
                <p role="status">{studioRevisionData.quality_warnings.join(' · ')}</p>
              )}
              {studioRevisionData.metrics && (
                <p>
                  최대 회전 변화　원본 {studioRevisionData.metrics.sourceMaxTurn.toFixed(1)}° → 자동{' '}
                  {studioRevisionData.metrics.auto.maxTurn.toFixed(1)}° → 수정{' '}
                  {studioRevisionData.metrics.final.maxTurn.toFixed(1)}° · 최대 도달 보정{' '}
                  {studioRevisionData.metrics.reachMaxCm.toFixed(1)}cm · 발 이동 차이{' '}
                  {studioRevisionData.metrics.footDriftMm.toFixed(2)}mm
                </p>
              )}
              <div className="studio-row">
                {Object.entries(studioDownloadLabels)
                  .filter(([studioFileKind]) => studioRevisionData.files[studioFileKind])
                  .map(([studioFileKind, displayLabelText]) => (
                    <button
                      disabled={isStudioBusy}
                      key={studioFileKind}
                      onClick={() => downloadRevisionFile(studioFileKind)}
                    >
                      {displayLabelText}
                    </button>
                  ))}
              </div>
              <p>
                베이크 GLB에는 기존 클립과 Studio.Body, Studio.Auto, Studio.Final이 함께 들어갑니다. 최종
                재생에는 Studio.Final을 선택하세요.
              </p>
              <details>
                <summary>입력 해시 · 변경 이력</summary>
                <pre>
                  {JSON.stringify(
                    {
                      job: studioRevisionData.job,
                      files: studioRevisionData.files,
                      request: studioRevisionData.request,
                      curves: studioRevisionData.curves,
                    },
                    null,
                    2,
                  )}
                </pre>
              </details>
            </GeneratorSectionCard>
          </>
        )}
        <details>
          <summary>오픈소스 및 참고 프로젝트</summary>
          <p>
            공동 편집 설계 참고 ·{' '}
            <a href="https://github.com/SensaraIO/codex-modeling-studio">SensaraIO Codex Modeling Studio</a>
          </p>
          <p>
            시간 보간 · <a href="https://github.com/peer2p/mesheditor">Mesh Editor</a> Apache-2.0　 /　 3D
            화면 · Three.js MIT
          </p>
        </details>
      </article>
    </main>
  );
}
