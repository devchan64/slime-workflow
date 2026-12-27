import { colorRole, maskMode, paletteView, previewMode, previewTone } from "./paletteIds.mjs";
import { nextPaletteZoom, zoomAction, zoomSteps } from "./paletteZoom.mjs";
import { paletteOperationRegions } from "./paletteOperationRegions.mjs";
import { bladeMaskSettings } from "./bladeProtection.mjs";
import PaletteIntegerField from "./PaletteIntegerField.jsx";
import SegmentedControl from "../../../SegmentedControl.jsx";
import { ReviewLayout, ReviewActions } from "../../../ReviewLayout.jsx";
import PaletteInputGrid from "./PaletteInputGrid.jsx";
import PalettePlayback, { previewRate } from "./PalettePlayback.jsx";
import { restorePaletteHistory } from "./restorePaletteHistory.mjs";
import SpriteColorPalette from "./SpriteColorPalette";
import { extractSpritePalette } from "./resizePaletteSheet.mjs";
import PaletteSection, { focusPaletteSection } from "./PaletteSection";
import SpriteResizeHistory from "./SpriteResizeHistory.jsx";
import { defaultMaskSettings } from "./cleanSpriteOutline.mjs";
import { useSpriteWand, markSelectionPreview } from "./SpriteWandControls.jsx";
import React, { useEffect, useMemo, useRef, useState } from "react";
import ConversationLink from "../../../ConversationLink.jsx";
import usePageTitle from "../../../usePageTitle.js";
import { defaultSpritePalette } from "./defaultSpritePalette.mjs";
import { expandBackgroundRoles, parseSpritePalette } from "./processSpritePalette.mjs";
import {
  paletteViewNames,
  maskModeNames,
  defaultColorRoles,
  maxSheetPixelCount,
  validateFrameLayout,
  convertSheetFrames,
  renderPaletteFrame,
} from "./composeSpriteSheet.mjs";
import "./spritePaletteTool.css";

function syncPreviewScroll(event) {
  const source = event.currentTarget;
  const target = source.parentElement.parentElement.querySelectorAll(".palette-stage");
  const peer = source === target[0] ? target[1] : target[0];
  if (peer.scrollTop !== source.scrollTop) peer.scrollTop = source.scrollTop;
  if (peer.scrollLeft !== source.scrollLeft) peer.scrollLeft = source.scrollLeft;
}

const PRESERVE_BLADE = "preserve";
const ORIGINAL_BLADE_SOURCE = "original";
const colorRoleLabels = {
  [colorRole.background]: "배경",
  [colorRole.shadow]: "그림자",
  [colorRole.keep]: "유지",
};
const maskSliders = [
  { key: "globalTolerance", label: "전체 허용치", max: 100, unit: "" },
  { key: "outlineTolerance", label: "외곽 허용치", max: 100, unit: "" },
  { key: "outlineDepth", label: "탐색 깊이", max: 12, unit: "픽셀" },
];
const initialSheetSettings = {
  processWholeSheet: false,
  columnCountValue: 3,
  rowCountValue: 2,
  restoreStrengthPercent: 100,
  removeIsolatedPixels: true,
  protectBlade: false,
  paletteSourceText: "",
};
function downloadPaletteFile(downloadFileBlob, downloadFileName) {
  const downloadAnchorElement = document.createElement("a");
  downloadAnchorElement.href = URL.createObjectURL(downloadFileBlob);
  downloadAnchorElement.download = downloadFileName;
  downloadAnchorElement.click();
  setTimeout(() => URL.revokeObjectURL(downloadAnchorElement.href), 30000);
}
function createOutputCanvas(canvasWidthPixels, canvasHeightPixels) {
  const outputCanvasElement = document.createElement("canvas");
  outputCanvasElement.width = canvasWidthPixels;
  outputCanvasElement.height = canvasHeightPixels;
  return outputCanvasElement;
}

