import { paletteOperationRegions } from "./paletteOperationRegions.mjs";
import {managementCommandIds, managementServiceIds} from "../../../managementIds.mjs";
import PaletteIntegerField from "./PaletteIntegerField.jsx";
import { ReviewLayout, ReviewActions } from "../../../ReviewLayout.jsx";
import HistoryCleanup from "../../../HistoryCleanup.jsx";
import { focusGeneratorRegion } from "../../../GeneratorSectionNavigation.jsx";
import PaletteSheetPreview from "./PaletteSheetPreview.jsx";
import SpriteColorPalette from "./SpriteColorPalette";
import PaletteSection, { focusPaletteSection } from "./PaletteSection";
import PaletteHistoryGallery from "./PaletteHistoryGallery.jsx";
import React, { useState, useEffect } from "react";
import { managementCommand } from "../../../managementCommand.js";
import { resizePaletteSheet, validateResizeLayout } from "./resizePaletteSheet.mjs";

const targetFrameSizes = [128, 256, 384, 512];

function encodeSheetFile(sourceFileBlob) {
  return new Promise((resolveFileData, rejectFileRead) => {
    const sheetFileReader = new FileReader();
    sheetFileReader.onload = () => resolveFileData(sheetFileReader.result.split(",")[1]);
    sheetFileReader.onerror = () => rejectFileRead(Error("시트를 읽을 수 없습니다."));
    sheetFileReader.readAsDataURL(sourceFileBlob);
  });
}
function downloadSheetImage(encodedImageBytes, outputFileName) {
  const downloadAnchorElement = document.createElement("a");
  downloadAnchorElement.href = "data:image/png;base64," + encodedImageBytes;
  downloadAnchorElement.download = outputFileName;
  downloadAnchorElement.click();
}
async function readHistoryImage(historyRecordId, imageFieldName, signal) {
  const { png } = await managementCommand(
    managementServiceIds.characterAnimation,
    managementCommandIds.paletteLoad,
    { id: historyRecordId, image: imageFieldName },
    { signal },
  );
  return png;
}
async function decodeHistoryImage(encodedImageBytes) {
  const sourceSheetImage = new Image();
  sourceSheetImage.src = "data:image/png;base64," + encodedImageBytes;
  await sourceSheetImage.decode();
  const sourceSheetCanvas = document.createElement("canvas");
  sourceSheetCanvas.width = sourceSheetImage.naturalWidth;
  sourceSheetCanvas.height = sourceSheetImage.naturalHeight;
  const sourcePixelContext = sourceSheetCanvas.getContext("2d");
  sourcePixelContext.drawImage(sourceSheetImage, 0, 0);
  return sourcePixelContext.getImageData(0, 0, sourceSheetCanvas.width, sourceSheetCanvas.height);
}

