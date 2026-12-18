import SpriteColorPalette from "./SpriteColorPalette";
import PaletteSection, { focusPaletteSection } from "./PaletteSection";
import { focusGeneratorRegion } from "../../../GeneratorSectionNavigation";
import React, { useState, useEffect } from "react";
import { managementCommand } from "../../../managementCommand.js";
import { resizePaletteSheet, validateResizeLayout } from "./resizePaletteSheet.mjs";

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
    "character-animation",
    "palette-load",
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
  convertedSheetData,
  currentSheetInput,
  runSheetOperation,
  resizeCardRef,
  historyCardRef,
  operationRegion,
  operationFeedback,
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
  const resultPreviewRef = React.useRef(null);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [historyRecordList, setHistoryRecordList] = useState([]);
  const [selectedHistoryId, setSelectedHistoryId] = useState("");
  const [resultPreviewData, setResultPreviewData] = useState(null);
  const [historyErrorMessage, setHistoryErrorMessage] = useState("");
  const [historyReloadIndex, setHistoryReloadIndex] = useState(0);
  const [savingHistoryRecord, setSavingHistoryRecord] = useState(false);
  useEffect(() => {
    setSelectedHistoryId("");
  }, [convertedSheetData]);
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
  const isSheetBusy = Boolean(processingStatusText);
  let resizeValidationMessage = "";
  if (sourceSheetSize) {
    try {
      validateResizeLayout(...sourceSheetSize, resizeOutputSettings);
    } catch (validationErrorValue) {
      resizeValidationMessage = validationErrorValue.message;
    }
  }
  useEffect(() => {
    setLoadingHistory(true);
    const historyLoadController = new AbortController();
    managementCommand("character-animation", "palette-history", {}, { signal: historyLoadController.signal })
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
  function updateResizeOption(updatedFieldValues) {
    setResizeOptionsValue((previousSettings) => ({ ...previousSettings, ...updatedFieldValues }));
  }
  function previewHistoryResult(record) {
    runSheetOperation(async (signal) => {
      setProcessingStatusText("축소 결과 불러오는 중");
      const result = await readHistoryImage(record.id, "result", signal);
      setResultPreviewData({ ...record, result, outputFileName: record.id });
      requestAnimationFrame(() => {
        if (resultPreviewRef.current) {
          resizeCardRef.current.open = true;
          focusGeneratorRegion(resultPreviewRef.current);
        }
      });
    }, "history");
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
      const generatedPreviewData = { result, settings, outputFileName };
      setResultPreviewData(generatedPreviewData);
      await yieldProgressUpdate("원본과 축소 전후 시트 저장 중");
      setSavingHistoryRecord(true);
      try {
        if (source.length + before.length + result.length > 89900000)
          throw Error("PNG 세 장의 인코딩 용량이 서버 한도를 넘습니다. 축소 시트 PNG를 직접 다운로드하세요.");
        const savedHistoryRecord = await managementCommand(
          "character-animation",
          "palette-save",
          { source, before, result, settings },
          { signal },
        );
        setHistoryRecordList((previousRecords) => [savedHistoryRecord, ...previousRecords]);
        setResultPreviewData({ ...generatedPreviewData, id: savedHistoryRecord.id });
        setHistoryErrorMessage("");
      } catch (error) {
        setHistoryErrorMessage("이력 저장을 확인하지 못했습니다. 새로고침해 확인하세요. " + error.message);
      } finally {
        setSavingHistoryRecord(false);
      }
    }, "resize");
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
        summary={width + " × " + height + "px · 프레임당"}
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
          {sourceSheetSize ? (
            <p>
              {activeSourceSettings.name} · 프레임 {sourceSheetSize[0] / columns} ×{" "}
              {sourceSheetSize[1] / rows}px · {columns}열 {rows}행
            </p>
          ) : (
            <p>먼저 시트를 변환하거나 생성 이력에서 축소 전 시트를 선택하세요.</p>
          )}
          <div className="palette-actions">
            <label>
              축소 전 여백
              <input
                type="number"
                min="0"
                max="8192"
                step="1"
                value={margin}
                onChange={(event) =>
                  updateResizeOption({ margin: event.target.value === "" ? "" : Number(event.target.value) })
                }
              />
              px
            </label>
            {[
              ["width", "목표 너비"],
              ["height", "목표 높이"],
            ].map(([field, label]) => (
              <label key={field}>
                {label}
                <input
                  type="number"
                  min="1"
                  max="8192"
                  step="1"
                  value={resizeOptionsValue[field] || ""}
                  onChange={(event) => updateResizeOption({ [field]: Number(event.target.value) })}
                />
                px
              </label>
            ))}
          </div>
          <small>
            모든 프레임에 같은 영역을 적용합니다. 원본 칸 안에서 투명 여백을 정리한 뒤 비율을 유지해
            축소합니다.
          </small>
          <div className="palette-actions">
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
          </div>
        </fieldset>
        <small>
          생성할 때마다 원본 PNG, 보정된 축소 전 투명 PNG, 축소 결과와 두 팔레트가 로컬 관리 서버에
          저장됩니다.
        </small>
        {operationRegion === "resize" && operationFeedback}
        {resultPreviewData && (
          <div ref={resultPreviewRef} tabIndex={-1}>
            <strong>
              생성 결과 · {resultPreviewData.settings.name} · {resultPreviewData.settings.width} ×{" "}
              {resultPreviewData.settings.height}px · {resultPreviewData.settings.palette.length}색
            </strong>
            <details className="palette-options">
              <summary>축소 결과 팔레트</summary>
              <SpriteColorPalette label="축소 결과 팔레트" colors={resultPreviewData.settings.palette} />
            </details>
            <p>{resultPreviewData.id ?? (savingHistoryRecord ? "저장 중" : "이력 저장 미확인")}</p>
            <img
              className="palette-resize-preview"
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
        summary={loadingHistory ? "불러오는 중" : historyRecordList.length + "건"}
      >
        {operationRegion === "history" && operationFeedback}
        <div className="palette-actions">
          {loadingHistory ? (
            <span role="status">이력을 불러오는 중입니다.</span>
          ) : (
            !historyErrorMessage && !historyRecordList.length && <span>축소한 시트가 여기에 저장됩니다.</span>
          )}
          <button
            disabled={isSheetBusy || loadingHistory}
            onClick={() => setHistoryReloadIndex((value) => value + 1)}
          >
            새로고침
          </button>
        </div>
        {historyErrorMessage && <p role="alert">{historyErrorMessage}</p>}
        {historyRecordList.map(({ id, original, settings }) => (
          <details className="palette-options" key={id}>
            <summary>
              {id} · {settings.name} · {settings.width} × {settings.height}px
            </summary>
            <p>
              {settings.processing?.margin != null && `공통 여백 ${settings.processing.margin}px · `}축소 전{" "}
              {original.join(" × ")}px · {settings.columns}열 {settings.rows}행 · 팔레트{" "}
              {settings.optimize ? "재최적화" : "유지"} · 고립 픽셀 제거 {settings.cleanup ? "켬" : "끔"}
              {typeof settings.processing?.removeFootShadows === "boolean" &&
                ` · 발바닥 그림자 제거 ${settings.processing.removeFootShadows ? "켬" : "끔"}`}
            </p>
            <div className="palette-actions">
              <button disabled={isSheetBusy} onClick={() => previewHistoryResult({ id, settings })}>
                결과 보기
              </button>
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
                    }, "history")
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
                    optimize: settings.optimize,
                    cleanup: settings.cleanup,
                  });
                }}
              >
                축소 전 시트 선택
              </button>
            </div>
          </details>
        ))}
      </PaletteSection>
    </>
  );
}
