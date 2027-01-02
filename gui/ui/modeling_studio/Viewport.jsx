import { ReviewCompare } from './ReviewCompare.jsx';
import { ProfileLayer, ProfileTools } from './SideProfile.jsx';
import { guideViews, guideKey, rearKey, profileDefaults, readProfileLink } from './SideProfile.mjs';
import { fullSection, sectionChoices, sectionEyes, sectionLimit } from './SectionReview.mjs';
import { inspectionViews, rotateInspectionCamera } from './InspectionCamera.mjs';
import { guideDefaults, guideSettings, guideMode, surfaceGuides } from './SurfaceGuides.mjs';
import { hasGazeBones, jawBone } from './GazeAnchor.mjs';
import { GazePanel } from './GazePanel.jsx';
import { studioReviewShaders } from './ReviewShaders.mjs';
import { portraitPartForName, portraitParts, portraitModes, portraitLabels, portraitDirections } from './PortraitReview.mjs';
import { studioCommandNames as commands, studioWorkspaceStages as workspace } from './studioClient.mjs';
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
const halfViewPercent = 50;
const panelNames = Object.freeze({
  meshes: 'meshes',
  nodes: 'nodes',
  revisions: 'revisions',
  gaze: 'gaze',
});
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
  focusedReview,
  preferences,
  asset: studioRevisionData,
  save: saveStudioRevision,
  reportError: reportStudioError,
  disabled: isEditingDisabled,
  onExport: updateExportStatus,
  activeWorkspaceStage,
  openRevisionNumber,
}) {
  // 프로젝트를 바꿀 때 표시 설정만 복원한다. 선택, 시선, 제어점과 편집 초안은 새로 시작한다.
  const [initial] = useState(() => preferences?.current ?? {});
  const [openPanels, setOpenPanels] = useState(initial.openPanels ?? {
    [workspace.rig]: { [panelNames.nodes]: true },
  });

  // 프로젝트가 바뀌어도 같은 제작 단계에서 펼친 목록은 유지한다.
  function panelProps(name) {
    return {
      open: !!openPanels[activeWorkspaceStage]?.[name],
      onToggle(event) {
        const open = event.currentTarget.open;
        setOpenPanels((previous) => {
          const panels = previous[activeWorkspaceStage];
          if (!!panels?.[name] === open) return previous;
          return { ...previous, [activeWorkspaceStage]: { ...panels, [name]: open } };
        });
      },
    };
  }

  const [editTools, setEditTools] = useState(initial.editTools ?? {});
  const [comparisonModes, setComparisonModes] = useState(
    initial.comparisonModes ?? {
      [workspace.motion]: firstCompareMode,
    },
  );
  const selectedComparisonMode = comparisonModes[activeWorkspaceStage] ?? modelOnlyMode;
  const [draftWeaponPose, setDraftWeaponPose] = useState(null);
  const [selectedRigNode, setSelectedRigNode] = useState(0);
  const activeRigNode = studioRevisionData.structure.nodes[selectedRigNode] ? selectedRigNode : 0;
  const showModelEditor = [workspace.model, workspace.rig].includes(activeWorkspaceStage);
  const comparisonViewMode =
    showModelEditor || !studioRevisionData.tracks ? modelOnlyMode : selectedComparisonMode;
  const editedFrameNumbers = [
    ...new Set(
      studioRevisionData.curves.flatMap((curveEditRecord) =>
        (curveEditRecord.keys ?? []).map((editedKeyRecord) => editedKeyRecord.frame),
      ),
    ),
  ].sort((firstFrameNumber, secondFrameNumber) => firstFrameNumber - secondFrameNumber);
  const selectedStageKeys = compareModesList[comparisonViewMode];
  const portraitMeshPart = studioRevisionData.structure.parts.find((meshPartRecord) =>
    portraitParts.face.names.includes(meshPartRecord.name),
  );
  const [section, setSection] = useState(fullSection);
  const [showCharacterMesh, setShowCharacterMesh] = useState(initial.showCharacterMesh ?? false);
  const [viewDisplaySettings, setViewDisplaySettings] = useState({
    shaderMode: initial.shaderMode ?? 0,
    guideValues: { ...guideDefaults, ...initial.guideValues },
    portraitDisplay: {},
    paths: initial.paths ?? true,
    rig: initial.stage === activeWorkspaceStage ? initial.rig : activeWorkspaceStage === workspace.rig,
  });
  const previousStage = useRef(activeWorkspaceStage);
  useEffect(() => {
    if (previousStage.current === activeWorkspaceStage) return;
    previousStage.current = activeWorkspaceStage;
    setIsPlaybackActive(false);
    setViewDisplaySettings((previousDisplaySettings) => ({
      ...previousDisplaySettings,
      handles: false,
      rig: activeWorkspaceStage === workspace.rig,
    }));
  }, [activeWorkspaceStage]);
  const [currentFrameNumber, setCurrentFrameNumber] = useState(studioRevisionData.metrics?.uncertain[0] ?? 1);
  const [isPlaybackActive, setIsPlaybackActive] = useState(false),
    [playbackSpeedFactor, setPlaybackSpeedFactor] = useState(initial.playbackSpeedFactor ?? 0.5);
  const [meshSelectionData, setMeshSelectionData] = useState({
    part: 0,
    center: studioRevisionData.structure.parts[0].center,
  });
  const [exportProgressFrame, setExportProgressFrame] = useState(0);
  const [headCenter, setHeadCenter] = useState(null);
  const [readyScene, setReadyScene] = useState(null);
  const isRendererReady = readyScene?.asset === studioRevisionData && readyScene.mode === comparisonViewMode;
  const studioCanvasElement = useRef(),
    studioRenderSession = useRef(),
    savedCameraState = useRef();
  useEffect(() => {
    setSection(fullSection);
    setViewDisplaySettings((previous) => ({ ...previous, gazeAnchor: undefined }));
  }, [studioRevisionData.project, studioRevisionData.revision, studioRevisionData.reviewId]);
  const isModelView = comparisonViewMode === modelOnlyMode;
  const profileLayer = useRef(null);
  const [tool, setTool] = useState('camera');
  const [direction, setDirection] = useState('');
  const [reference, setReference] = useState(null);
  const [position, setPosition] = useState(50);
  const [showMissing, setShowMissing] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [profileSettings, setProfileSettings] = useState(profileDefaults);
  const hasProfile = isModelView && studioRevisionData.sheetRegistration?.verified && !!studioRevisionData.registeredSheets;
  useEffect(() => {
    setProfileOpen(false);
    setProfileSettings(profileDefaults);
  }, [studioRevisionData, comparisonViewMode]);
  const editingWeaponMotion = activeWorkspaceStage === workspace.motion && !isModelView;
  const skeletonOnly = editingWeaponMotion && !showCharacterMesh;
  const activeGuide = !skeletonOnly && surfaceGuides[viewDisplaySettings.shaderMode];
  const [compareLighting, setCompareLighting] = useState(initial.compareLighting ?? false);
  const [splitPosition, setSplitPosition] = useState(initial.splitPosition ?? halfViewPercent);
  const { shaderMode, guideValues, paths, rig } = viewDisplaySettings;
  useEffect(() => {
    if (preferences)
      preferences.current = {
        stage: activeWorkspaceStage,
        rig,
        editTools,
        openPanels,
        comparisonModes,
        shaderMode,
        guideValues,
        paths,
        showCharacterMesh,
        playbackSpeedFactor,
        compareLighting,
        splitPosition,
      };
  }, [
    preferences,
    activeWorkspaceStage,
    rig,
    editTools,
    openPanels,
    comparisonModes,
    shaderMode,
    guideValues,
    paths,
    showCharacterMesh,
    playbackSpeedFactor,
    compareLighting,
    splitPosition,
  ]);
  const [inspectPoint, setInspectPoint] = useState(false);
  const inspectingSurface = Boolean(isModelView && activeGuide);
  const comparing = focusedReview && isModelView && tool === 'compare' &&
    reference && reference.reviewId !== studioRevisionData.reviewId;
  const dividerPercent = !comparing && inspectingSurface && compareLighting ? splitPosition : 0;
  useEffect(() => {
    if (!inspectingSurface) setInspectPoint(false);
  }, [inspectingSurface]);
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
    let stopWatching;
    let isSessionActive = true;
    setReadyScene(null);
    createStudioRenderer(
      studioCanvasElement.current,
      displayedStudioAsset,
      selectedStageKeys,
      (brushCenterPoint, meshPartIndex) =>
        setMeshSelectionData((previousMeshSelection) => ({
          center: brushCenterPoint,
          part: meshPartIndex < 0 ? previousMeshSelection.part : meshPartIndex,
        })),
      setDraftWeaponPose,
      profileLayer.current,
    )
      .then((activeRenderSession) => {
        if (!isSessionActive) {
          activeRenderSession.dispose();
          return;
        }
        const linkedProfile = hasProfile && readProfileLink(window.location.search, studioRevisionData.reviewId);
        if (linkedProfile) {
          setTool('profile');
          setProfileSettings(linkedProfile);
          setProfileOpen(true);
          activeRenderSession.focusProfile(true, linkedProfile.rear);
        } else if (savedCameraState.current) activeRenderSession.setStudioCamera(...savedCameraState.current);
        else if (studioRevisionData.reviewId && portraitMeshPart?.center)
          activeRenderSession.focusStudioHead(portraitMeshPart.center);
        else activeRenderSession.fitMotionCamera();
        // 기존 분리형 두상은 전용 중심을 유지하고 통합 모델은 버튼을 누를 때만 확대한다.
        setHeadCenter(isModelView ? (portraitMeshPart?.center ?? activeRenderSession.readSkinnedHeadCenter()) : null);
        studioRenderSession.current = activeRenderSession;
        if (studioRevisionData.reviewId) stopWatching = activeRenderSession.watchCamera(() => {
          const [axis] = activeRenderSession.readStudioCamera();
          const yaw = activeRenderSession.profileYaw();
          setProfileSettings(current => {
            const key = guideKey(current);
            if (guideViews[key].angle != null || current.angles?.[key] === yaw) return current;
            return { ...current, angles: { ...current.angles, [key]: yaw } };
          });
          const match = Object.entries(studioCameraDirections).find(([, vector]) =>
            vector.reduce((sum, value, i) => sum + value * axis[i], 0) >
              Math.hypot(...axis) * Math.hypot(...vector) * 0.99999);
          setDirection(match?.[0] ?? '자유 시점');
        });
        setReadyScene({ asset: studioRevisionData, mode: comparisonViewMode, session: activeRenderSession });
      })
      .catch((renderFailureReason) => {
        if (isSessionActive) reportStudioError(renderFailureReason.message);
      });
    return () => {
      isSessionActive = false;
      stopWatching?.();
      if (studioRenderSession.current)
        savedCameraState.current = studioRenderSession.current.readStudioCamera();
      studioRenderSession.current?.dispose();
      studioRenderSession.current = null;
    };
  }, [studioRevisionData, comparisonViewMode]);
  useEffect(() => {
    if (isRendererReady)
      studioRenderSession.current?.showStudioFrame(currentFrameNumber - 1, {
        ...viewDisplaySettings,
        section: isModelView ? section : fullSection,
        skeletonOnly,
        dividerPercent,
        inspectPoint: inspectingSurface && inspectPoint,
        handles: viewDisplaySettings.handles && !isPlaybackActive && !isEditingDisabled,
      });
  }, [
    isRendererReady,
    isModelView,
    section,
    currentFrameNumber,
    skeletonOnly,
    dividerPercent,
    inspectPoint,
    inspectingSurface,
    viewDisplaySettings,
    isPlaybackActive,
    isEditingDisabled,
  ]);
  useEffect(() => {
    if (!isPlaybackActive || !isRendererReady || isModelView) return;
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
  }, [isPlaybackActive, isRendererReady, playbackSpeedFactor, isModelView]);
  useEffect(() => {
    setDraftWeaponPose(null);
  }, [currentFrameNumber, studioRevisionData, comparisonViewMode, viewDisplaySettings]);
  const seekStudioFrame = (currentItemIndex) => {
    setIsPlaybackActive(false);
    setCurrentFrameNumber(currentItemIndex);
  };
  async function exportStudioFrames(shouldEncodeVideo) {
    setIsPlaybackActive(false);
    updateExportStatus(true);
    setDraftWeaponPose(null);
    setExportProgressFrame(1);
    try {
      await captureStudioOutput(
        studioCanvasElement.current,
        studioRenderSession.current,
        studioRevisionData,
        { ...viewDisplaySettings, shaderMode: 0, handles: false },
        shouldEncodeVideo,
        setExportProgressFrame,
      );
    } catch (renderFailureReason) {
      reportStudioError(renderFailureReason.message);
    } finally {
      studioRenderSession.current?.showStudioFrame(currentFrameNumber - 1, {
        ...viewDisplaySettings,
        section: isModelView ? section : fullSection,
        skeletonOnly,
        dividerPercent,
        inspectPoint: inspectingSurface && inspectPoint,
      });
      updateExportStatus(false);
      setExportProgressFrame(0);
    }
  }
  const canFocusHead = isModelView && isRendererReady && !!headCenter;
  const jawRig = isModelView && studioRevisionData.jawRig;
  const canAdjustGaze = isModelView && hasGazeBones(studioRevisionData.structure.nodes);
  const canEditHandles = selectedStageKeys.includes(stages.final) && !isEditingDisabled;
  const motionHint = !studioRevisionData.tracks
    ? 'AnimationGPT 이력을 연결하면 궤적을 비교할 수 있습니다.'
    : isModelView
      ? '비교 방식에서 모션을 선택하세요.'
      : '';
  function chooseGuide(key, reset = false, degrees) {
    const session = studioRenderSession.current;
    if (!session || !key) {
      setProfileOpen(false);
      return;
    }
    const view = guideViews[key];
    const angles = { ...profileSettings.angles };
    const previous = guideKey(profileSettings);
    if (profileOpen && guideViews[previous].angle == null) angles[previous] = session.profileYaw();
    const estimate = studioRevisionData.guideAngles?.estimates?.[key];
    const angle = view.angle ?? degrees ?? (reset ? undefined : angles[key]) ?? estimate?.angle ?? session.profileYaw();
    if (view.angle == null) angles[key] = angle;
    const defaults = { ...profileDefaults, body: view.head ? 0 : 48 };
    const base = !reset && key === previous ? profileSettings : defaults;
    setProfileSettings({ ...base, angles, view: key, rear: key === rearKey });
    setProfileOpen(true);
    session.focusProfile(!!view.head, key === rearKey, angle, view.angle == null);
  }
  const profileButtons = <>
    {hasProfile ?
      <label>원화 가이드
        <select disabled={!isRendererReady} value={profileOpen ? guideKey(profileSettings) : ''}
          onChange={event => chooseGuide(event.target.value)}>
          <option value="">끄기</option>
          {Object.entries(guideViews).map(([key, view]) => <option key={key} value={key}>{view.label}</option>)}
        </select>
      </label>
    : isModelView && studioRevisionData.sideHeadSheet &&
      <small>{studioRevisionData.sheetRegistration?.reason ?? '보정 시트 검증 정보 없음'}</small>}
  </>;
  return (
    <fieldset
      className="studio-working"
      data-tool={focusedReview ? tool : undefined}
      style={
        exportProgressFrame
          ? {
              pointerEvents: 'none',
            }
          : undefined
      }
      disabled={!!exportProgressFrame}
    >
      {focusedReview && (
        <div className="studio-row review-tools" role="group" aria-label="검수 도구">
          {Object.entries({camera:'시점·조명', profile:'원화 비교', face:'두상·얼굴', structure:'구조',
            section:'단면', motion:'모션', compare:'A/B 비교'}).map(([key, label]) =>
            <button key={key} aria-pressed={tool === key} onClick={() => setTool(key)}>{label}</button>)}
        </div>
      )}
      {focusedReview && tool === 'compare' && (
        <section className="studio-row review-comparison">
          <strong>A · {reference?.reviewId ?? '미지정'}　 B · {studioRevisionData.reviewId}</strong>
          <button onClick={() => {setReference(studioRevisionData); setPosition(50);}}>현재 검수본을 A로 고정</button>
          {reference && <button onClick={() => setReference(null)}>고정 해제</button>}
          {comparing ? <>
            <button onClick={() => setPosition(100)}>A만</button>
            <button onClick={() => setPosition(50)}>반씩</button>
            <button onClick={() => setPosition(0)}>B만</button>
            <label>A 영역 <input type="range" value={position}
              onChange={event => setPosition(event.target.valueAsNumber)} />{position}%</label>
            <small>시점과 배율은 함께 움직입니다. 표정과 측정값은 B 기준입니다.</small>
          </> : <small>A를 고정한 뒤 상단에서 다른 작업 검수본을 선택하세요.</small>}
        </section>
      )}
      <div className="studio-row review-camera">
        {focusedReview && <strong>현재 방향 · {isRendererReady ? direction : "준비 중"}</strong>}
        <label>
          검수 셰이더{' '}
          <select
            disabled={skeletonOnly}
            aria-label="검수 셰이더"
            value={viewDisplaySettings.shaderMode}
            onChange={(inputChangeEvent) =>
              setViewDisplaySettings({
                ...viewDisplaySettings,
                shaderMode: Number(inputChangeEvent.target.value),
              })
            }
          >
            {studioReviewShaders.map((shaderDisplayLabel, shaderModeIndex) => (
              <option key={shaderDisplayLabel} value={shaderModeIndex}>
                {shaderDisplayLabel}
              </option>
            ))}
          </select>
        </label>
        {!focusedReview && profileButtons}
        {Object.keys(studioCameraDirections).map((displayLabelText) => (
          <button
            key={displayLabelText}
            aria-pressed={focusedReview ? direction === displayLabelText : undefined}
            onClick={() =>
              studioRenderSession.current?.setStudioCamera(studioCameraDirections[displayLabelText])
            }
          >
            {displayLabelText}
          </button>
        ))}
        <select
          aria-label="검수 방향 추가 선택"
          title="현재 확대 중심과 배율을 유지하고 방향만 바꿉니다"
          value=""
          onChange={(event) => {
            const index = event.target.selectedIndex - 1;
            const view = inspectionViews.flatMap((group) => group.directions)[index];
            rotateInspectionCamera(studioRenderSession.current, view?.axis);
          }}
        >
          <option value="" disabled>방향 더보기</option>
          {inspectionViews.map(({ label, directions }) => (
            <optgroup key={label} label={label}>
              {directions.map(({ name }) => (
                <option key={name} value={JSON.stringify([label, name])}>{name}</option>
              ))}
            </optgroup>
          ))}
        </select>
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
      </div>
      {!showModelEditor && (
        <div className="studio-row review-motion">
          <select
            disabled={!studioRevisionData.tracks}
            aria-label="비교 방식"
            value={comparisonViewMode}
            onChange={(inputChangeEvent) => {
              setIsPlaybackActive(false);
              setComparisonModes({
                ...comparisonModes,
                [activeWorkspaceStage]: inputChangeEvent.target.value,
              });
            }}
          >
            {Object.keys(compareModesList).map((currentEntryKey) => (
              <option key={currentEntryKey}>{currentEntryKey}</option>
            ))}
          </select>
          {activeWorkspaceStage === workspace.motion && (
            <label>
              <input
                type="checkbox"
                disabled={!editingWeaponMotion}
                checked={!editingWeaponMotion || showCharacterMesh}
                onChange={(inputChangeEvent) => setShowCharacterMesh(inputChangeEvent.target.checked)}
              />{' '}
              캐릭터 메시
            </label>
          )}
          <button disabled={isModelView} onClick={() => studioRenderSession.current?.fitMotionCamera()}>
            동작 맞춤
          </button>
          <button
            disabled={isModelView}
            onClick={() => studioRenderSession.current?.focusStudioHands(currentFrameNumber - 1)}
          >
            양손 확대
          </button>
          <label>
            <input
              type="checkbox"
              disabled={isModelView}
              checked={!isModelView && viewDisplaySettings.paths}
              onChange={(inputChangeEvent) =>
                setViewDisplaySettings({
                  ...viewDisplaySettings,
                  paths: inputChangeEvent.target.checked,
                })
              }
            />{' '}
            궤적
          </label>
          {activeWorkspaceStage === workspace.motion && (
            <label>
              <input
                type="checkbox"
                disabled={!canEditHandles}
                checked={canEditHandles && !!viewDisplaySettings.handles}
                onChange={(inputChangeEvent) => {
                  setIsPlaybackActive(false);
                  setViewDisplaySettings({
                    ...viewDisplaySettings,
                    handles: inputChangeEvent.target.checked,
                  });
                }}
              />
              3D 제어점
            </label>
          )}
          <small className="studio-motion-hint">
            {motionHint ||
              (skeletonOnly ? '캐릭터 메시를 켜면 셰이더를 사용할 수 있습니다.' : '동작 비교 중')}
          </small>
        </div>
      )}
      <fieldset className="studio-row studio-section-tools" disabled={!isModelView}>
        <legend>대칭 단면{!isModelView && ' · 모델 보기 전용'}</legend>
        {sectionChoices.map(([side, label]) => (
          <button key={side} type="button" aria-pressed={(isModelView ? section.side : fullSection.side) === side}
            onClick={() => setSection(side ? { ...section, side } : fullSection)}>
            {label}
          </button>
        ))}
        <button type="button" disabled={!section.side}
          onClick={() => studioRenderSession.current?.faceSection(section.side)}>안쪽 보기</button>
        {sectionEyes(studioRevisionData.structure.parts).map(({ name, side, mm, center }) => (
          <button type="button" key={name} onClick={() => {
            setSection({ side, mm });
            studioRenderSession.current?.faceSection(side, center);
          }}>{side > 0 ? '+X' : '−X'} 안구 단면</button>
        ))}
        {!!section.side && isModelView && (
          <>
            <label>절단 위치
              <input type="range" min={-sectionLimit} max={sectionLimit} step={0.1}
                value={section.mm} onChange={(event) => setSection({ ...section, mm: event.target.valueAsNumber })} />
              <output>{section.mm.toFixed(1)} mm</output>
            </label>
            <button type="button" onClick={() => setSection({ ...section, mm: 0 })}>중심선</button>
            <small>표시 전용 · 주황은 피부 등 뒷면, 파랑은 안구 뒷면 · 더블클릭으로 확대</small>
          </>
        )}
      </fieldset>
      <div className="studio-row studio-portrait-tools">
        <button
          disabled={!canFocusHead}
          onClick={() => studioRenderSession.current?.focusStudioHead(headCenter)}
        >
          두상 확대
        </button>
        {Object.entries(portraitDirections).map(([label, direction]) => (
          <button
            disabled={!canFocusHead}
            key={label}
            onClick={() => studioRenderSession.current?.focusStudioFace(headCenter, direction)}
          >
            {label}
          </button>
        ))}
        {focusedReview && Object.keys(portraitParts).some(key => !isModelView ||
          !studioRevisionData.structure.parts.some(({name}) => portraitPartForName(name) === key)) &&
          <button aria-expanded={showMissing} onClick={() => setShowMissing(!showMissing)}>
            미사용 부위 {showMissing ? '접기' : '보기'}
          </button>}
        {Object.entries(portraitParts).map(([key, part]) => {
          const available =
            isModelView &&
            studioRevisionData.structure.parts.some(({ name }) => portraitPartForName(name) === key);
          return (
            <label key={key} hidden={focusedReview && !available && !showMissing}>
              {part.label}{' '}
              <select
                disabled={!available}
                value={available ? (viewDisplaySettings.portraitDisplay[key] ?? portraitModes.color) : ''}
                onChange={(event) => {
                  const mode = event.target.value;
                  setViewDisplaySettings((previous) => ({
                    ...previous,
                    portraitDisplay: { ...previous.portraitDisplay, [key]: mode },
                  }));
                }}
              >
                {!available && <option value="">{isModelView ? '메시 없음' : '모델 전용'}</option>}
                {Object.values(portraitModes).map((mode) => (
                  <option key={mode} value={mode}>
                    {portraitLabels[mode]}
                  </option>
                ))}
              </select>
            </label>
          );
        })}
      </div>
      <details className="studio-gaze-tools" {...panelProps(panelNames.gaze)}>
        <summary>
          시선과 표정 · {canAdjustGaze ? '시선 조절' : jawRig ? '턱 회전' : isModelView ? '좌우 안구 본 필요' : '모델 보기 전용'}
        </summary>
        {canAdjustGaze ? (
          <GazePanel
            hasJaw={studioRevisionData.structure.nodes.some((node) => node.name === jawBone)}
            morphNames={studioRevisionData.structure.morphNames}
            anchor={viewDisplaySettings.gazeAnchor}
            showMarkers={!!viewDisplaySettings.eyeMarkers}
            onMarkersChange={(eyeMarkers) =>
              setViewDisplaySettings((previous) => ({ ...previous, eyeMarkers }))
            }
            onChange={(gazeAnchor) => setViewDisplaySettings((previous) => ({ ...previous, gazeAnchor }))}
          />
        ) : jawRig ? (
          <div className="studio-row">
            <label>턱 회전
              <input type="range" min={0} max={jawRig.maxDegrees} step={1}
                value={viewDisplaySettings.gazeAnchor?.jawOpen ?? 0}
                onChange={event => {
                  const jawOpen = event.target.valueAsNumber;
                  setViewDisplaySettings(previous => ({ ...previous, gazeAnchor: { jawOpen } }));
                }} />
              {viewDisplaySettings.gazeAnchor?.jawOpen ?? 0}°
            </label>
            <button onClick={() => setViewDisplaySettings(previous => ({ ...previous, gazeAnchor: undefined }))}>중립 복귀</button>
            <small>닫힌 입의 하악 변형 확인용 · 측정값은 중립 기준</small>
          </div>
        ) : (
          <p>모델 보기에서 좌우 안구 본이 연결된 모델의 시선을 조절할 수 있습니다.</p>
        )}
      </details>
      {(focusedReview || (hasProfile && profileOpen)) && <div className="review-profile">
        {focusedReview && <div className="studio-row">
          {profileButtons}
          {!hasProfile && focusedReview && <small>원화가 연결된 검수본을 선택하세요.</small>}
        </div>}
      {hasProfile && profileOpen && (
        <ProfileTools depthAvailable={!!studioRevisionData.sheetRegistration?.depthPreview} estimate={studioRevisionData.guideAngles?.estimates?.[guideKey(profileSettings)]} settings={profileSettings} update={setProfileSettings}
          choose={chooseGuide} />
      )}
      </div>}
      <div className="studio-grid">
        <aside className="studio-browser">
          <details {...panelProps(panelNames.meshes)}>
            <summary>메시 · {studioRevisionData.structure.parts.length}</summary>
            {studioRevisionData.structure.parts.map((meshPartRecord, meshPartIndex) => (
              <button
                key={meshPartIndex}
                aria-pressed={meshPartIndex === meshSelectionData.part}
                onClick={() => setMeshSelectionData({ part: meshPartIndex, center: meshPartRecord.center })}
              >
                {meshPartRecord.name} <small>{meshPartRecord.triangles.toLocaleString()} △</small>
              </button>
            ))}
          </details>
          <details key={activeWorkspaceStage} {...panelProps(panelNames.nodes)}>
            <summary>노드 계층 · {studioRevisionData.structure.nodes.length}</summary>
            {studioRevisionData.structure.nodes.map((rigNodeRecord, rigNodeIndex) => {
              let parentNodeIndex = rigNodeRecord.parent,
                nodeTreeDepth = 0;
              while (parentNodeIndex != null) {
                nodeTreeDepth++;
                parentNodeIndex = studioRevisionData.structure.nodes[parentNodeIndex].parent;
              }
              return (
                <button
                  key={rigNodeIndex}
                  aria-pressed={selectedRigNode === rigNodeIndex}
                  style={{ paddingInlineStart: 0.5 + Math.min(nodeTreeDepth, 6) * 0.48 + 'rem' }}
                  onClick={() => setSelectedRigNode(rigNodeIndex)}
                >
                  {nodeTreeDepth ? '└ ' : ''}
                  {rigNodeRecord.name || rigNodeIndex}
                </button>
              );
            })}
          </details>
          <details {...panelProps(panelNames.revisions)}>
            <summary>리비전</summary>
            <div className="studio-row">
              {[...studioRevisionData.revisions].reverse().map((revisionNumberValue) => (
                <button
                  key={revisionNumberValue}
                  aria-pressed={revisionNumberValue === studioRevisionData.revision}
                  onClick={() => openRevisionNumber(revisionNumberValue)}
                >
                  r{revisionNumberValue}
                </button>
              ))}
            </div>
          </details>
        </aside>
        <div className="studio-player">
          <div className="studio-view" data-panels={selectedStageKeys.length}>
            <canvas key={comparisonViewMode} ref={studioCanvasElement} aria-label="모델과 무기 궤적" />
            {hasProfile && <ProfileLayer layer={profileLayer} review={studioRevisionData}
              settings={profileSettings} visible={profileOpen && !comparing} />}
            {comparing && isRendererReady &&
              <ReviewCompare reference={reference} current={studioRevisionData.reviewId}
                session={readyScene.session} stages={selectedStageKeys}
                settings={viewDisplaySettings} section={section} position={position} />}
            {!comparing && inspectingSurface && compareLighting && (
              <>
                <div className="studio-divider" aria-hidden="true" style={{ left: splitPosition + '%' }} />
                <span style={{ bottom: '2%', left: '2%' }}>기존 조명</span>
                <span style={{ bottom: '2%', right: '2%' }}>{activeGuide.label}</span>
              </>
            )}
            {!comparing && selectedStageKeys.map((motionStageRecord, currentItemIndex) => (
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
          {editingWeaponMotion && viewDisplaySettings.paths && (
            <small>파지점 · 왼손 하늘색 / 오른손 주황색</small>
          )}
          {activeGuide && (
            <section className="studio-surface-guide" aria-label="표면 검수 가이드">
              <div className="studio-row">
                <strong>{activeGuide.label}</strong>
                {activeGuide.controls.map((key) => {
                  const setting = guideSettings[key];
                  const value = viewDisplaySettings.guideValues[key];
                  return (
                    <label key={key}>
                      {setting.label}
                      <input
                        type="range"
                        aria-label={setting.label}
                        min={setting.min}
                        max={setting.max}
                        step={setting.step}
                        value={value}
                        onChange={(event) => {
                          const next = event.target.valueAsNumber;
                          setViewDisplaySettings((previous) => ({
                            ...previous,
                            guideValues: { ...previous.guideValues, [key]: next },
                          }));
                        }}
                      />
                      <output>
                        {value}
                        {setting.unit}
                      </output>
                    </label>
                  );
                })}
                <button
                  type="button"
                  onClick={() => {
                    setSplitPosition(halfViewPercent);
                    setViewDisplaySettings((previous) => ({
                      ...previous,
                      guideValues: {
                        ...previous.guideValues,
                        ...Object.fromEntries(activeGuide.controls.map((key) => [key, guideDefaults[key]])),
                      },
                    }));
                  }}
                >
                  설정 초기화
                </button>
                <button
                  type="button"
                  onClick={() =>
                    setViewDisplaySettings((previous) => ({
                      ...previous,
                      shaderMode: 0,
                    }))
                  }
                >
                  기존 조명
                </button>
              </div>
              {isModelView && (
                <div className="studio-row">
                  <label>
                    <input
                      type="checkbox"
                      checked={compareLighting}
                      onChange={(event) => setCompareLighting(event.target.checked)}
                    />
                    기존 조명과 분할 비교
                  </label>
                  {compareLighting && (
                    <label>
                      경계
                      <input
                        type="range"
                        aria-label="분할 경계"
                        min={0}
                        max={100}
                        value={splitPosition}
                        onChange={(event) => setSplitPosition(event.target.valueAsNumber)}
                      />
                      <output>{splitPosition}%</output>
                    </label>
                  )}
                  <label>
                    <input
                      type="checkbox"
                      checked={inspectPoint}
                      onChange={(event) => setInspectPoint(event.target.checked)}
                    />
                    더블클릭 확대
                  </label>
                  <button type="button" onClick={() => studioRenderSession.current?.fitStudioModel()}>
                    전신 복귀
                  </button>
                </div>
              )}
              <small>{activeGuide.hint}</small>
              {inspectingSurface && inspectPoint && (
                <small>모델을 더블클릭하면 정점 선택을 유지하고 해당 지점을 확대합니다.</small>
              )}
              {shaderMode >= guideMode.mean && shaderMode <= guideMode.minimum && (
                <small>
                  <span className="studio-curvature-scale" aria-hidden="true" /> 파랑 − · 회색 0 · 주황
                  +　화면 법선 기반 추정값입니다. 회전해서 확인하세요.
                </small>
              )}
            </section>
          )}
          {!showModelEditor && (
            <fieldset disabled={isModelView}>
              {!isModelView && editedFrameNumbers.length > 0 && (
                <div className="studio-row">
                  <label>
                    저장한 키
                    <select
                      value={editedFrameNumbers.includes(currentFrameNumber) ? currentFrameNumber : ''}
                      onChange={(inputChangeEvent) => seekStudioFrame(+inputChangeEvent.target.value)}
                    >
                      <option value="" disabled>
                        키 선택
                      </option>
                      {editedFrameNumbers.map((savedFrameNumber) => (
                        <option key={savedFrameNumber} value={savedFrameNumber}>
                          {savedFrameNumber}F
                        </option>
                      ))}
                    </select>
                  </label>
                  <span>전체 {editedFrameNumbers.length}개</span>
                </div>
              )}
              <div className="studio-graph" aria-label="프레임별 검 회전량">
                {!isModelView &&
                  studioRevisionData.tracks.final.degrees.map((currentNumericValue, currentItemIndex) => (
                    <button
                      key={currentItemIndex}
                      tabIndex={-1}
                      title={String(currentItemIndex + 1) + 'F · ' + currentNumericValue.toFixed(1) + '°'}
                      onClick={() => seekStudioFrame(currentItemIndex + 1)}
                      aria-label={currentItemIndex + 1 + 'F'}
                      className={
                        [
                          studioRevisionData.metrics.slipFrames,
                          studioRevisionData.metrics.wristFrames,
                          studioRevisionData.metrics.collisionFrames,
                        ].some((warningFrameList) => warningFrameList?.includes(currentItemIndex + 1))
                          ? 'joint-alert'
                          : studioRevisionData.metrics.uncertain.includes(currentItemIndex + 1)
                            ? 'uncertain'
                            : ''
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
                max={studioRevisionData.metrics?.frames ?? 1}
                value={currentFrameNumber}
                onChange={(inputChangeEvent) => seekStudioFrame(+inputChangeEvent.target.value)}
              />
              <div className="studio-row">
                <button
                  onClick={() => {
                    setDraftWeaponPose(null);
                    setIsPlaybackActive(!isPlaybackActive);
                  }}
                  disabled={!isRendererReady}
                >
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
                <label>
                  이동{' '}
                  <input
                    type="number"
                    aria-label="이동할 프레임"
                    min="1"
                    max={studioRevisionData.metrics?.frames ?? 1}
                    placeholder={String(currentFrameNumber)}
                    onKeyDown={(keyboardInputEvent) => {
                      if (
                        keyboardInputEvent.key === 'Enter' &&
                        keyboardInputEvent.target.validity.valid &&
                        keyboardInputEvent.target.value
                      )
                        seekStudioFrame(+keyboardInputEvent.target.value);
                    }}
                  />
                </label>
                <output>
                  {isModelView ? (
                    '— / — F'
                  ) : (
                    <>
                      {currentFrameNumber} / {studioRevisionData.metrics.frames} F ·{' '}
                      {((currentFrameNumber - 1) / studioRevisionData.metrics.fps).toFixed(2)}초
                    </>
                  )}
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
              {!isModelView && (
                <>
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
                            title={
                              !warningFrameList.length
                                ? '이 항목에서 감지한 경고가 없습니다.'
                                : '다음 경고 프레임으로 이동'
                            }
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
                  <p>
                    빨간 막대는 관절·접지·검날 경고, 주황 막대는 원본 손목선이 불안정한 프레임입니다. 파란
                    선은 손목으로 추정한 방향입니다.
                  </p>
                </>
              )}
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
            </fieldset>
          )}
        </div>
        <fieldset className="studio-properties" disabled={isEditingDisabled}>
          {activeWorkspaceStage === workspace.motion &&
            viewDisplaySettings.handles &&
            selectedStageKeys.includes(stages.final) && (
              <section className="studio-edit">
                <strong>수정 · IK / {currentFrameNumber}F</strong>
                <p>
                  노랑은 파지 중심, 분홍은 검끝입니다. 다른 시점에서 깊이를 조정하세요. 프레임 이동 시 미저장
                  키가 초기화됩니다.
                </p>
                {draftWeaponPose && (
                  <>
                    <output>
                      {draftWeaponPose.center
                        .map((axisPositionValue) => axisPositionValue.toFixed(3))
                        .join(' / ')}{' '}
                      m
                    </output>
                    <button
                      onClick={() =>
                        saveStudioRevision(commands.curve, () => ({
                          curve: {
                            start: Math.max(1, currentFrameNumber - 1),
                            end: Math.min(studioRevisionData.metrics.frames, currentFrameNumber + 1),
                            keys: [draftWeaponPose],
                          },
                        }))
                      }
                    >
                      제어점 저장 · 베이크
                    </button>
                  </>
                )}
              </section>
            )}
          {activeWorkspaceStage === workspace.review || activeWorkspaceStage === workspace.output ? (
            <section className="studio-edit">
              <h3>{activeWorkspaceStage === workspace.review ? '검수 요약' : '출력 정보'}</h3>
              <strong>
                {studioRevisionData.project} · {studioRevisionData.reviewLabel ?? `r${studioRevisionData.revision}`}
              </strong>
              {studioRevisionData.silhouette ? (
                <p>실루엣 {(studioRevisionData.silhouette.mean * 100).toFixed(2)}% / 96%</p>
              ) : (
                <p>실루엣 미평가 · 목표 96%</p>
              )}
              {studioRevisionData.appearance ? (
                <p>원화 재현도 {(studioRevisionData.appearance.total * 100).toFixed(3)}점</p>
              ) : (
                <p>원화 재현도 미평가</p>
              )}
              {studioRevisionData.metrics ? (
                <p>
                  양손 파지 {studioRevisionData.metrics.final.both} / {studioRevisionData.metrics.frames}F
                </p>
              ) : (
                <p>양손 파지 · 궤적 미연결</p>
              )}
              <p>{studioRevisionData.quality_warnings?.join(' · ')}</p>
              <p>
                {activeWorkspaceStage === workspace.review
                  ? '아래에서 원화와 모델을 비교합니다.'
                  : '아래에서 저장할 파일을 선택하세요.'}
              </p>
            </section>
          ) : activeWorkspaceStage === workspace.motion && isModelView ? (
            <section>
              <strong>무기 궤적</strong>
              <p>{motionHint}</p>
            </section>
          ) : isModelView ? (
            <ModelEditPanel
              key={[studioRevisionData.revision, activeWorkspaceStage].join('-')}
              setSelectedRigNode={setSelectedRigNode}
              tool={editTools[activeWorkspaceStage]}
              onToolChange={(tool) => setEditTools({ ...editTools, [activeWorkspaceStage]: tool })}
              rigMode={activeWorkspaceStage === workspace.rig}
              selectedRigNode={activeRigNode}
              structure={studioRevisionData.structure}
              inspectPoint={inspectingSurface && inspectPoint}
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
