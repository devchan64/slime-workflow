import { selectBackgroundFringe } from './selectBackgroundFringe.mjs';
import { colorRole, maskMode, maskTool, wandCombine } from './paletteIds.mjs';
import ToggleSwitch from "../../../ToggleSwitch.jsx";
import SegmentedControl from "../../../SegmentedControl.jsx";
import { mergeFootShadowMask } from "./footShadowIndices.mjs";
import { correctHairOutline } from "./correctHairOutline.mjs";
import { findOutlineSpecks } from "./cleanSpriteOutline.mjs";
import React, { useMemo, useRef, useState } from "react";
import { resolveEyeProtection } from "./composeSpriteSheet.mjs";
import { selectFrameMask } from "./composeSpriteSheet.mjs";
import {
  applyManualCorrections,
  eraseMaskSegment,
  combineWandSelections,
  resolveWandCombineMode,
  packSelectionBits,
  selectWandPixels,
} from "./spriteWandSelection.mjs";

const initialWandSettings = {
  colorToleranceValue: 0,
  requireAdjacentPixels: true,
  includeDiagonalPixels: false,
  expansionLevelCount: 0,
};
const selectionModeLabels = {
  [wandCombine.replace]: "새 선택",
  [wandCombine.add]: "추가",
  [wandCombine.subtract]: "빼기",
  [wandCombine.intersect]: "교차",
};
const emptyFrameHistory = { past: [], future: [] };
const maximumHistoryLength = 30;