export default function SpriteResizeHistory({
  selectedHistoryId,
  setSelectedHistoryId,
  editHistoryMask,
  showMaskEditor,
  convertedSheetData,
  currentSheetInput,
  runSheetOperation,
  resizeCardRef,
  historyCardRef,
  operationRegion,
  operationFeedback,
  operationFailed,
  setProcessingStatusText,
  processingStatusText,
  downloadPaletteFile,
}) {
  const [resizeOptionsValue, setResizeOptionsValue] = useState({
    margin: 2,
    width: 256,
    height: 256,
    optimize: true,
    cleanup: true,
  });

  const [loadingHistory, setLoadingHistory] = useState(true);
  const [historyRecordList, setHistoryRecordList] = useState([]);

  const previewSequence = React.useRef(0);
  const [resultPreviewData, setResultPreviewData] = useState(null);
  const [historyErrorMessage, setHistoryErrorMessage] = useState("");
  const [historyReloadIndex, setHistoryReloadIndex] = useState(0);
  const [saveError, setSaveError] = useState("");
  useEffect(() => {
    setSelectedHistoryId("");
  }, [convertedSheetData, setSelectedHistoryId]);
  const selectedHistoryRecord = historyRecordList.find((record) => record.id === selectedHistoryId);
  const activeSourceSettings = selectedHistoryRecord?.settings ?? currentSheetInput?.settings;
  const sourceSheetSize = selectedHistoryRecord?.original ?? currentSheetInput?.size;
  const { margin, ...resizeFields } = resizeOptionsValue;
  const resizeOutputSettings = {
    ...activeSourceSettings,
    ...resizeFields,
    processing: { ...activeSourceSettings?.processing, margin },
  };
  const { width, height, columns, rows } = resizeOutputSettings;
  const [savingMarker, setSavingMarker] = useState(false);
  async function updatePaletteMarker(id, marked) {
    setSavingMarker(true);
    try {
      const result = await managementCommand(managementServiceIds.characterAnimation, managementCommandIds.paletteMarker, { id, marked });
      if (result.id !== id || result.marked !== marked) throw Error("마커 저장을 확인하지 못했습니다.");
      setHistoryRecordList((items) => items.map((item) => (item.id === id ? { ...item, marked } : item)));
    } finally {
      setSavingMarker(false);
    }
  }
  const [deletingHistory, setDeletingHistory] = useState(false);
  const isSheetBusy = Boolean(processingStatusText) || deletingHistory || savingMarker;
  async function deleteHistoryRecord(id) {
    setDeletingHistory(true);
    try {
      const result = await managementCommand(managementServiceIds.characterAnimation, managementCommandIds.paletteDelete, { id, confirm: true });
      if (result.deleted !== id) throw Error("삭제 결과를 확인하지 못했습니다. 이력을 새로고침하세요.");
      setHistoryRecordList((items) => items.filter((item) => item.id !== id));
      setSelectedHistoryId((current) => (current === id ? "" : current));
      setResultPreviewData((current) => (current?.id === id ? null : current));
    } finally {
      setDeletingHistory(false);
    }
  }
  let resizeValidationMessage = "";
  if (!targetFrameSizes.includes(width) || !targetFrameSizes.includes(height)) {
    resizeValidationMessage = "이력의 크기가 선택 범위에 없습니다. 목표 너비와 높이를 확인해 주세요.";
  } else if (sourceSheetSize) {
    try {
      validateResizeLayout(...sourceSheetSize, resizeOutputSettings);
    } catch (validationErrorValue) {
      resizeValidationMessage = validationErrorValue.message;
    }
  }
  useEffect(() => {
    setLoadingHistory(true);
    const historyLoadController = new AbortController();
    managementCommand(managementServiceIds.characterAnimation, managementCommandIds.paletteHistory, {}, { signal: historyLoadController.signal })
      .then(({ items }) => {
        if (!historyLoadController.signal.aborted) {
          setHistoryRecordList(items);
          setHistoryErrorMessage("");
        }
      })
      .catch((error) => {
        if (!historyLoadController.signal.aborted) setHistoryErrorMessage(error.message);
      })
      .finally(() => {
        if (!historyLoadController.signal.aborted) setLoadingHistory(false);
      });
    return () => historyLoadController.abort();
  }, [historyReloadIndex]);
  // 다른 창이나 배치에서 등록한 결과도 검색·선택 상태를 유지하며 반영한다.
  useEffect(() => {
    if (loadingHistory || isSheetBusy) return;
    const controller = new AbortController();
    const { signal } = controller;
    let checking = false;
    async function checkNewHistory() {
      if (checking || document.hidden || signal.aborted) return;
      checking = true;
      try {
        const { items, total } = await managementCommand(
          managementServiceIds.characterAnimation,
          managementCommandIds.paletteHistory,
          { limit: 1 },
          { signal },
        );
        if (
          signal.aborted ||
          (total === historyRecordList.length && items[0]?.id === historyRecordList[0]?.id)
        )
          return;
        const latest = await managementCommand(managementServiceIds.characterAnimation, managementCommandIds.paletteHistory, {}, { signal });
        if (!signal.aborted) setHistoryRecordList(latest.items);
      } catch {
        // 일시적인 연결 실패는 기존 목록을 유지하고 다음 주기에 다시 확인한다.
      } finally {
        checking = false;
      }
    }
    const timer = setInterval(checkNewHistory, 10000);
    window.addEventListener("focus", checkNewHistory);
    document.addEventListener("visibilitychange", checkNewHistory);
    return () => {
      controller.abort();
      clearInterval(timer);
      window.removeEventListener("focus", checkNewHistory);
      document.removeEventListener("visibilitychange", checkNewHistory);
    };
  }, [loadingHistory, isSheetBusy, historyRecordList]);
  function updateResizeOption(updatedFieldValues) {
    setResizeOptionsValue((previousSettings) => ({ ...previousSettings, ...updatedFieldValues }));
  }
  function openHistoryEditor(record) {
    if (record.id === convertedSheetData?.historyId) return showMaskEditor();
    if (convertedSheetData) return setPendingMaskRecord(record);
    loadHistoryEditor(record);
  }
  const [pendingMaskRecord, setPendingMaskRecord] = useState(null);
  const confirmationRef = React.useRef(null);
  React.useLayoutEffect(() => {
    if (pendingMaskRecord) focusGeneratorRegion(confirmationRef.current);
  }, [pendingMaskRecord]);
  function loadHistoryEditor(record) {
    setPendingMaskRecord(null);
    runSheetOperation(async (signal) => {
      setProcessingStatusText("원본과 축소 전 마스크 불러오는 중");
      const { id, settings } = record;
      const raw = await readHistoryImage(id, "source", signal);
      signal.throwIfAborted();
      const decoded = atob(raw);
      const bytes = new Uint8Array(decoded.length);
      for (let i = 0; i < decoded.length; i++) bytes[i] = decoded.charCodeAt(i);
      const file = new File([bytes], settings.name, { type: "image/png" });
      const before = await decodeHistoryImage(await readHistoryImage(id, "before", signal));
      signal.throwIfAborted();
      await editHistoryMask(record, file, before, signal);
      setSelectedHistoryId("");
      updateResizeOption({
        width: settings.width,
        height: settings.height,
        optimize: settings.optimize ?? true,
        cleanup: settings.cleanup ?? true,
        margin: settings.processing?.margin ?? 2,
      });
    }, paletteOperationRegions.mask);
  }
  function generateReducedSheet() {
    runSheetOperation(async (signal) => {
      const yieldProgressUpdate = async (message) => {
        setProcessingStatusText(message);
        await new Promise((resolve) => setTimeout(resolve, 0));
        signal.throwIfAborted();
      };
      let source, before, sourceImageData;
      if (selectedHistoryRecord) {
        await yieldProgressUpdate("축소 전 시트 불러오는 중");
        source = await readHistoryImage(selectedHistoryId, "source", signal);
        before = await readHistoryImage(selectedHistoryId, "before", signal);
        sourceImageData = await decodeHistoryImage(before);
      } else {
        const sheetOutputCanvas = await currentSheetInput.render(signal);
        sourceImageData = sheetOutputCanvas.getContext("2d").getImageData(0, 0, ...sourceSheetSize);
        before = sheetOutputCanvas.toDataURL("image/png").split(",")[1];
        source = await encodeSheetFile(currentSheetInput.file);
      }
      const resizedOutputData = await resizePaletteSheet(
        sourceImageData,
        resizeOutputSettings,
        activeSourceSettings.sourcePalette,
        yieldProgressUpdate,
      );
      const finalSheetCanvas = document.createElement("canvas");
      finalSheetCanvas.width = resizedOutputData.width;
      finalSheetCanvas.height = resizedOutputData.height;
      finalSheetCanvas
        .getContext("2d")
        .putImageData(new ImageData(resizedOutputData.data, resizedOutputData.width), 0, 0);
      const result = finalSheetCanvas.toDataURL("image/png").split(",")[1];
      const settings = { ...resizeOutputSettings, palette: resizedOutputData.colorHexValues };
      const outputFileName = settings.name.replace(/\.png$/i, "") + "-" + width + "x" + height;
      const generatedPreviewData = { result, settings, outputFileName, previewId: ++previewSequence.current };
      setSaveError("");
      setResultPreviewData({ ...generatedPreviewData, saving: true });
      try {
        await yieldProgressUpdate("원본과 축소 전후 시트 저장 중");
        if (source.length + before.length + result.length > 89900000)
          throw Error("PNG 세 장의 인코딩 용량이 서버 한도를 넘습니다. 축소 시트 PNG를 직접 다운로드하세요.");
        const savedHistoryRecord = await managementCommand(
          managementServiceIds.characterAnimation,
          managementCommandIds.paletteSave,
          { source, before, result, settings },
          { signal },
        );
        setHistoryRecordList((previousRecords) => [savedHistoryRecord, ...previousRecords]);
        setResultPreviewData({ ...generatedPreviewData, id: savedHistoryRecord.id });
        setHistoryErrorMessage("");
      } catch (error) {
        setResultPreviewData(generatedPreviewData);
        setSaveError(
          "이력 저장을 확인하지 못했습니다. 이력을 새로고침하거나 아래에서 PNG를 다운로드하세요. " +
            error.message,
        );
      }
    }, paletteOperationRegions.resize);
  }
  function exportPaletteColors(paletteColorValues, downloadBaseName) {
    downloadPaletteFile(
      new Blob([paletteColorValues.join("\n") + "\n"], { type: "text/plain" }),
      downloadBaseName + ".hex",
    );
  }
  return (
    <>
      <PaletteSection
        title="프레임 축소"
        cardRef={resizeCardRef}
        summary={
          (operationRegion === paletteOperationRegions.resize && (operationFailed ? "축소 실패" : processingStatusText)) ||
          (resizeValidationMessage ? "크기 확인 필요" : width + " × " + height + "px · 프레임당")
        }
      >
        <fieldset disabled={isSheetBusy} className="palette-control-panel ui-control-panel">
          <legend>축소할 시트</legend>
          <label>
            입력{" "}
            <select
              style={{ maxWidth: "100%" }}
              value={selectedHistoryId}
              onChange={(event) => setSelectedHistoryId(event.target.value)}
            >
              <option value="">현재 편집 결과</option>
              {historyRecordList.map((record) => (
                <option key={record.id} value={record.id}>
                  {record.id} · {record.settings.name} · 축소 전
                </option>
              ))}
            </select>
          </label>
          {selectedHistoryRecord && convertedSheetData && (
            <div className="palette-actions">
              <strong>이력의 축소 전 시트를 사용합니다.</strong>
              <button type="button" onClick={() => setSelectedHistoryId("")}>
                현재 편집 결과 사용
              </button>
            </div>
          )}
          {sourceSheetSize ? (
            <p>
              {activeSourceSettings.name} · 프레임 {sourceSheetSize[0] / columns} ×{" "}
              {sourceSheetSize[1] / rows}px · {columns}열 {rows}행
            </p>
          ) : (
            <p>먼저 시트를 변환하거나 생성 이력에서 축소 전 시트를 선택하세요.</p>
          )}
          <div className="ui-action-row ui-field-row">
            <PaletteIntegerField
              label="축소 전 여백"
              unit="px"
              min={0}
              max={8192}
              value={margin}
              onChange={(nextMarginPixels) => updateResizeOption({ margin: nextMarginPixels })}
            />
            {[
              ["width", "목표 너비"],
              ["height", "목표 높이"],
            ].map(([targetSizeField, targetSizeLabel]) => (
              <label key={targetSizeField}>
                {targetSizeLabel}
                <select
                  value={resizeOptionsValue[targetSizeField]}
                  onChange={(sizeChangeEvent) =>
                    updateResizeOption({ [targetSizeField]: Number(sizeChangeEvent.target.value) })
                  }
                >
                  {!targetFrameSizes.includes(resizeOptionsValue[targetSizeField]) && (
                    <option disabled value={resizeOptionsValue[targetSizeField]}>
                      기존 {resizeOptionsValue[targetSizeField]}px · 다시 선택
                    </option>
                  )}
                  {targetFrameSizes.map((frameSizePixels) => (
                    <option key={frameSizePixels} value={frameSizePixels}>
                      {frameSizePixels}px
                    </option>
                  ))}
                </select>
              </label>
            ))}
          </div>
          <small>
            모든 프레임의 공통 영역을 같은 비율로 축소합니다. 축소 전 여백과 별도로 출력 셀의 상하좌우에 최소 2px의 투명 여백을 둡니다.
          </small>
          <div className="ui-option-grid" role="group" aria-label="축소 후 보정">
            <label>
              <input
                type="checkbox"
                checked={resizeOptionsValue.optimize}
                onChange={(event) => updateResizeOption({ optimize: event.target.checked })}
              />
              축소 후 팔레트 재최적화
            </label>
            <label>
              <input
                type="checkbox"
                checked={resizeOptionsValue.cleanup}
                onChange={(event) => updateResizeOption({ cleanup: event.target.checked })}
              />
              축소 후 고립 픽셀 제거
            </label>
          </div>
          <small>
            재최적화하면 모든 프레임에서 입력 팔레트 색 수 이내로 공통 팔레트를 만듭니다. 끄면 기존 팔레트를
            유지합니다. 고립 픽셀은 주변과 색 차이가 작은 경우에만 정리합니다.
          </small>
          {resizeValidationMessage ? (
            <p role="alert">{resizeValidationMessage}</p>
          ) : (
            sourceSheetSize && (
              <p>
                출력 시트 {width * columns} × {height * rows}px
              </p>
            )
          )}
          <div className="generation-review-actions">
            <button
              data-variant="primary"
              disabled={!sourceSheetSize || Boolean(resizeValidationMessage)}
              onClick={generateReducedSheet}
            >
              축소 생성 및 이력 저장
            </button>
            {convertedSheetData && (
              <button type="button" onClick={showMaskEditor}>
                마스크 편집으로 돌아가기
              </button>
            )}
          </div>
        </fieldset>
        <small>
          생성할 때마다 원본 PNG, 보정된 축소 전 투명 PNG, 축소 결과와 두 팔레트가 로컬 워크플로 서버에
          저장됩니다.
        </small>
        {operationRegion === paletteOperationRegions.resize && operationFeedback}
        {resultPreviewData && (
          <div className="ui-control-panel">
            <strong>
              생성 결과 · {resultPreviewData.settings.name} · {resultPreviewData.settings.width} ×{" "}
              {resultPreviewData.settings.height}px · {resultPreviewData.settings.palette.length}색
            </strong>
            <details className="palette-options">
              <summary>축소 결과 팔레트</summary>
              <SpriteColorPalette label="축소 결과 팔레트" colors={resultPreviewData.settings.palette} />
            </details>
            <p role="status">
              {resultPreviewData.id
                ? "이력 저장 완료 · " + resultPreviewData.id
                : resultPreviewData.saving
                  ? "저장 중"
                  : "이력 저장 미확인"}
            </p>
            {!resultPreviewData.id && saveError && <p role="alert">{saveError}</p>}
            <PaletteSheetPreview
              key={resultPreviewData.previewId}
              settings={resultPreviewData.settings}
              src={"data:image/png;base64," + resultPreviewData.result}
              alt="축소된 전체 투명 시트"
            />
            <div className="palette-actions">
              <button
                onClick={() =>
                  downloadSheetImage(resultPreviewData.result, resultPreviewData.outputFileName + ".png")
                }
              >
                축소 시트 PNG
              </button>
              <button
                onClick={() =>
                  exportPaletteColors(resultPreviewData.settings.palette, resultPreviewData.outputFileName)
                }
              >
                출력 팔레트 HEX
              </button>
            </div>
          </div>
        )}
      </PaletteSection>
      <PaletteSection
        title="생성 이력"
        cardRef={historyCardRef}
        summary={
          loadingHistory
            ? "불러오는 중"
            : historyErrorMessage
              ? "이력 확인 필요"
              : historyRecordList.length + "건"
        }
      >
        {operationRegion === paletteOperationRegions.history && operationFeedback}
        {pendingMaskRecord && (
          <ReviewLayout ref={confirmationRef} label="편집 시트 변경">
            <p>
              {pendingMaskRecord.settings.name} · {pendingMaskRecord.id} 마스크를 열면 저장하지 않은 현재 편집
              내용이 사라집니다.
            </p>
            <ReviewActions>
              <button onClick={() => setPendingMaskRecord(null)}>취소</button>
              <button disabled={isSheetBusy} onClick={() => loadHistoryEditor(pendingMaskRecord)}>
                편집 시트 변경
              </button>
            </ReviewActions>
          </ReviewLayout>
        )}
        <HistoryCleanup
          service="character-animation"
          title="생성 이력 전체 삭제"
          scopeLabel="스프라이트 팔레트"
          resetCommand="palette-reset"
          allowSelected={false}
          blockedReason={
            isSheetBusy || loadingHistory ? "진행 중인 작업이나 이력 조회가 끝난 뒤 삭제하세요." : ""
          }
          onResetComplete={(jobs) => {
            const ids = new Set(jobs.map((job) => job.id));
            setHistoryRecordList((items) => items.filter((item) => !ids.has(item.id)));
            setSelectedHistoryId((id) => (ids.has(id) ? "" : id));
            setResultPreviewData((result) => (ids.has(result?.id) ? null : result));
            setPendingMaskRecord((record) => (ids.has(record?.id) ? null : record));
            setHistoryReloadIndex((value) => value + 1);
          }}
        />
        <PaletteHistoryGallery
          editingId={convertedSheetData?.historyId}
          onEditMask={openHistoryEditor}
          onMarker={updatePaletteMarker}
          onDelete={deleteHistoryRecord}
          records={historyRecordList}
          load={readHistoryImage}
          loading={loadingHistory}
          busy={isSheetBusy}
          error={historyErrorMessage}
          refresh={() => setHistoryReloadIndex((value) => value + 1)}
        >
          {({ id, original, settings }) => (
            <>
              <p>
                {settings.processing?.margin != null && `공통 여백 ${settings.processing.margin}px · `}축소 전{" "}
                {original.join(" × ")}px · {settings.columns}열 {settings.rows}행 · 팔레트{" "}
                {(settings.optimize ?? true) ? "재최적화" : "유지"} · 고립 픽셀 제거{" "}
                {(settings.cleanup ?? true) ? "켬" : "끔"}
                {typeof settings.processing?.removeFootShadows === "boolean" &&
                  ` · 발바닥 그림자 제거 ${settings.processing.removeFootShadows ? "켬" : "끔"}`}
              </p>
              <div className="palette-actions">
                {[
                  ["source", "원본"],
                  ["before", "축소 전"],
                  ["result", "축소 후"],
                ].map(([image, label]) => (
                  <button
                    key={image}
                    disabled={isSheetBusy}
                    onClick={() =>
                      runSheetOperation(async (signal) => {
                        downloadSheetImage(
                          await readHistoryImage(id, image, signal),
                          id + "-" + image + ".png",
                        );
                      }, paletteOperationRegions.history)
                    }
                  >
                    {label} PNG
                  </button>
                ))}
                <button onClick={() => exportPaletteColors(settings.sourcePalette, id + "-before")}>
                  축소 전 HEX
                </button>
                <button onClick={() => exportPaletteColors(settings.palette, id + "-result")}>
                  축소 후 HEX
                </button>
                <button
                  disabled={isSheetBusy}
                  onClick={() => {
                    setSelectedHistoryId(id);
                    focusPaletteSection(resizeCardRef);
                    updateResizeOption({
                      margin: settings.processing?.margin ?? 2,
                      width: settings.width,
                      height: settings.height,
                      optimize: settings.optimize ?? true,
                      cleanup: settings.cleanup ?? true,
                    });
                  }}
                >
                  축소 전 시트 선택
                </button>
              </div>
            </>
          )}
        </PaletteHistoryGallery>
      </PaletteSection>
    </>
  );
}
