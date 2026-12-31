import React, { useEffect, useRef, useState } from 'react';
import { createStudioRenderer, studioCameraDirections } from './SceneRenderer.mjs';
import { downloadStudioBlob, studioStageNames as stages, studioStageLabels } from './studioClient.mjs';
import { ModelEditPanel, WeaponCurvePanel } from './StudioControls.jsx';
const compareModesList = {
  '자동 · 수정': [stages.auto, stages.final],
  '원본 · 리타기팅': [stages.source, stages.body],
  '4분할': [stages.source, stages.body, stages.auto, stages.final],
  최종: [stages.final],
  모델: [stages.model],
};
const modelOnlyMode = Object.keys(compareModesList).at(-1);
const firstCompareMode = Object.keys(compareModesList)[0];
const spriteExportRate = 6;
const spriteFrameHeight = 256;
async function captureStudioOutput(
  studioCanvasElement,
  studioSceneRenderer,
  studioRevisionData,
  viewDisplaySettings,
  shouldExportVideo,
  updateFrameProgress,
) {
  const { fps: sourceFrameRate, frames: motionFrameCount } = studioRevisionData.metrics;
  const downloadFilePrefix = studioRevisionData.project + '-r' + studioRevisionData.revision;
  if (shouldExportVideo) {
    const { encodeStudioVideo } = await import('./encodeStudioVideo.mjs');
    const encodedVideoBlob = await encodeStudioVideo(
      studioCanvasElement,
      studioSceneRenderer,
      studioRevisionData.metrics,
      viewDisplaySettings,
      updateFrameProgress,
    );
    downloadStudioBlob(downloadFilePrefix + '.webm', encodedVideoBlob);
    return;
  }
  const spriteColumnCount = 6,
    spriteFrameCount = Math.ceil((motionFrameCount * spriteExportRate) / sourceFrameRate),
    outputSheetCanvas = document.createElement('canvas');
  const spriteCellWidth = Math.round(
    (spriteFrameHeight * studioCanvasElement.width) / studioCanvasElement.height,
  );
  outputSheetCanvas.width = spriteCellWidth * spriteColumnCount;
  outputSheetCanvas.height = spriteFrameHeight * Math.ceil(spriteFrameCount / spriteColumnCount);
  if (
    outputSheetCanvas.width > 16384 ||
    outputSheetCanvas.height > 16384 ||
    outputSheetCanvas.width * outputSheetCanvas.height > 48000000
  )
    throw new Error('시트가 너무 큽니다. 짧은 클립이나 작은 화면을 사용하세요.');
  const sheetDrawingContext = outputSheetCanvas.getContext('2d');
  for (let currentItemIndex = 0; currentItemIndex < spriteFrameCount; currentItemIndex++) {
    const motionFrameIndex = Math.floor((currentItemIndex * sourceFrameRate) / spriteExportRate);
    studioSceneRenderer.showStudioFrame(motionFrameIndex, viewDisplaySettings);
    updateFrameProgress(motionFrameIndex + 1);
    sheetDrawingContext.drawImage(
      studioCanvasElement,
      (currentItemIndex % spriteColumnCount) * spriteCellWidth,
      Math.floor(currentItemIndex / spriteColumnCount) * spriteFrameHeight,
      spriteCellWidth,
      spriteFrameHeight,
    );
    await new Promise((resolveNextFrame) => requestAnimationFrame(resolveNextFrame));
  }
  const spriteImageBlob = await new Promise((resolveNextFrame) => outputSheetCanvas.toBlob(resolveNextFrame));
  if (!spriteImageBlob) throw new Error('시트 저장 실패');
  downloadStudioBlob(downloadFilePrefix + '-6fps.png', spriteImageBlob);
}
function StudioMetrics({ asset: studioRevisionData, frame: currentFrameNumber }) {
  const { metrics: motionReviewMetrics, tracks: motionTrackData } = studioRevisionData;
  const finalTrackData = motionTrackData.final,
    automaticTrackData = motionTrackData.auto,
    currentItemIndex = currentFrameNumber - 1;
  return (
    <div className="studio-metrics">
      <span>
        회전 · 원본 / 자동 / 수정
        <strong>
          {[
            motionTrackData.rawDegrees[currentItemIndex],
            automaticTrackData.degrees[currentItemIndex],
            finalTrackData.degrees[currentItemIndex],
          ]
            .map((currentNumericValue) => currentNumericValue.toFixed(1) + '°')
            .join(' / ')}
        </strong>
      </span>
      <span>
        오차 · 왼손 / 오른손
        <strong>
          {finalTrackData.gap[currentItemIndex]
            .map((currentNumericValue) => (currentNumericValue * 1000).toFixed(1))
            .join(' / ')}{' '}
          mm
        </strong>
      </span>
      <span>
        검끝 속도 · 도달 보정
        <strong>
          {finalTrackData.speed[currentItemIndex].toFixed(2)} m/s ·{' '}
          {(motionTrackData.reach[currentItemIndex] * 100).toFixed(1)} cm
        </strong>
      </span>
      <span>
        양손 1cm 이내 · 순서 역전
        <strong>
          {motionReviewMetrics.final.both} / {motionReviewMetrics.frames} F ·{' '}
          {motionReviewMetrics.final.flipped} F
        </strong>
      </span>
    </div>
  );
}
export default function StudioViewport({
  asset: studioRevisionData,
  save: saveStudioRevision,
  reportError: reportStudioError,
  disabled: isEditingDisabled,
  onExport: updateExportStatus,
}) {
  const [comparisonViewMode, setComparisonViewMode] = useState(
    studioRevisionData.tracks ? firstCompareMode : modelOnlyMode,
  );
  const selectedStageKeys = compareModesList[comparisonViewMode];
  const [viewDisplaySettings, setViewDisplaySettings] = useState({
    paths: true,
    rig: false,
  });
  const [currentFrameNumber, setCurrentFrameNumber] = useState(studioRevisionData.metrics?.uncertain[0] ?? 1);
  const [isPlaybackActive, setIsPlaybackActive] = useState(false),
    [playbackSpeedFactor, setPlaybackSpeedFactor] = useState(0.5);
  const [meshSelectionData, setMeshSelectionData] = useState({
    part: 0,
    center: studioRevisionData.structure.parts[0].center,
  });
  const [exportProgressFrame, setExportProgressFrame] = useState(0);
  const [isRendererReady, setIsRendererReady] = useState(false);
  const studioCanvasElement = useRef(),
    studioRenderSession = useRef(),
    savedCameraState = useRef();
  const isModelView = comparisonViewMode === modelOnlyMode;
  const displayedStudioAsset = isModelView
    ? {
        ...studioRevisionData,
        model: studioRevisionData.sourceModel,
        tracks: null,
      }
    : studioRevisionData;
  useEffect(() => {
    if (!studioRevisionData.structure.parts[meshSelectionData.part])
      setMeshSelectionData({
        part: 0,
        center: studioRevisionData.structure.parts[0].center,
      });
  }, [studioRevisionData]);
  useEffect(() => {
    let isSessionActive = true;
    setIsRendererReady(false);
    createStudioRenderer(
      studioCanvasElement.current,
      displayedStudioAsset,
      selectedStageKeys,
      (brushCenterPoint, meshPartIndex) =>
        setMeshSelectionData((previousMeshSelection) => ({
          center: brushCenterPoint,
          part: meshPartIndex < 0 ? previousMeshSelection.part : meshPartIndex,
        })),
    )
      .then((activeRenderSession) => {
        if (!isSessionActive) {
          activeRenderSession.dispose();
          return;
        }
        if (savedCameraState.current) activeRenderSession.setStudioCamera(...savedCameraState.current);
        else activeRenderSession.fitMotionCamera();
        studioRenderSession.current = activeRenderSession;
        setIsRendererReady(true);
      })
      .catch((renderFailureReason) => {
        if (isSessionActive) reportStudioError(renderFailureReason.message);
      });
    return () => {
      isSessionActive = false;
      if (studioRenderSession.current)
        savedCameraState.current = studioRenderSession.current.readStudioCamera();
      studioRenderSession.current?.dispose();
      studioRenderSession.current = null;
    };
  }, [studioRevisionData, comparisonViewMode]);
  useEffect(() => {
    if (isRendererReady)
      studioRenderSession.current?.showStudioFrame(currentFrameNumber - 1, viewDisplaySettings);
  }, [isRendererReady, currentFrameNumber, viewDisplaySettings]);
  useEffect(() => {
    if (!isPlaybackActive || !isRendererReady) return;
    let animationRequestId;
    const playbackStartTime = performance.now(),
      initialFrameIndex = currentFrameNumber - 1;
    function advanceAnimationFrame(animationTimeValue) {
      setCurrentFrameNumber(
        1 +
          ((initialFrameIndex +
            Math.floor(
              ((animationTimeValue - playbackStartTime) *
                studioRevisionData.metrics.fps *
                playbackSpeedFactor) /
                1000,
            )) %
            studioRevisionData.metrics.frames),
      );
      animationRequestId = requestAnimationFrame(advanceAnimationFrame);
    }
    animationRequestId = requestAnimationFrame(advanceAnimationFrame);
    return () => cancelAnimationFrame(animationRequestId);
  }, [isPlaybackActive, isRendererReady, playbackSpeedFactor]);
  const seekStudioFrame = (currentItemIndex) => {
    setIsPlaybackActive(false);
    setCurrentFrameNumber(currentItemIndex);
  };
  async function exportStudioFrames(shouldEncodeVideo) {
    setIsPlaybackActive(false);
    updateExportStatus(true);
    setExportProgressFrame(1);
    try {
      await captureStudioOutput(
        studioCanvasElement.current,
        studioRenderSession.current,
        studioRevisionData,
        viewDisplaySettings,
        shouldEncodeVideo,
        setExportProgressFrame,
      );
    } catch (renderFailureReason) {
      reportStudioError(renderFailureReason.message);
    } finally {
      studioRenderSession.current?.showStudioFrame(currentFrameNumber - 1, viewDisplaySettings);
      updateExportStatus(false);
      setExportProgressFrame(0);
    }
  }
  return (
    <fieldset
      className="studio-working"
      style={
        exportProgressFrame
          ? {
              pointerEvents: 'none',
            }
          : undefined
      }
      disabled={!!exportProgressFrame}
    >
      <div className="studio-row">
        {studioRevisionData.tracks && (
          <select
            aria-label="비교 방식"
            value={comparisonViewMode}
            onChange={(inputChangeEvent) => {
              setIsPlaybackActive(false);
              setComparisonViewMode(inputChangeEvent.target.value);
            }}
          >
            {Object.keys(compareModesList).map((currentEntryKey) => (
              <option key={currentEntryKey}>{currentEntryKey}</option>
            ))}
          </select>
        )}
        {Object.keys(studioCameraDirections).map((displayLabelText) => (
          <button
            key={displayLabelText}
            onClick={() =>
              studioRenderSession.current?.setStudioCamera(studioCameraDirections[displayLabelText])
            }
          >
            {displayLabelText}
          </button>
        ))}
        {!isModelView && (
          <button onClick={() => studioRenderSession.current?.fitMotionCamera()}>동작 맞춤</button>
        )}
        {!isModelView && (
          <button onClick={() => studioRenderSession.current?.focusStudioHands(currentFrameNumber - 1)}>
            양손 확대
          </button>
        )}
        <label>
          <input
            type="checkbox"
            checked={viewDisplaySettings.rig}
            onChange={(inputChangeEvent) =>
              setViewDisplaySettings({
                ...viewDisplaySettings,
                rig: inputChangeEvent.target.checked,
              })
            }
          />{' '}
          골격
        </label>
        {!isModelView && (
          <label>
            <input
              type="checkbox"
              checked={viewDisplaySettings.paths}
              onChange={(inputChangeEvent) =>
                setViewDisplaySettings({
                  ...viewDisplaySettings,
                  paths: inputChangeEvent.target.checked,
                })
              }
            />{' '}
            궤적
          </label>
        )}
      </div>
      <div className="studio-grid">
        <div className="studio-player">
          <div className="studio-view" data-panels={selectedStageKeys.length}>
            <canvas key={comparisonViewMode} ref={studioCanvasElement} aria-label="모델과 무기 궤적" />
            {selectedStageKeys.map((motionStageRecord, currentItemIndex) => (
              <span
                key={motionStageRecord}
                style={{
                  left: currentItemIndex % 2 ? '51%' : '1%',
                  top: currentItemIndex > 1 ? '52%' : '2%',
                }}
              >
                {studioStageLabels[motionStageRecord]}
              </span>
            ))}
            {!isRendererReady && <span>장면 준비 중…</span>}
          </div>
          {!isModelView && (
            <>
              <div className="studio-graph" aria-label="프레임별 검 회전량">
                {studioRevisionData.tracks.final.degrees.map((currentNumericValue, currentItemIndex) => (
                  <button
                    key={currentItemIndex}
                    tabIndex={-1}
                    title={String(currentItemIndex + 1) + 'F · ' + currentNumericValue.toFixed(1) + '°'}
                    onClick={() => seekStudioFrame(currentItemIndex + 1)}
                    aria-label={currentItemIndex + 1 + 'F'}
                    className={
                      studioRevisionData.metrics.uncertain.includes(currentItemIndex + 1) ? 'uncertain' : ''
                    }
                    aria-current={currentItemIndex + 1 === currentFrameNumber}
                    style={{
                      height: Math.max(6, Math.min(100, currentNumericValue * 2)) + '%',
                    }}
                  />
                ))}
              </div>
              <input
                className="studio-seek"
                aria-label="프레임"
                type="range"
                min={1}
                max={studioRevisionData.metrics.frames}
                value={currentFrameNumber}
                onChange={(inputChangeEvent) => seekStudioFrame(+inputChangeEvent.target.value)}
              />
              <div className="studio-row">
                <button onClick={() => setIsPlaybackActive(!isPlaybackActive)} disabled={!isRendererReady}>
                  {isPlaybackActive ? '일시정지' : '재생'}
                </button>
                <button onClick={() => seekStudioFrame(Math.max(1, currentFrameNumber - 1))}>이전</button>
                <button
                  onClick={() =>
                    seekStudioFrame(Math.min(studioRevisionData.metrics.frames, currentFrameNumber + 1))
                  }
                >
                  다음
                </button>
                <output>
                  {currentFrameNumber} / {studioRevisionData.metrics.frames} F ·{' '}
                  {((currentFrameNumber - 1) / studioRevisionData.metrics.fps).toFixed(2)}초
                </output>
                <select
                  aria-label="재생 속도"
                  value={playbackSpeedFactor}
                  onChange={(inputChangeEvent) => setPlaybackSpeedFactor(+inputChangeEvent.target.value)}
                >
                  {[0.25, 0.5, 1].map((playbackSpeedValue) => (
                    <option key={playbackSpeedValue} value={playbackSpeedValue}>
                      {playbackSpeedValue}배
                    </option>
                  ))}
                </select>
                <button
                  onClick={() =>
                    seekStudioFrame(
                      studioRevisionData.metrics.uncertain.find(
                        (currentItemIndex) => currentItemIndex > currentFrameNumber,
                      ) ??
                        studioRevisionData.metrics.uncertain[0] ??
                        1,
                    )
                  }
                >
                  다음 주의 구간
                </button>
              </div>
              <StudioMetrics asset={studioRevisionData} frame={currentFrameNumber} />
              <div className="studio-row">
                {[
                  [studioRevisionData.metrics.collisionFrames, '검날 교차'],
                  [studioRevisionData.metrics.slipFrames, '발 미끄러짐 의심'],
                  [studioRevisionData.metrics.wristFrames, '손목 주의'],
                ].map(
                  ([warningFrameList, displayLabelText]) =>
                    warningFrameList && (
                      <button
                        key={displayLabelText}
                        disabled={!warningFrameList.length}
                        onClick={() =>
                          seekStudioFrame(
                            warningFrameList.find(
                              (currentItemIndex) => currentItemIndex > currentFrameNumber,
                            ) ?? warningFrameList[0],
                          )
                        }
                      >
                        {displayLabelText} {warningFrameList.length}F{' '}
                        {warningFrameList.includes(currentFrameNumber) ? '· 현재' : ''}
                      </button>
                    ),
                )}
              </div>
              <p>주황 막대는 원본 손목선이 불안정한 프레임입니다. 파란 선은 손목으로 추정한 방향입니다.</p>
              <div className="studio-row">
                <button disabled={!isRendererReady} onClick={() => exportStudioFrames(true)}>
                  현재 화면 WebM 녹화
                </button>
                <button disabled={!isRendererReady} onClick={() => exportStudioFrames(false)}>
                  검수 시트 PNG · 6fps
                </button>
                {exportProgressFrame > 0 && (
                  <span>
                    {exportProgressFrame} / {studioRevisionData.metrics.frames} F
                  </span>
                )}
              </div>
            </>
          )}
        </div>
        <fieldset disabled={isEditingDisabled}>
          {isModelView ? (
            <ModelEditPanel
              key={studioRevisionData.revision}
              structure={studioRevisionData.structure}
              selection={meshSelectionData}
              onSelection={setMeshSelectionData}
              save={saveStudioRevision}
            />
          ) : (
            <WeaponCurvePanel
              key={studioRevisionData.revision}
              asset={studioRevisionData}
              frame={currentFrameNumber}
              save={saveStudioRevision}
            />
          )}
        </fieldset>
      </div>
    </fieldset>
  );
}