export function useSpriteWand(
  convertedSheetData,
  currentFrameIndex,
  paletteColorRoles,
  backgroundSelectionMode,
  effectiveColorRoles,
  outlineColorRoles,
  outlineDepthPixels,
  setPlaybackRunning,
) {
  const [brightness, setBrightness] = useState(190);
  const [maxChroma, setMaxChroma] = useState(32);
  const [brushRemovesPixels, setBrushRemovesPixels] = useState(false);
  const [brushActive, setBrushActive] = useState(false);
  const [brushPixelRadius, setBrushPixelRadius] = useState(4);
  const activeBrushStroke = useRef(null);
  const [draftStrokeMask, setDraftStrokeMask] = useState(null);
  const [wandToolActive, setWandToolActive] = useState(true);
  const [wandToolSettings, setWandToolSettings] = useState(initialWandSettings);
  const [selectionCombineMode, setSelectionCombineMode] = useState(wandCombine.replace);
  const [pendingSelectionSeed, setPendingSelectionSeed] = useState(null);
  const [manualFrameHistory, setManualFrameHistory] = useState({});
  const [maximumIslandSize, setMaximumIslandSize] = useState(32);
  const [trimBrightTips, setTrimBrightTips] = useState(false);
  const [showOutlineCorrections, setShowOutlineCorrections] = useState(false);
  const [removeFootShadows, setRemoveFootShadows] = useState(false);
  const [correctHairEdges, setCorrectHairEdges] = useState(true);
  const [protectFaceEyes, setProtectFaceEyes] = useState(true);
  const [showEyeBounds, setShowEyeBounds] = useState(false);
  const [previewZoomFactor, setPreviewZoomFactor] = useState(0);
  const currentFrameHistory = manualFrameHistory[currentFrameIndex] ?? emptyFrameHistory;
  const frameColorIndices = convertedSheetData?.frameIndexList[currentFrameIndex];
  const editScopeLabel = convertedSheetData?.processWholeSheet ? "전체 시트" : "현재 프레임";
  const detectedFaceBounds = convertedSheetData?.frameFaceBounds[currentFrameIndex];
  const currentEyeGuard = useMemo(
    () =>
      protectFaceEyes && frameColorIndices
        ? resolveEyeProtection(convertedSheetData, currentFrameIndex, effectiveColorRoles)
        : null,
    [protectFaceEyes, frameColorIndices, convertedSheetData, currentFrameIndex, effectiveColorRoles],
  );
  const selectedPixelMask = useMemo(() => {
    if (!pendingSelectionSeed || !frameColorIndices || !wandToolActive) return null;
    if (pendingSelectionSeed.fringeMask) {
      return pendingSelectionSeed.frame === frameColorIndices ? pendingSelectionSeed.fringeMask : null;
    }
    const newPixelMask = selectWandPixels(
      frameColorIndices,
      convertedSheetData.frameWidthPixels,
      convertedSheetData.colorDistanceTable,
      { ...wandToolSettings, seedPixelIndex: pendingSelectionSeed.seedPixelIndex },
      currentEyeGuard,
    );
    return combineWandSelections(
      pendingSelectionSeed.previousPixelMask,
      newPixelMask,
      pendingSelectionSeed.selectionCombineMode,
    );
  }, [
    pendingSelectionSeed,
    frameColorIndices,
    wandToolActive,
    convertedSheetData,
    wandToolSettings,
    currentEyeGuard,
  ]);
  const selectedPixelCount = useMemo(
    () =>
      selectedPixelMask?.reduce(
        (runningPixelCount, selectedPixelValue) => runningPixelCount + selectedPixelValue,
        0,
      ) ?? 0,
    [selectedPixelMask],
  );
  function calculateFrameMasks(sheetFrameIndex) {
    const indexedFramePixels = convertedSheetData.frameIndexList[sheetFrameIndex];
    const eyeMask =
      sheetFrameIndex === currentFrameIndex
        ? currentEyeGuard
        : protectFaceEyes
          ? resolveEyeProtection(convertedSheetData, sheetFrameIndex, effectiveColorRoles)
          : null;
    const bladeMask = convertedSheetData.bladeGuards?.[sheetFrameIndex];
    const protectedPixelMask = bladeMask && eyeMask
      ? bladeMask.map((value, i) => value | eyeMask[i])
      : bladeMask ?? eyeMask;
    const automaticPixelMask = selectFrameMask(
      indexedFramePixels,
      convertedSheetData,
      effectiveColorRoles,
      backgroundSelectionMode === maskMode.similar ? maskMode.connected : backgroundSelectionMode,
      protectedPixelMask,
    );
    const savedMask = convertedSheetData.savedMasks?.[sheetFrameIndex];
    if (savedMask) for (let i = 0; i < savedMask.length; i++) automaticPixelMask[i] |= savedMask[i];
    const outlinePixelMask = findOutlineSpecks(
      indexedFramePixels,
      convertedSheetData.frameWidthPixels,
      convertedSheetData.colorHexValues,
      automaticPixelMask,
      protectedPixelMask,
      maximumIslandSize,
      trimBrightTips,
      paletteColorRoles,
      outlineColorRoles,
      outlineDepthPixels,
    );
    for (let framePixelIndex = 0; framePixelIndex < outlinePixelMask.length; framePixelIndex++)
      if (outlinePixelMask[framePixelIndex]) automaticPixelMask[framePixelIndex] = 1;
    const additionalShadowPixels = removeFootShadows
      ? mergeFootShadowMask(
          convertedSheetData,
          sheetFrameIndex,
          automaticPixelMask,
          protectedPixelMask,
          paletteColorRoles,
        )
      : [];
    const hairCorrectionResult = correctHairEdges
      ? correctHairOutline(
          convertedSheetData,
          sheetFrameIndex,
          automaticPixelMask,
          protectedPixelMask,
          paletteColorRoles,
        )
      : { outputColorIndices: indexedFramePixels, changedPixelCount: 0 };
    applyManualCorrections(
      automaticPixelMask,
      indexedFramePixels,
      manualFrameHistory[sheetFrameIndex]?.past ?? [],
    );
    let removedPixelCount = 0;
    for (let framePixelIndex = 0; framePixelIndex < outlinePixelMask.length; framePixelIndex++) {
      outlinePixelMask[framePixelIndex] &= automaticPixelMask[framePixelIndex];
      removedPixelCount += outlinePixelMask[framePixelIndex];
    }
    let shadowPixelCount = 0;
    for (const framePixelIndex of additionalShadowPixels) {
      if (!automaticPixelMask[framePixelIndex]) continue;
      outlinePixelMask[framePixelIndex] = 1;
      shadowPixelCount++;
    }
    return {
      automaticPixelMask,
      outlinePixelMask,
      removedPixelCount,
      shadowPixelCount,
      ...hairCorrectionResult,
    };
  }

  const currentFrameMasks = useMemo(
    () => (frameColorIndices ? calculateFrameMasks(currentFrameIndex) : null),
    [
      convertedSheetData,
      currentFrameIndex,
      paletteColorRoles,
      effectiveColorRoles,
      outlineColorRoles,
      outlineDepthPixels,
      backgroundSelectionMode,
      protectFaceEyes,
      correctHairEdges,
      removeFootShadows,
      manualFrameHistory,
      maximumIslandSize,
      trimBrightTips,
    ],
  );
  const previewBackgroundMask = useMemo(() => {
    if (!draftStrokeMask || !currentFrameMasks) return currentFrameMasks?.automaticPixelMask;
    return currentFrameMasks.automaticPixelMask.map((pixelMaskValue, framePixelIndex) =>
      draftStrokeMask[framePixelIndex] && frameColorIndices[framePixelIndex]
        ? Number(brushRemovesPixels)
        : pixelMaskValue,
    );
  }, [currentFrameMasks, draftStrokeMask, frameColorIndices, brushRemovesPixels]);

  function clearWandSelection() {
    activeBrushStroke.current = null;
    setDraftStrokeMask(null);
    setPendingSelectionSeed(null);
  }
  function configureHistoryTools(editing) {
    setBrushActive(editing);
    setBrushRemovesPixels(editing);
    setBrushPixelRadius(editing ? 1 : 4);
    setWandToolActive(!editing);
    setWandToolSettings(initialWandSettings);
    setSelectionCombineMode(wandCombine.replace);
    setMaximumIslandSize(editing ? 0 : 32);
    setTrimBrightTips(false);
    setRemoveFootShadows(false);
    setCorrectHairEdges(!editing);
    setProtectFaceEyes(true);
    setPreviewZoomFactor(0);
  }
  function resetSheetCorrections() {
    clearWandSelection();
    setManualFrameHistory({});
  }
  function selectBrightEdges() {
    const { frameWidthPixels: width, frameHeightPixels: height, processWholeSheet,
      columnCountValue, rowCountValue, colorHexValues, bladeGuards } = convertedSheetData;
    const indices = currentFrameMasks.outputColorIndices;
    const colors = colorHexValues.map(hex => hex.match(/../g).map(pair => parseInt(pair, 16)));
    const fringeMask = selectBackgroundFringe({
      width, height, brightness, maxChroma,
      cellWidth: processWholeSheet ? width / columnCountValue : width,
      cellHeight: processWholeSheet ? height / rowCountValue : height,
      visible: i => indices[i] && !currentFrameMasks.automaticPixelMask[i],
      protectedAt: i => currentEyeGuard?.[i] || bladeGuards?.[currentFrameIndex]?.[i]
        || effectiveColorRoles[colorHexValues[indices[i] - 1]] === colorRole.keep,
      colorAt: i => colors[indices[i] - 1],
    });
    setPlaybackRunning(false);
    setPendingSelectionSeed({ fringeMask, frame: frameColorIndices });
  }

  function selectFrameRegion(seedPixelIndex, pointerClickEvent) {
    const requestedCombineMode = resolveWandCombineMode(pointerClickEvent, selectionCombineMode);
    const replaceSelection = requestedCombineMode === wandCombine.replace;
    if (!frameColorIndices[seedPixelIndex] || currentEyeGuard?.[seedPixelIndex]) {
      if (replaceSelection) clearWandSelection();
      return;
    }
    setPendingSelectionSeed({
      seedPixelIndex,
      previousPixelMask: replaceSelection ? null : selectedPixelMask,
      selectionCombineMode: requestedCombineMode,
    });
  }
  function updateFrameHistory(updatedFrameHistory) {
    setManualFrameHistory({ ...manualFrameHistory, [currentFrameIndex]: updatedFrameHistory });
    clearWandSelection();
  }
  function extendBrushStroke(pointerInputEvent) {
    const currentBrushStroke = activeBrushStroke.current;
    if (
      !currentBrushStroke ||
      currentBrushStroke.pointerId !== pointerInputEvent.pointerId ||
      currentBrushStroke.frame !== frameColorIndices
    )
      return;
    const canvasClientBounds = pointerInputEvent.currentTarget.getBoundingClientRect();
    const { frameWidthPixels, frameHeightPixels } = convertedSheetData;
    const currentBrushPoint = [
      Math.floor(
        ((pointerInputEvent.clientX - canvasClientBounds.left) * frameWidthPixels) / canvasClientBounds.width,
      ),
      Math.floor(
        ((pointerInputEvent.clientY - canvasClientBounds.top) * frameHeightPixels) /
          canvasClientBounds.height,
      ),
    ];
    eraseMaskSegment(
      currentBrushStroke.mask,
      frameWidthPixels,
      currentBrushStroke.point ?? currentBrushPoint,
      currentBrushPoint,
      brushPixelRadius,
    );
    currentBrushStroke.point = currentBrushPoint;
    setDraftStrokeMask(currentBrushStroke.mask.slice());
  }
  const brushEvents = brushActive
    ? {
        onPointerDown(pointerInputEvent) {
          if (pointerInputEvent.button !== 0 || !pointerInputEvent.isPrimary) return;
          setPlaybackRunning(false);
          pointerInputEvent.currentTarget.setPointerCapture(pointerInputEvent.pointerId);
          activeBrushStroke.current = {
            pointerId: pointerInputEvent.pointerId,
            frame: frameColorIndices,
            mask: new Uint8Array(frameColorIndices.length),
          };
          extendBrushStroke(pointerInputEvent);
        },
        onPointerMove: extendBrushStroke,
        onPointerCancel: clearWandSelection,
        onLostPointerCapture: clearWandSelection,
        onPointerUp(pointerInputEvent) {
          const currentBrushStroke = activeBrushStroke.current;
          if (
            !currentBrushStroke ||
            currentBrushStroke.pointerId !== pointerInputEvent.pointerId ||
            currentBrushStroke.frame !== frameColorIndices
          )
            return;
          extendBrushStroke(pointerInputEvent);
          const changedPixelMask = currentBrushStroke.mask;
          for (let framePixelIndex = 0; framePixelIndex < changedPixelMask.length; framePixelIndex++)
            if (
              !frameColorIndices[framePixelIndex] ||
              Boolean(currentFrameMasks.automaticPixelMask[framePixelIndex]) === brushRemovesPixels
            )
              changedPixelMask[framePixelIndex] = 0;
          if (!changedPixelMask.some(Boolean)) return clearWandSelection();
          const manualSelectionEdit = {
            removeSelectedPixels: brushRemovesPixels,
            packedSelectionBits: packSelectionBits(changedPixelMask),
          };
          updateFrameHistory({ past: [...currentFrameHistory.past, manualSelectionEdit], future: [] });
        },
      }
    : null;

  function applyWandCorrection(removeSelectedPixels) {
    if (!selectedPixelCount) return;
    const manualSelectionEdit = {
      removeSelectedPixels,
      packedSelectionBits: packSelectionBits(selectedPixelMask),
    };
    updateFrameHistory({ past: [...currentFrameHistory.past, manualSelectionEdit], future: [] });
  }
  const { past: pastFrameEdits, future: futureFrameEdits } = currentFrameHistory;
  function updateWandSetting(updatedSettingValues) {
    setWandToolSettings({ ...wandToolSettings, ...updatedSettingValues });
  }
  const missingFaceCount = convertedSheetData?.frameFaceBounds.filter(
    (currentFaceBounds) => !currentFaceBounds,
  ).length;
  const automaticMaskPanel = convertedSheetData && (
    <div className="sprite-wand-panel">
      <div className="palette-actions">
        <label>
          외곽 밝은 점 자동 제거 · 전체 시트{" "}
          <select
            value={maximumIslandSize}
            onChange={(sizeChangeEvent) => setMaximumIslandSize(Number(sizeChangeEvent.target.value))}
          >
            <option value={0}>끄기</option>
            {[4, 8, 16, 32, 64].map((islandSizeLimit) => (
              <option key={islandSizeLimit} value={islandSizeLimit}>
                {islandSizeLimit}픽셀 이하
              </option>
            ))}
          </select>
        </label>
        <ToggleSwitch
          label="붙어 있는 밝은 돌기까지 제거"
          checked={trimBrightTips}
          onChange={setTrimBrightTips}
        >
          붙어 있는 밝은 돌기까지 제거
        </ToggleSwitch>
        <ToggleSwitch
          label="외곽·그림자 위치 표시"
          checked={showOutlineCorrections}
          onChange={setShowOutlineCorrections}
        >
          외곽·그림자 위치 표시
        </ToggleSwitch>
        <span>외곽 {currentFrameMasks?.removedPixelCount ?? 0}픽셀</span>
      </div>
      <div className="palette-actions">
        <ToggleSwitch
          label="발바닥 그림자 제거 · 전체 시트"
          checked={removeFootShadows}
          onChange={setRemoveFootShadows}
        >
          발바닥 그림자 제거 · 전체 시트
        </ToggleSwitch>
        <span>
          {editScopeLabel} {currentFrameMasks?.shadowPixelCount ?? 0}픽셀 추가 제거
        </span>
      </div>
      <small>
        각 칸 하단의 흰 배경에 연결된 회색 그림자를 제거합니다. 회색 신발은 밑창을 확인하고 마스크 지우개로
        복원하세요.
      </small>
      <small>
        제거 위치는 입력 화면에만 분홍색으로 표시됩니다. 매직 완드의 ‘선택 복원’으로 되살리거나 색상을
        ‘유지’로 지정하세요.
      </small>
      <div className="palette-actions">
        <ToggleSwitch
          label="눈 보호 · 전체 시트"
          checked={protectFaceEyes}
          onChange={(checked) => {
            setProtectFaceEyes(checked);
            clearWandSelection();
          }}
        >
          눈 보호 · 전체 시트
        </ToggleSwitch>
        <ToggleSwitch label="보호 범위 표시" checked={showEyeBounds} onChange={setShowEyeBounds}>
          보호 범위 표시
        </ToggleSwitch>
        <span>
          {!protectFaceEyes
            ? "보호 해제"
            : convertedSheetData?.processWholeSheet
              ? `얼굴 감지 ${convertedSheetData.frameFaceBounds.length - missingFaceCount}장`
              : detectedFaceBounds
                ? "현재 얼굴 감지"
                : "현재 얼굴 미감지"}{" "}
          · 미감지 {missingFaceCount}장
        </span>
      </div>
      <div className="palette-actions">
        <ToggleSwitch
          label="머리카락 외곽 색상 보정 · 전체 시트"
          checked={correctHairEdges}
          onChange={setCorrectHairEdges}
        >
          머리카락 외곽 색상 보정 · 전체 시트
        </ToggleSwitch>
        <span>
          {editScopeLabel} {currentFrameMasks?.changedPixelCount ?? 0}픽셀 보정
        </span>
      </div>
      <small>
        얼굴을 감지한 칸에서 밝은 테두리를 주변의 어두운 색으로 바꿉니다. 투명 결과와 컬러키에 적용됩니다.
        머리카락 광택이 줄면 꺼서 비교하세요.
      </small>
      {protectFaceEyes &&
        (convertedSheetData?.processWholeSheet ? missingFaceCount > 0 : !detectedFaceBounds) && (
          <small>눈이 지워지면 완드로 눈을 선택하고 ‘선택 복원’을 누르세요.</small>
        )}
    </div>
  );
  const wandControlPanel = convertedSheetData && (
    <fieldset className="ui-control-panel sprite-wand-panel">
      <legend>마스크 도구</legend>
      <SegmentedControl
        label={brushActive || wandToolActive ? editScopeLabel : "전체 시트 색상"}
        value={brushActive ? (brushRemovesPixels ? maskTool.paint : maskTool.restore) : wandToolActive ? maskTool.wand : maskTool.color}
        options={[
          { value: maskTool.paint, label: "마스크 칠하기" },
          { value: maskTool.restore, label: "마스크 지우개" },
          { value: maskTool.wand, label: "매직 완드" },
          { value: maskTool.color, label: "색상 지정" },
        ]}
        onChange={(tool) => {
          clearWandSelection();
          setBrushActive(tool === maskTool.paint || tool === maskTool.restore);
          setBrushRemovesPixels(tool === maskTool.paint);
          setWandToolActive(tool === maskTool.wand);
        }}
      />
      <div className="palette-actions">
        {brushActive && (
          <label>
            지름 {brushPixelRadius * 2 + 1}px
            <input
              type="range"
              min="0"
              max="32"
              aria-valuetext={`지름 ${brushPixelRadius * 2 + 1}px`}
              value={brushPixelRadius}
              onChange={(sliderChangeEvent) => setBrushPixelRadius(Number(sliderChangeEvent.target.value))}
            />
          </label>
        )}
        <small role="status">보정 {pastFrameEdits.length}건</small>
        {pastFrameEdits.length > 0 && (
          <button
            onClick={() =>
              updateFrameHistory({
                past: pastFrameEdits.slice(0, -1),
                future: [pastFrameEdits.at(-1), ...futureFrameEdits].slice(0, maximumHistoryLength),
              })
            }
          >
            실행 취소
          </button>
        )}
        {futureFrameEdits.length > 0 && (
          <button
            onClick={() =>
              updateFrameHistory({
                past: [...pastFrameEdits, futureFrameEdits[0]],
                future: futureFrameEdits.slice(1),
              })
            }
          >
            다시 실행
          </button>
        )}
      </div>
      {wandToolActive && (
        <>
          <label>최소 밝기 {brightness}
            <input type="range" min="0" max="255" value={brightness}
              onChange={event => { clearWandSelection(); setBrightness(event.target.valueAsNumber); }} />
          </label>
          <label>최대 RGB 차이 {maxChroma}
            <input type="range" min="0" max="255" value={maxChroma}
              onChange={event => { clearWandSelection(); setMaxChroma(event.target.valueAsNumber); }} />
          </label>
          <button type="button" disabled={!currentFrameMasks} onClick={selectBrightEdges}
            title="투명 영역과 맞닿은 밝은 저채도 픽셀 한 겹을 새로 선택합니다">
            밝은 잔색 선택
          </button>
          <SegmentedControl
            label="선택 방식"
            value={selectionCombineMode}
            onChange={setSelectionCombineMode}
            options={Object.entries(selectionModeLabels).map(([value, label]) => ({ value, label }))}
          />
          <div className="palette-actions">
            <label>
              허용치 {wandToolSettings.colorToleranceValue}{" "}
              <input
                type="range"
                min="0"
                max="100"
                value={wandToolSettings.colorToleranceValue}
                onChange={(rangeInputEvent) =>
                  updateWandSetting({ colorToleranceValue: Number(rangeInputEvent.target.value) })
                }
              />
            </label>
            <ToggleSwitch
              label="인접"
              checked={wandToolSettings.requireAdjacentPixels}
              onChange={(checked) => updateWandSetting({ requireAdjacentPixels: checked })}
            >
              인접
            </ToggleSwitch>
            <ToggleSwitch
              label="대각선 포함"
              checked={wandToolSettings.includeDiagonalPixels}
              onChange={(checked) => updateWandSetting({ includeDiagonalPixels: checked })}
            >
              대각선 포함
            </ToggleSwitch>
            <label>
              경계 확장 {wandToolSettings.expansionLevelCount}px{" "}
              <input
                type="range"
                min="0"
                max="24"
                aria-valuetext={`${wandToolSettings.expansionLevelCount}px`}
                value={wandToolSettings.expansionLevelCount}
                onChange={(expansionInputEvent) =>
                  updateWandSetting({ expansionLevelCount: Number(expansionInputEvent.target.value) })
                }
              />
            </label>
          </div>
          <small>
            두 미리보기 중 하나에서 색을 찍으세요. Shift 추가 · Alt 빼기 · Shift+Alt 교차. 허용치 0은 같은
            색만, 확장 1은 인접한 한 겹을 더 선택합니다.
          </small>
          <div className="palette-actions">
            <strong role="status">
              {selectedPixelCount
                ? selectedPixelCount.toLocaleString() + "픽셀 선택"
                : "미리보기에서 수정할 영역을 먼저 선택하세요."}
            </strong>
            <button disabled={!selectedPixelCount} onClick={() => applyWandCorrection(true)}>
              선택 제거
            </button>
            <button disabled={!selectedPixelCount} onClick={() => applyWandCorrection(false)}>
              선택 복원
            </button>
            <button disabled={!selectedPixelCount} onClick={clearWandSelection}>
              선택 해제
            </button>
          </div>
        </>
      )}
      {brushActive && (
        <small>
          두 화면 중 하나에서 드래그하면 해당 부분이{" "}
          {brushRemovesPixels ? "투명해집니다." : "팔레트 색으로 복원됩니다."}
        </small>
      )}
    </fieldset>
  );
  return {
    automaticMaskPanel,
    wandControlPanel,
    wandToolActive,
    setWandToolActive,
    selectFrameRegion,
    clearWandSelection,
    configureHistoryTools,
    resetSheetCorrections,
    resolveFrameOutput: calculateFrameMasks,
    maskEditSettings: {
      removeFootShadows,
      protectFaceEyes,
      correctHairEdges,
      maximumIslandSize,
      trimBrightTips,
    },
    correctedColorIndices: currentFrameMasks?.outputColorIndices,
    brushEvents,
    currentBackgroundMask: previewBackgroundMask,
    visibleOutlineMask: showOutlineCorrections ? currentFrameMasks?.outlinePixelMask : null,
    selectedPixelMask,
    previewZoomFactor,
    setPreviewZoomFactor,
    visibleEyeGuard: showEyeBounds ? currentEyeGuard : null,
  };
}