export default function SpritePaletteTool() {
  usePageTitle("스프라이트 팔레트 · 배경 제거");
  const [pendingSource, setPendingSource] = useState(null);
  const fileInputRef = useRef(null);
  const [sheetSourceFile, setSheetSourceFile] = useState(null);
  const [sheetProcessSettings, setSheetProcessSettings] = useState(initialSheetSettings);
  const inputPalette = useMemo(() => {
    try {
      return parseSpritePalette(sheetProcessSettings.paletteSourceText);
    } catch {
      return null;
    }
  }, [sheetProcessSettings.paletteSourceText]);
  const [convertedSheetData, setConvertedSheetData] = useState(null);
  const [paletteColorRoles, setPaletteColorRoles] = useState(defaultColorRoles);
  const [activeColorRole, setActiveColorRole] = useState(colorRole.background);
  const [selectedViewName, setSelectedViewName] = useState(paletteView.transparent);
  const [backgroundSelectionMode, setBackgroundSelectionMode] = useState(maskMode.similar);
  const [maskSearchSettings, setMaskSearchSettings] = useState(defaultMaskSettings);
  const { globalTolerance, outlineTolerance, outlineDepth } = maskSearchSettings;
  const effectiveColorRoles = useMemo(
    () =>
      convertedSheetData && backgroundSelectionMode === maskMode.similar
        ? expandBackgroundRoles(convertedSheetData, paletteColorRoles, globalTolerance)
        : paletteColorRoles,
    [convertedSheetData, paletteColorRoles, backgroundSelectionMode, globalTolerance],
  );
  const outlineColorRoles = useMemo(
    () =>
      convertedSheetData && backgroundSelectionMode === maskMode.similar && outlineTolerance > globalTolerance
        ? expandBackgroundRoles(convertedSheetData, paletteColorRoles, outlineTolerance)
        : null,
    [convertedSheetData, paletteColorRoles, backgroundSelectionMode, globalTolerance, outlineTolerance],
  );
  const [previewBackgroundTone, setPreviewBackgroundTone] = useState(previewTone.grid);
  const [keyColorHex, setKeyColorHex] = useState("00FF00");
  const [currentFrameIndex, setCurrentFrameIndex] = useState(0);
  const [selectedHistoryId, setSelectedHistoryId] = useState("");
  function openCurrentResize() {
    setSelectedHistoryId("");
    focusPaletteSection(resizeCardRef);
  }
  const [playbackFrameRate, setPlaybackFrameRate] = useState(4);
  const [isPlaybackRunning, setPlaybackRunning] = useState(false);
  const [processingStatusText, setProcessingStatusText] = useState("");
  const [pageErrorMessage, setPageErrorMessage] = useState("");
  const [lastPickedColor, setLastPickedColor] = useState("");
  const inputCardRef = useRef(null),
    editCardRef = useRef(null),
    exportCardRef = useRef(null),
    resizeCardRef = useRef(null),
    historyCardRef = useRef(null);
  const [operationRegion, setOperationRegion] = useState(paletteOperationRegions.input);
  const inputPreviewCanvas = useRef(null),
    outputPreviewCanvas = useRef(null),
    processingAbortRef = useRef(null);
  const totalFrameCount = convertedSheetData?.frameIndexList.length ?? 1;
  const currentColorIndices = convertedSheetData?.frameIndexList[currentFrameIndex];
  const {
    automaticMaskPanel,
    wandControlPanel,
    brushEvents,
    wandToolActive,
    selectFrameRegion,
    clearWandSelection,
    configureHistoryTools,
    resetSheetCorrections,
    resolveFrameOutput,
    maskEditSettings,
    correctedColorIndices,
    currentBackgroundMask,
    selectedPixelMask,
    previewZoomFactor,
    setPreviewZoomFactor,
    visibleEyeGuard,
    visibleOutlineMask,
  } = useSpriteWand(
    convertedSheetData,
    currentFrameIndex,
    paletteColorRoles,
    backgroundSelectionMode,
    effectiveColorRoles,
    outlineColorRoles,
    outlineDepth,
    setPlaybackRunning,
  );
  const hasKeyConflict = convertedSheetData?.colorHexValues.includes(keyColorHex);
  const hasPendingSettings =
    convertedSheetData &&
    Object.entries(sheetProcessSettings).some(([key, value]) => convertedSheetData[key] !== value);
  const outputBaseName =
    sheetSourceFile?.name.replace(/\.png$/i, "") + "-cnn" + convertedSheetData?.restoreStrengthPercent;
  useEffect(() => () => processingAbortRef.current?.abort(), []);
  useEffect(() => {
    if (!isPlaybackRunning) return;
    const playbackTimerHandle = setInterval(
      () => setCurrentFrameIndex((previousFrameIndex) => (previousFrameIndex + 1) % totalFrameCount),
      1000 / playbackFrameRate,
    );
    return () => clearInterval(playbackTimerHandle);
  }, [isPlaybackRunning, playbackFrameRate, totalFrameCount]);
  useEffect(() => {
    if (!currentColorIndices) return;
    const { frameWidthPixels, frameHeightPixels, columnCountValue, colorHexValues } = convertedSheetData;
    const sourceFrameLeft = (currentFrameIndex % columnCountValue) * frameWidthPixels,
      sourceFrameTop = Math.floor(currentFrameIndex / columnCountValue) * frameHeightPixels;
    const previewFrameBytes = renderPaletteFrame(
      currentColorIndices,
      currentBackgroundMask,
      colorHexValues,
      paletteView.palette,
      keyColorHex,
    );
    markSelectionPreview(
      previewFrameBytes,
      frameWidthPixels,
      selectedPixelMask,
      visibleEyeGuard,
      visibleOutlineMask,
    );
    inputPreviewCanvas.current
      .getContext("2d")
      .putImageData(new ImageData(previewFrameBytes, frameWidthPixels), 0, 0);
    const outputPixelContext = outputPreviewCanvas.current.getContext("2d");
    if (selectedViewName === paletteView.source) {
      outputPixelContext.clearRect(0, 0, frameWidthPixels, frameHeightPixels);
      outputPixelContext.drawImage(
        sheetSourceFile.canvas,
        sourceFrameLeft,
        sourceFrameTop,
        frameWidthPixels,
        frameHeightPixels,
        0,
        0,
        frameWidthPixels,
        frameHeightPixels,
      );
    } else
      outputPixelContext.putImageData(
        new ImageData(
          renderPaletteFrame(
            correctedColorIndices,
            currentBackgroundMask,
            colorHexValues,
            selectedViewName,
            keyColorHex,
          ),
          frameWidthPixels,
        ),
        0,
        0,
      );
  }, [
    selectedPixelMask,
    visibleEyeGuard,
    visibleOutlineMask,
    currentColorIndices,
    correctedColorIndices,
    currentBackgroundMask,
    currentFrameIndex,
    convertedSheetData,
    selectedViewName,
    keyColorHex,
    sheetSourceFile,
  ]);

  function resetSheetResult() {
    if (convertedSheetData?.savedMasks) {
      configureHistoryTools(false);
      setBackgroundSelectionMode(maskMode.similar);
      setPaletteColorRoles(defaultColorRoles);
    }
    resetSheetCorrections();
    setPlaybackRunning(false);
    setCurrentFrameIndex(0);
    setConvertedSheetData(null);
    setLastPickedColor("");
    setPageErrorMessage("");
  }
  function updateSheetSettings(changedSheetValues) {
    setPageErrorMessage("");
    setSheetProcessSettings((previousSheetSettings) => ({ ...previousSheetSettings, ...changedSheetValues }));
  }
  async function runSheetOperation(sheetOperationCallback, region = paletteOperationRegions.input) {
    if (processingAbortRef.current) return;
    const operationAbortController = new AbortController();
    processingAbortRef.current = operationAbortController;
    setPlaybackRunning(false);
    setOperationRegion(region);
    setProcessingStatusText("준비 중");
    setPageErrorMessage("");
    try {
      await sheetOperationCallback(operationAbortController.signal);
    } catch (sheetOperationError) {
      if (!operationAbortController.signal.aborted)
        setPageErrorMessage(sheetOperationError.message || "파일을 처리할 수 없습니다.");
    } finally {
      processingAbortRef.current = null;
      setProcessingStatusText("");
    }
  }
  function chooseSheet(file) {
    if (!file) return;
    if (convertedSheetData) {
      setPendingSource(file);
      return;
    }
    loadSheetFile(file);
  }
  function loadSheetFile(selectedSheetFile) {
    if (!selectedSheetFile) return;

    runSheetOperation(async (operationAbortSignal) => {
      if (selectedSheetFile.type !== "image/png") throw Error("PNG 시트를 선택하세요.");
      const decodedSheetBitmap = await createImageBitmap(selectedSheetFile, { colorSpaceConversion: "none" });
      try {
        const { width: sourceWidthPixels, height: sourceHeightPixels } = decodedSheetBitmap;
        if (
          sourceWidthPixels * sourceHeightPixels > maxSheetPixelCount ||
          Math.max(sourceWidthPixels, sourceHeightPixels) > 8192
        )
          throw Error("최대 1,677만 픽셀, 긴 변 8192px 이하의 PNG를 선택하세요.");
        const sourceSheetCanvas = createOutputCanvas(sourceWidthPixels, sourceHeightPixels);
        sourceSheetCanvas.getContext("2d", { willReadFrequently: true }).drawImage(decodedSheetBitmap, 0, 0);
        operationAbortSignal.throwIfAborted();
        const reportProgress = async (message) => {
          setProcessingStatusText(message);
          await new Promise((resolve) => setTimeout(resolve, 0));
          operationAbortSignal.throwIfAborted();
        };
        await reportProgress("입력 시트에서 공통 팔레트 추출 중");
        const extracted = await extractSpritePalette(
          sourceSheetCanvas.getContext("2d").getImageData(0, 0, sourceWidthPixels, sourceHeightPixels).data,
          reportProgress,
        );
        operationAbortSignal.throwIfAborted();
        const autoPaletteText = extracted.join("\n");
        resetSheetResult();
        setPaletteColorRoles(defaultColorRoles);
        updateSheetSettings({ paletteSourceText: autoPaletteText });
        setSheetSourceFile({
          autoPaletteText,
          canvas: sourceSheetCanvas,
          name: selectedSheetFile.name,
          file: selectedSheetFile,
        });
      } finally {
        decodedSheetBitmap.close();
      }
    });
  }
  async function editHistoryMask(record, sourceFile, before, signal) {
    const { settings, id } = record;
    const { columns, rows, sourcePalette, name, processing = {} } = settings;
    const bitmap = await createImageBitmap(sourceFile, { colorSpaceConversion: "none" });
    const canvas = createOutputCanvas(bitmap.width, bitmap.height);
    try {
      if (before.width !== bitmap.width || before.height !== bitmap.height)
        throw Error("원본과 축소 전 시트 크기가 다릅니다.");
      canvas.getContext("2d", { willReadFrequently: true }).drawImage(bitmap, 0, 0);
    } finally {
      bitmap.close();
    }
    const options = {
      columnCountValue: columns,
      rowCountValue: rows,
      processWholeSheet: false,
      restoreStrengthPercent: processing.restoreStrengthPercent ?? 100,
      protectBlade: processing.protectBlade ?? processing.backgroundMask?.bladeInterior === PRESERVE_BLADE,
      removeIsolatedPixels: processing.removeIsolatedPixels ?? true,
      paletteSourceText: sourcePalette.join("\n"),
    };
    const sheet = await convertSheetFrames(
      canvas,
      { ...options, colorHexValues: sourcePalette, restoreStrengthPercent: 0, removeIsolatedPixels: false },
      setProcessingStatusText,
      signal,
    );
    signal.throwIfAborted();
    restorePaletteHistory(sheet, before);
    resetSheetResult();
    setPendingSource(null);
    configureHistoryTools(true);
    setPlaybackFrameRate(previewRate(processing?.fps));
    setSheetSourceFile({ canvas, name, file: sourceFile, autoPaletteText: options.paletteSourceText });
    setSheetProcessSettings(options);
    setPaletteColorRoles({});
    setBackgroundSelectionMode(maskMode.connected);
    setSelectedViewName(paletteView.transparent);
    setConvertedSheetData({ ...sheet, ...options, historyId: id, previousProcessing: processing });
  }
  function convertSelectedSheet() {
    runSheetOperation(async (operationAbortSignal) => {
      const colorHexValues = parseSpritePalette(sheetProcessSettings.paletteSourceText);
      const processedSpriteSheet = await convertSheetFrames(
        sheetSourceFile.canvas,
        { ...sheetProcessSettings, colorHexValues },
        setProcessingStatusText,
        operationAbortSignal,
      );
      resetSheetResult();
      setConvertedSheetData(processedSpriteSheet);
    });
  }
  function assignPaletteRole(selectedColorHex) {
    if (!selectedColorHex || processingAbortRef.current) return;
    setPlaybackRunning(false);
    setLastPickedColor(selectedColorHex);
    setPaletteColorRoles((previousColorRoles) => ({
      ...previousColorRoles,
      [selectedColorHex]: activeColorRole,
    }));
  }
  function pickFrameColor(pointerClickEvent) {
    if (processingAbortRef.current) return;
    setPlaybackRunning(false);
    const previewCanvasBounds = pointerClickEvent.currentTarget.getBoundingClientRect();
    const { frameWidthPixels, frameHeightPixels, colorHexValues } = convertedSheetData;
    const pixelColumnIndex = Math.floor(
      ((pointerClickEvent.clientX - previewCanvasBounds.left) * frameWidthPixels) / previewCanvasBounds.width,
    );
    const pixelRowIndex = Math.floor(
      ((pointerClickEvent.clientY - previewCanvasBounds.top) * frameHeightPixels) /
        previewCanvasBounds.height,
    );
    const seedPixelIndex = pixelRowIndex * frameWidthPixels + pixelColumnIndex;
    if (wandToolActive) selectFrameRegion(seedPixelIndex, pointerClickEvent);
    else assignPaletteRole(colorHexValues[currentColorIndices[seedPixelIndex] - 1]);
  }
  async function renderOutputSheet(exportViewName, operationAbortSignal) {
    const { frameWidthPixels, frameHeightPixels, columnCountValue, colorHexValues, frameIndexList } =
      convertedSheetData;
    const outputSheetCanvas = createOutputCanvas(sheetSourceFile.canvas.width, sheetSourceFile.canvas.height);
    const outputPixelContext = outputSheetCanvas.getContext("2d");
    for (const [sheetFrameIndex, frameColorIndices] of frameIndexList.entries()) {
      setProcessingStatusText(`내보내는 중 · ${sheetFrameIndex + 1} / ${totalFrameCount}`);
      await new Promise((resolveFrameDelay) => setTimeout(resolveFrameDelay, 0));
      operationAbortSignal.throwIfAborted();
      const { automaticPixelMask: backgroundPixelMask, outputColorIndices } =
        resolveFrameOutput(sheetFrameIndex);
      const frameOutputBytes = renderPaletteFrame(
        exportViewName === paletteView.palette ? frameColorIndices : outputColorIndices,
        backgroundPixelMask,
        colorHexValues,
        exportViewName,
        keyColorHex,
      );
      outputPixelContext.putImageData(
        new ImageData(frameOutputBytes, frameWidthPixels),
        (sheetFrameIndex % columnCountValue) * frameWidthPixels,
        Math.floor(sheetFrameIndex / columnCountValue) * frameHeightPixels,
      );
    }
    return outputSheetCanvas;
  }
  function exportProcessedSheet(exportViewName) {
    runSheetOperation(async (operationAbortSignal) => {
      const outputSheetCanvas = await renderOutputSheet(exportViewName, operationAbortSignal);
      const exportedSheetBlob = await new Promise((resolveSheetBlob) =>
        outputSheetCanvas.toBlob(resolveSheetBlob, "image/png"),
      );
      operationAbortSignal.throwIfAborted();
      if (!exportedSheetBlob) throw Error("PNG 저장에 실패했습니다.");
      downloadPaletteFile(
        exportedSheetBlob,
        outputBaseName + (convertedSheetData.processWholeSheet ? "-sheet-" : "-") + exportViewName + ".png",
      );
    }, paletteOperationRegions.export);
  }
  const isSheetBusy = Boolean(processingStatusText);
  const { frameWidthPixels, frameHeightPixels } = convertedSheetData ?? {};
  const previewCanvasStyle =
    previewZoomFactor && convertedSheetData
      ? {
          width: frameWidthPixels * previewZoomFactor,
          height: frameHeightPixels * previewZoomFactor,
          maxWidth: "none",
          maxHeight: "none",
        }
      : undefined;

  const loadingCardRef = useRef(null);
  const openingMask = operationRegion === paletteOperationRegions.mask && Boolean(processingStatusText || pageErrorMessage);
  React.useLayoutEffect(() => {
    if (openingMask) focusPaletteSection(loadingCardRef);
    else if (convertedSheetData) focusPaletteSection(editCardRef);
  }, [convertedSheetData, openingMask]);
  const zoomCenter = useRef(null);
  function changeZoom(value) {
    const canvas = inputPreviewCanvas.current;
    const stage = canvas.parentElement;
    const scale = canvas.clientWidth / frameWidthPixels;
    const next = nextPaletteZoom(value, scale);
    if (next == null || next === previewZoomFactor) return;
    zoomCenter.current = next
      ? [
          (stage.scrollLeft + Math.min(stage.clientWidth, canvas.clientWidth) / 2) / canvas.clientWidth,
          (stage.scrollTop + Math.min(stage.clientHeight, canvas.clientHeight) / 2) / canvas.clientHeight,
        ]
      : [0, 0];
    setPreviewZoomFactor(next);
  }
  React.useLayoutEffect(() => {
    if (!zoomCenter.current) return;
    const [x, y] = zoomCenter.current;
    for (const canvas of [inputPreviewCanvas.current, outputPreviewCanvas.current]) {
      const stage = canvas.parentElement;
      stage.scrollLeft = x * canvas.clientWidth - stage.clientWidth / 2;
      stage.scrollTop = y * canvas.clientHeight - stage.clientHeight / 2;
    }
    zoomCenter.current = null;
  }, [previewZoomFactor]);
  const operationFeedback = (
    <div className="palette-actions">
      <span role="status">
        {processingStatusText}
        {isSheetBusy && " · 남은 시간과 완료 시각 계산 중"}
      </span>
      {isSheetBusy && <button onClick={() => processingAbortRef.current?.abort()}>중단</button>}
      {pageErrorMessage && <p role="alert">{pageErrorMessage}</p>}
    </div>
  );
  const { columnCountValue: columns, rowCountValue: rows } = sheetProcessSettings;
  let layoutError = "";
  if (sheetSourceFile) {
    try {
      validateFrameLayout(sheetSourceFile.canvas, columns, rows);
    } catch (error) {
      layoutError = error.message;
    }
  }
  const inputSummary =
    (operationRegion === paletteOperationRegions.input && (pageErrorMessage ? "입력 확인 필요" : processingStatusText)) ||
    (layoutError ? "격자 확인 필요" : sheetSourceFile?.name || "PNG 선택");
  function changePlayback(playing) {
    clearWandSelection();
    setPlaybackRunning(playing);
  }
  return (
    <article className="generator-page-common sprite-editor-page sprite-palette-tool">
      <header className="generator-page-header">
        <nav className="palette-actions" aria-label="워크플로우 탐색">
          <ConversationLink />
          <a href="/management/frame/sprite-sheet-editor/">시트 편집기</a>
        </nav>
        <div className="generator-page-identity">
          <h1>스프라이트 팔레트 · 배경 제거</h1>
          <p>PNG 시트의 배경을 지우고 프레임 크기와 팔레트를 조정합니다.</p>
        </div>
      </header>

      <div className="palette-help">
        <details>
          <summary>사용설명서</summary>
          <p>
            PNG를 선택한 뒤 격자선과 각 프레임이 맞도록 열과 행을 입력하세요. 축소 결과와 이력 상세에서
            ‘프레임 재생’을 선택하면 배경과 속도를 바꿔 반복 동작을 확인할 수 있습니다.
          </p>
          <p>
            생성 이력에서 상세 보기 → 마스크 수정을 선택하세요. 칠하기는 배경을 지우고 지우개는 색을
            복원합니다. 두 화면은 배율과 스크롤을 공유합니다. 다시 변환하면 수동 보정이 초기화됩니다.
          </p>
          <p>
            발바닥 그림자 제거는 원본에서 각 칸 하단 약 15%의 흰 배경과 연결된 저채도 픽셀을 따로 분류합니다.
            변환 후에도 켜고 끌 수 있으며, 색상 유지와 수동 복원이 우선합니다.
          </p>
          <p>
            보정을 마친 뒤 프레임 축소에서 한 칸의 목표 너비와 높이를 지정하세요. 3열 2행에서 256×256을
            지정하면 768×512 시트가 됩니다. 생성 이력의 축소 전 시트는 수동 편집이 반영된 투명 PNG입니다. 실행
            취소 기록은 포함하지 않습니다.
          </p>
          <p>
            시트 전체는 CNN-S와 마스크, 완드, 지우개를 한 장에 적용합니다. 눈 보호를 위해 열과 행은 실제
            프레임 배열대로 입력하세요. 인접을 끄면 모든 프레임에서 유사색을 함께 선택합니다.
          </p>
          <p>
            PNG를 선택하고 열과 행을 입력하세요. 단일 이미지는 1열 1행입니다. CNN-S는 원본과 복원본을 지정
            비율로 혼합합니다. 0%에서는 GPU 없이 색상만 변환합니다. 입력 알파가 128 미만이면 투명하게
            처리합니다.
          </p>
          <p>
            전체 유사색 모드는 배경색과의 OKLab 거리 × 100이 허용치 이하인 색을 위치와 관계없이 마스크합니다.
            마스크 지우개로 과하게 지워진 부분을 드래그해 복원하세요. 한 번의 드래그를 한 단계로 취소할 수
            있습니다. 입력 시 최대 64색을 추출합니다. 라이트아머 팔레트는 HEX 편집에서 선택할 수 있습니다. 흰
            옷까지 지워지면 외곽 연결 모드를 사용하세요. 남은 구멍과 밝은 테두리는 어두운 배경에서 확인하세요.
            마스크는 캐릭터가 흰색입니다.
          </p>
          <p>
            매직 완드에서 허용치는 클릭한 색과의 OKLab 거리 × 100입니다. 인접을 끄면 떨어진 영역도 선택합니다.
            파란 선택 영역은 제거·복원 버튼으로 적용해야 저장됩니다. 눈 보호는 감지한 얼굴 한 곳의 눈높이
            범위를 자동 제거와 완드 선택에서 제외합니다. 초록색 표시를 확인하고 필요하면 해제하세요.
          </p>
          <p>
            얼굴 검출{" "}
            <a href="https://github.com/nagadomi/lbpcascade_animeface" target="_blank" rel="noreferrer">
              LBP animeface (새 탭)
            </a>{" "}
            · MIT
          </p>
          <p>
            선명화 모델{" "}
            <a href="https://github.com/bloc97/Anime4K" target="_blank" rel="noreferrer">
              Anime4K Restore CNN-S (새 탭)
            </a>{" "}
            · MIT
          </p>
        </details>
        <details>
          <summary>변경 기록</summary>
          <p>2026-12-21 · 프레임 축소 시 출력 셀 안쪽에 사방 2px의 투명 여백을 확보합니다.</p>
          <p>2026-12-21 · 팔레트에 순백색이 없어도 전체 유사색 모드에서 흰 배경과 외곽을 제거합니다.</p>
          <p>2026-12-18 · 숫자 입력에 증감 버튼과 범위 안내를 추가하고, 원본 교체 전 편집 내용 확인과 이력 검색을 개선했습니다.</p>
          <p>2026-12-18 · 입력 격자 검증, 축소 결과와 이력의 프레임 재생, 저장 상태 표시를 추가했습니다.</p>
          <p>2026-12-18 · 생성 이력 전체 삭제 전에 마커 포함 건수와 삭제 제외 대상을 확인할 수 있습니다.</p>
          <p>
            2026-12-18 · 편집 도구와 비교 화면을 정리하고 확대·축소, 현재 편집 결과 저장 이동을 추가했습니다.
          </p>
          <p>2026-12-18 · 이력 상세에서 축소 전 마스크를 열어 프레임별로 수정할 수 있습니다.</p>
          <p>2026-12-18 · 생성 이력 카드에서 별표를 설정하고 마커가 있는 이력만 볼 수 있습니다.</p>
          <p>2026-12-18 · 생성 이력 자동 갱신과 상세보기에서 개별 이력 영구 삭제를 지원합니다.</p>
          <p>2026-12-18 · 축소 결과와 생성 이력 상세에서 미리보기 배경색을 선택할 수 있습니다.</p>
          <p>2026-12-18 · CNN-S 선명화 기본 강도를 100%로 변경했습니다.</p>
          <p>
            2026-12-18 · 생성 이력에 카드 갤러리, 파일명·ID 검색과 축소 전후 팔레트 상세보기를 추가했습니다.
          </p>
          <p>2026-12-18 · 입력 팔레트 자동 추출, 색상표와 축소 전 공통 여백 정리를 추가했습니다.</p>
          <p>
            2026-12-18 · 작업 단계 이동, 확대 화면 동시 스크롤, 이전·다음 프레임 이동과 입력 설정 변경 취소를
            추가했습니다.
          </p>
          <p>2026-12-18 · 원본 그림자 인덱스를 이용한 발바닥 그림자 제거 옵션을 추가했습니다.</p>
          <p>
            2026-12-18 · 목표 프레임 크기, 축소 후 팔레트 재최적화와 고립 픽셀 제거, 축소 전후 생성 이력을
            추가했습니다.
          </p>
          <p>2026-12-18 · 외곽 허용치 기본값을 13으로 올려 전체 허용치 10에서 외곽 탐색을 활성화했습니다.</p>
          <p>2026-12-18 · 외곽 탐색 깊이 기본값을 3픽셀에서 5픽셀로 늘렸습니다.</p>
          <p>2026-12-18 · 머리카락 외곽 색상 보정을 추가하고 외곽 허용치 기본값을 10으로 낮췄습니다.</p>
          <p>2026-12-18 · 전체 허용치 10, 외곽 허용치 20, 탐색 깊이 3픽셀을 기본값으로 적용했습니다.</p>
          <p>2026-12-18 · 흰색 허용치를 13에서 16으로 넓히고 다른 배경색과 분리했습니다.</p>
          <p>2026-12-18 · 시트 전체 변환과 통합 마스크 편집을 추가했습니다.</p>
          <p>
            2026-12-18 · 전체 유사색 자동 마스크, 외곽 밝은 점 정리와 프레임별 마스크 지우개를 추가했습니다.
          </p>
          <p>2026-12-18 · CNN-S, 공통 팔레트, 고립 픽셀 제거, 배경색 선택과 시트 저장을 추가했습니다.</p>
        </details>
      </div>

      <nav className="generator-section-navigation" aria-label="팔레트 작업 이동">
        {[
          [inputCardRef, "시트 입력"],
          ...(convertedSheetData
            ? [
                [editCardRef, "마스크 편집"],
                [exportCardRef, "다운로드"],
              ]
            : []),
          [resizeCardRef, "프레임 축소"],
          [historyCardRef, "생성 이력"],
        ].map(([ref, label]) => (
          <button key={label} onClick={() => focusPaletteSection(ref)}>
            {label}
          </button>
        ))}
      </nav>
      <PaletteSection title="시트와 팔레트" cardRef={inputCardRef} summary={inputSummary}>
        <fieldset className="ui-control-panel" disabled={isSheetBusy}>
          <legend>원본 PNG</legend>
          <div className="palette-actions">
            <input
              ref={fileInputRef}
              aria-label="PNG 시트"
              type="file"
              accept="image/png"
              onChange={(event) => {
                chooseSheet(event.target.files[0]);
                event.target.value = "";
              }}
            />
            {sheetSourceFile && (
              <span>
                {sheetSourceFile.name} · {sheetSourceFile.canvas.width} × {sheetSourceFile.canvas.height}px
              </span>
            )}
          </div>
          {pendingSource && (
            <ReviewLayout label="원본 교체 확인">
              <p>
                {sheetSourceFile.name} → {pendingSource.name}
              </p>
              <p>원본을 교체하면 저장하지 않은 마스크 보정과 팔레트 변경이 사라집니다.</p>
              <ReviewActions>
                <button
                  type="button"
                  autoFocus
                  onClick={() => {
                    setPendingSource(null);
                    fileInputRef.current?.focus();
                  }}
                >
                  취소
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setPendingSource(null);
                    fileInputRef.current?.focus();
                    loadSheetFile(pendingSource);
                  }}
                >
                  원본 교체
                </button>
              </ReviewActions>
            </ReviewLayout>
          )}
          <div className="ui-action-row ui-field-row">
            {[
              ["columnCountValue", "열", sheetSourceFile?.canvas.width],
              ["rowCountValue", "행", sheetSourceFile?.canvas.height],
            ].map(([key, label, side]) => {
              const value = sheetProcessSettings[key];
              const problem =
                side && side % value
                  ? (label === "열" ? "가로" : "세로") + " " + side + "px을 나누어떨어지게 입력하세요."
                  : columns * rows > 256
                    ? "열 × 행이 256 이하가 되도록 줄이세요."
                    : "";
              return (
                <PaletteIntegerField
                  key={key}
                  label={label}
                  value={value}
                  min={1}
                  max={256}
                  problem={problem}
                  onChange={(number) => updateSheetSettings({ [key]: number })}
                />
              );
            })}
          </div>
          <div className="ui-action-row ui-field-row">
            <SegmentedControl
              label="처리 단위"
              value={sheetProcessSettings.processWholeSheet ? previewMode.sheet : previewMode.frame}
              options={[
                { value: previewMode.frame, label: "프레임별" },
                { value: previewMode.sheet, label: "시트 전체" },
              ]}
              onChange={(mode) => updateSheetSettings({ processWholeSheet: mode === previewMode.sheet })}
            />
            <label>
              CNN-S{" "}
              <select
                value={sheetProcessSettings.restoreStrengthPercent}
                onChange={(strengthChangeEvent) =>
                  updateSheetSettings({ restoreStrengthPercent: Number(strengthChangeEvent.target.value) })
                }
              >
                {[0, 25, 50, 75, 100].map((restoreStrengthValue) => (
                  <option key={restoreStrengthValue} value={restoreStrengthValue}>
                    {restoreStrengthValue}%
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="ui-option-grid" role="group" aria-label="변환 옵션">
            <label>
              <input
                type="checkbox"
                checked={sheetProcessSettings.removeIsolatedPixels}
                onChange={(cleanupToggleEvent) =>
                  updateSheetSettings({ removeIsolatedPixels: cleanupToggleEvent.target.checked })
                }
              />{" "}
              고립 픽셀 제거
            </label>
            <label title="흰 배경과 비슷한 밝은 검날을 원본에서 찾아 자동 배경 제거와 외곽 정리에서 보호합니다.">
              <input type="checkbox" checked={sheetProcessSettings.protectBlade}
                onChange={(event) => updateSheetSettings({ protectBlade: event.target.checked })}
              />{" "}
              밝은 검날 보호
            </label>
          </div>
          {sheetSourceFile && (
            <div id="palette-grid-feedback">
              {layoutError ? (
                <p role="alert">{layoutError}</p>
              ) : (
                <PaletteInputGrid source={sheetSourceFile.canvas} columns={columns} rows={rows} />
              )}
            </div>
          )}
          {sheetSourceFile && inputPalette ? (
            <>
              <div className="palette-actions">
                <strong>
                  {sheetProcessSettings.paletteSourceText === sheetSourceFile.autoPaletteText
                    ? "자동 추출"
                    : "직접 지정"}{" "}
                  · {inputPalette.length}색
                </strong>
                {sheetProcessSettings.paletteSourceText !== sheetSourceFile.autoPaletteText && (
                  <button
                    onClick={() =>
                      updateSheetSettings({ paletteSourceText: sheetSourceFile.autoPaletteText })
                    }
                  >
                    자동 팔레트 복원
                  </button>
                )}
              </div>
              <div className="palette-strip" aria-hidden="true">
                {inputPalette.map((hex) => (
                  <span key={hex} style={{ backgroundColor: "#" + hex }} />
                ))}
              </div>
              <details className="palette-options">
                <summary>색상표 · HEX 값 보기</summary>
                <SpriteColorPalette label="입력 팔레트" colors={inputPalette} />
              </details>
            </>
          ) : sheetSourceFile ? (
            <p role="alert">중복 없이 6자리 HEX 색상 1~255개를 입력하세요.</p>
          ) : (
            <small>PNG를 선택하면 전체 시트에서 최대 64색을 자동 추출합니다.</small>
          )}
          <details>
            <summary>팔레트 편집 · HEX 또는 TXT 파일 가져오기</summary>
            <textarea
              rows="5"
              aria-label="HEX 색상 목록"
              value={sheetProcessSettings.paletteSourceText}
              onChange={(paletteChangeEvent) =>
                updateSheetSettings({ paletteSourceText: paletteChangeEvent.target.value })
              }
            />
            <div className="palette-actions">
              <label>
                팔레트 파일 (HEX, TXT)
                <input
                  type="file"
                  aria-label="팔레트 파일 (HEX, TXT)"
                  accept=".hex,.txt"
                  onChange={(paletteFileEvent) => {
                    const selectedPaletteFile = paletteFileEvent.target.files[0];
                    if (selectedPaletteFile)
                      runSheetOperation(async (signal) => {
                        const importedPaletteText = await selectedPaletteFile.text();
                        signal.throwIfAborted();
                        parseSpritePalette(importedPaletteText);
                        updateSheetSettings({ paletteSourceText: importedPaletteText });
                      });
                    paletteFileEvent.target.value = "";
                  }}
                />
              </label>
              <button
                onClick={() => {
                  updateSheetSettings({ paletteSourceText: defaultSpritePalette });
                }}
              >
                라이트아머 64색 사용
              </button>
            </div>
          </details>
        </fieldset>

        {convertedSheetData && <small>새 PNG를 불러오거나 다시 변환하면 수동 보정이 초기화됩니다.</small>}
        {hasPendingSettings && (
          <div className="palette-actions">
            <span role="status">
              변경한 설정은 다시 변환한 뒤 적용됩니다. 다운로드와 축소에는 기존 결과를 사용합니다.
            </span>
            <button
              disabled={isSheetBusy}
              onClick={() =>
                updateSheetSettings(
                  Object.fromEntries(
                    Object.keys(initialSheetSettings).map((key) => [key, convertedSheetData[key]]),
                  ),
                )
              }
            >
              변경 취소
            </button>
          </div>
        )}
        <div className="palette-actions generation-review-actions">
          <button
            data-variant="primary"
            disabled={isSheetBusy || !sheetSourceFile || !inputPalette || !!layoutError}
            onClick={convertSelectedSheet}
          >
            {convertedSheetData ? "다시 변환" : "시트 변환"}
          </button>
          {!sheetSourceFile ? (
            <span>먼저 PNG 시트를 선택하세요.</span>
          ) : layoutError ? (
            <span>열과 행을 확인하세요.</span>
          ) : !inputPalette ? (
            <span>팔레트에 유효한 HEX 색상을 입력하세요.</span>
          ) : (
            convertedSheetData && <small>다시 변환하면 수동 보정이 초기화됩니다.</small>
          )}
        </div>
        {operationRegion === paletteOperationRegions.input && operationFeedback}
      </PaletteSection>
      {openingMask && (
        <PaletteSection
          title="마스크 편집 준비"
          summary={pageErrorMessage ? "불러오기 실패" : processingStatusText}
          cardRef={loadingCardRef}
        >
          {operationFeedback}
          <button onClick={() => focusPaletteSection(historyCardRef)}>생성 이력으로 이동</button>
        </PaletteSection>
      )}
      {convertedSheetData && (
        <>
          <PaletteSection
            title="배경 제거와 마스크 편집"
            cardRef={editCardRef}
            summary={
              convertedSheetData.colorHexValues.length +
              "색 · CNN-S " +
              convertedSheetData.restoreStrengthPercent +
              "%"
            }
            onOpenChange={(open) => {
              if (!open) setPlaybackRunning(false);
            }}
          >
            <div className="palette-actions">
              <strong>{sheetSourceFile.name}</strong>
              {convertedSheetData.historyId && <small>원본 이력 · {convertedSheetData.historyId}</small>}
            </div>
            <div className="sprite-wand-panel" inert={isSheetBusy}>
              {wandControlPanel}
              {!wandToolActive && !brushEvents && (
                <>
                  <SegmentedControl
                    label="색상표에서 지정할 역할"
                    value={activeColorRole}
                    options={Object.entries(colorRoleLabels).map(([value, label]) => ({ value, label }))}
                    onChange={setActiveColorRole}
                  />
                  <div className="palette-actions">
                    <button
                      disabled={isSheetBusy}
                      onClick={() => {
                        setPaletteColorRoles(
                          Object.fromEntries(
                            convertedSheetData.colorHexValues.map((colorHexToken) => [colorHexToken, colorRole.keep]),
                          ),
                        );
                        setLastPickedColor("");
                      }}
                    >
                      모두 유지
                    </button>
                    <button
                      disabled={isSheetBusy}
                      onClick={() => {
                        setPaletteColorRoles(defaultColorRoles);
                        setLastPickedColor("");
                      }}
                    >
                      기본 역할 복원
                    </button>
                  </div>
                  <p>
                    색상표 변경은 전체 프레임에 적용됩니다.{" "}
                    {lastPickedColor && (
                      <strong>
                        #{lastPickedColor} · {colorRoleLabels[paletteColorRoles[lastPickedColor]]}
                      </strong>
                    )}
                  </p>
                  <details className="palette-options">
                    <summary>{convertedSheetData.colorHexValues.length}색 · 시트 전체 픽셀 수</summary>
                    <SpriteColorPalette
                      colors={convertedSheetData.colorHexValues}
                      label="색상별 역할과 픽셀 수"
                      selected={lastPickedColor}
                      onSelect={assignPaletteRole}
                      describe={(hex, index) => (
                        <>
                          {effectiveColorRoles[hex] !== paletteColorRoles[hex]
                            ? "유사 배경"
                            : (colorRoleLabels[paletteColorRoles[hex]] ?? "자동")}{" "}
                          · {convertedSheetData.paletteUsageCounts[index + 1].toLocaleString()}
                        </>
                      )}
                    />
                  </details>
                </>
              )}
              {totalFrameCount > 1 ? (
                <PalettePlayback
                  frame={currentFrameIndex}
                  count={totalFrameCount}
                  rate={playbackFrameRate}
                  playing={isPlaybackRunning}
                  onRate={setPlaybackFrameRate}
                  onFrame={setCurrentFrameIndex}
                  onPlaying={changePlayback}
                />
              ) : (
                <span>
                  {convertedSheetData.processWholeSheet
                    ? `시트 전체 · ${convertedSheetData.columnCountValue * convertedSheetData.rowCountValue}프레임`
                    : "단일 프레임"}
                </span>
              )}
              <div className="palette-actions" role="group" aria-label="마스크 확대 및 축소">
                <button
                  aria-label="축소"
                  title="최소 12.5%까지 축소"
                  disabled={previewZoomFactor === zoomSteps[0]}
                  onClick={() => changeZoom(zoomAction.out)}
                >
                  −
                </button>
                <select
                  aria-label="편집 배율"
                  value={previewZoomFactor}
                  onChange={(e) => changeZoom(e.target.value)}
                >
                  <option value={0}>맞춤</option>
                  {zoomSteps.map((step) => (
                    <option key={step} value={step}>
                      {step * 100}%
                    </option>
                  ))}
                </select>
                <button
                  aria-label="확대"
                  title="최대 1,600%까지 확대"
                  disabled={previewZoomFactor === zoomSteps.at(-1)}
                  onClick={() => changeZoom(zoomAction.in)}
                >
                  ＋
                </button>
                <button onClick={() => changeZoom(0)}>화면 맞춤</button>{" "}
              </div>
              <SegmentedControl
                label="미리보기 배경"
                value={previewBackgroundTone}
                onChange={setPreviewBackgroundTone}
                options={[
                  { value: previewTone.grid, label: "체크무늬" },
                  { value: previewTone.dark, label: "어둡게" },
                  { value: previewTone.light, label: "흰색" },
                ]}
              />
              <SegmentedControl
                label="비교 대상"
                value={selectedViewName}
                onChange={setSelectedViewName}
                options={Object.entries(paletteViewNames)
                  .filter(([key]) => key !== paletteView.palette)
                  .map(([value, label]) => ({ value, label }))}
              />
              <div className="palette-previews">
                <div>
                  <strong>
                    {paletteViewNames[selectedViewName]} · {frameWidthPixels} × {frameHeightPixels}
                  </strong>
                  <div
                    className="palette-stage"
                    onScroll={syncPreviewScroll}
                    data-tone={previewBackgroundTone}
                  >
                    <canvas
                      style={
                        brushEvents
                          ? { ...previewCanvasStyle, touchAction: "none", cursor: "crosshair" }
                          : previewCanvasStyle
                      }
                      ref={outputPreviewCanvas}
                      width={frameWidthPixels}
                      height={frameHeightPixels}
                      onClick={brushEvents ? undefined : pickFrameColor}
                      {...brushEvents}
                      aria-label="비교 프레임"
                    />
                  </div>
                </div>
                <div>
                  <strong>
                    팔레트 적용 · {frameWidthPixels} × {frameHeightPixels}
                  </strong>
                  <div
                    className="palette-stage"
                    onScroll={syncPreviewScroll}
                    data-tone={previewBackgroundTone}
                  >
                    <canvas
                      style={
                        brushEvents
                          ? { ...previewCanvasStyle, touchAction: "none", cursor: "crosshair" }
                          : previewCanvasStyle
                      }
                      ref={inputPreviewCanvas}
                      width={frameWidthPixels}
                      height={frameHeightPixels}
                      onClick={brushEvents ? undefined : pickFrameColor}
                      {...brushEvents}
                      aria-label="팔레트 적용 프레임"
                    />
                  </div>
                </div>
              </div>
            </div>
            <div className="palette-actions">
              <button data-variant="primary" disabled={isSheetBusy} onClick={openCurrentResize}>
                축소 및 저장으로 이동
              </button>
              <button onClick={() => focusPaletteSection(historyCardRef)}>생성 이력</button>
              <small>축소하면 현재 편집 결과가 새 이력으로 저장됩니다.</small>
            </div>
            <details className="palette-options">
              <summary>
                자동 보정 · {maskModeNames[backgroundSelectionMode]} · 눈 보호{" "}
                {maskEditSettings.protectFaceEyes ? "켜짐" : "꺼짐"} · 그림자 제거{" "}
                {maskEditSettings.removeFootShadows ? "켜짐" : "꺼짐"}
              </summary>
              <div className="sprite-wand-panel" inert={isSheetBusy}>
                <div className="palette-actions">
                  <label>
                    제거 범위{" "}
                    <select
                      disabled={isSheetBusy}
                      value={backgroundSelectionMode}
                      onChange={(maskChangeEvent) => setBackgroundSelectionMode(maskChangeEvent.target.value)}
                    >
                      {Object.entries(maskModeNames).map(([maskModeKey, maskModeLabel]) => (
                        <option key={maskModeKey} value={maskModeKey}>
                          {maskModeLabel}
                        </option>
                      ))}
                    </select>
                  </label>
                  {backgroundSelectionMode === maskMode.similar && (
                    <>
                      {maskSliders.map(({key: settingFieldKey, label, max, unit}) => (
                        <label key={settingFieldKey}>
                          {label} {maskSearchSettings[settingFieldKey]}
                          {unit}
                          <input
                            type="range"
                            min="0"
                            max={max}
                            value={maskSearchSettings[settingFieldKey]}
                            disabled={isSheetBusy}
                            onChange={(sliderChangeEvent) =>
                              setMaskSearchSettings({
                                ...maskSearchSettings,
                                [settingFieldKey]: Number(sliderChangeEvent.target.value),
                              })
                            }
                          />
                        </label>
                      ))}
                      <button
                        disabled={isSheetBusy}
                        onClick={() => setMaskSearchSettings(defaultMaskSettings)}
                      >
                        탐색 기본값 복원
                      </button>
                    </>
                  )}
                </div>
                {backgroundSelectionMode === maskMode.similar && (
                  <small>
                    {outlineTolerance <= globalTolerance
                      ? "외곽 탐색 꺼짐 · 외곽 허용치를 전체 허용치보다 높이세요."
                      : outlineDepth === 0
                        ? "외곽 탐색 꺼짐 · 탐색 깊이를 1픽셀 이상으로 설정하세요."
                        : `바깥 배경부터 상하좌우로 최대 ${outlineDepth}픽셀을 탐색합니다.`}{" "}
                    전체 배경색{" "}
                    {
                      convertedSheetData.colorHexValues.filter(
                        (colorHexToken) => effectiveColorRoles[colorHexToken] === colorRole.background,
                      ).length
                    }
                    개 · 눈 보호와 직접 지정한 유지 색상 우선
                  </small>
                )}
                {automaticMaskPanel}
              </div>
            </details>
          </PaletteSection>
          <PaletteSection
            title="원본 크기 다운로드"
            cardRef={exportCardRef}
            defaultOpen={false}
            summary={
              (operationRegion === paletteOperationRegions.export && (pageErrorMessage ? "다운로드 실패" : processingStatusText)) ||
              "PNG · HEX"
            }
          >
            <label>
              컬러키{" "}
              <input
                type="color"
                disabled={isSheetBusy}
                value={"#" + keyColorHex}
                onChange={(keyChangeEvent) =>
                  setKeyColorHex(keyChangeEvent.target.value.slice(1).toUpperCase())
                }
              />
            </label>
            {hasKeyConflict && <p role="alert">팔레트에 없는 컬러키를 골라 주세요.</p>}
            <div className="palette-actions">
              {[paletteView.transparent, paletteView.mask, paletteView.key, paletteView.palette].map((exportViewName) => (
                <button
                  key={exportViewName}
                  disabled={isSheetBusy || (exportViewName === paletteView.key && hasKeyConflict)}
                  onClick={() => exportProcessedSheet(exportViewName)}
                >
                  {paletteViewNames[exportViewName]} PNG
                </button>
              ))}
              <button
                onClick={() =>
                  downloadPaletteFile(
                    new Blob([convertedSheetData.colorHexValues.join("\n")], { type: "text/plain" }),
                    outputBaseName + ".hex",
                  )
                }
              >
                팔레트 HEX
              </button>
            </div>

            {operationRegion === paletteOperationRegions.export && operationFeedback}
          </PaletteSection>
        </>
      )}
      <SpriteResizeHistory
        selectedHistoryId={selectedHistoryId}
        setSelectedHistoryId={setSelectedHistoryId}
        showMaskEditor={() => focusPaletteSection(editCardRef)}
        editHistoryMask={editHistoryMask}
        convertedSheetData={convertedSheetData}
        currentSheetInput={
          convertedSheetData && {
            file: sheetSourceFile.file,
            size: [sheetSourceFile.canvas.width, sheetSourceFile.canvas.height],
            settings: {
              name: sheetSourceFile.name,
              columns: convertedSheetData.columnCountValue,
              rows: convertedSheetData.rowCountValue,
              sourcePalette: convertedSheetData.colorHexValues,
              processing: {
                ...convertedSheetData.previousProcessing,
                ...(convertedSheetData.historyId
                  ? { parentId: convertedSheetData.historyId, maskEdited: true }
                  : {}),
                ...maskEditSettings,
                ...maskSearchSettings,
                backgroundSelectionMode,
                paletteColorRoles,
                restoreStrengthPercent: convertedSheetData.restoreStrengthPercent,
                processWholeSheet: convertedSheetData.processWholeSheet,
                removeIsolatedPixels: convertedSheetData.removeIsolatedPixels,
                protectBlade: convertedSheetData.protectBlade,
                backgroundMask: convertedSheetData.protectBlade
                  ? { ...bladeMaskSettings, bladeInterior: PRESERVE_BLADE, bladeSource: ORIGINAL_BLADE_SOURCE }
                  : convertedSheetData.previousProcessing?.backgroundMask,
              },
            },
            render: (signal) => renderOutputSheet(paletteView.transparent, signal),
          }
        }
        runSheetOperation={runSheetOperation}
        {...{ resizeCardRef, historyCardRef, operationFeedback, operationRegion }}
        setProcessingStatusText={setProcessingStatusText}
        processingStatusText={processingStatusText}
        operationFailed={Boolean(pageErrorMessage)}
        downloadPaletteFile={downloadPaletteFile}
      />
    </article>
  );
}