export function markSelectionPreview(
  previewFrameBytes,
  frameWidthPixels,
  selectedPixelMask,
  visibleEyeGuard,
  visibleOutlineMask,
) {
  if (!selectedPixelMask && !visibleEyeGuard && !visibleOutlineMask) return;
  for (let framePixelIndex = 0; framePixelIndex < previewFrameBytes.length / 4; framePixelIndex++) {
    const pixelByteOffset = 4 * framePixelIndex;
    if (visibleOutlineMask?.[framePixelIndex]) previewFrameBytes.set([255, 0, 140, 255], pixelByteOffset);
    if (visibleEyeGuard?.[framePixelIndex])
      previewFrameBytes[pixelByteOffset + 1] = Math.min(255, previewFrameBytes[pixelByteOffset + 1] + 65);
    if (!selectedPixelMask?.[framePixelIndex]) continue;
    const pixelColumnIndex = framePixelIndex % frameWidthPixels,
      pixelRowIndex = Math.floor(framePixelIndex / frameWidthPixels);
    if (
      !pixelColumnIndex ||
      pixelColumnIndex === frameWidthPixels - 1 ||
      !selectedPixelMask[framePixelIndex - 1] ||
      !selectedPixelMask[framePixelIndex + 1] ||
      !selectedPixelMask[framePixelIndex - frameWidthPixels] ||
      !selectedPixelMask[framePixelIndex + frameWidthPixels]
    ) {
      previewFrameBytes.fill(
        (pixelRowIndex + pixelColumnIndex) % 8 < 4 ? 0 : 255,
        pixelByteOffset,
        pixelByteOffset + 3,
      );
    } else
      previewFrameBytes[pixelByteOffset + 2] = Math.min(255, previewFrameBytes[pixelByteOffset + 2] + 80);
  }
}
