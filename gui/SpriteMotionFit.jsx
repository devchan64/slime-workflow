import { managementCommandIds, managementServiceIds } from './managementIds.mjs';
import React, { useState, useRef, useId, useEffect } from 'react';
import { managementCommand } from './managementCommand.js';
import { measureMotionBounds, fitWalkingMotion } from './spriteMotionFit.mjs';

async function measureSheetFrames(currentSheetImage, currentFrameRows) {
  const currentSheetBitmap = new Image();
  const currentSheetCanvas = document.createElement('canvas');
  const currentCanvasContext = currentSheetCanvas.getContext('2d', { willReadFrequently: true });
  currentSheetBitmap.src = 'data:image/png;base64,' + currentSheetImage;
  await currentSheetBitmap.decode();
  currentSheetCanvas.width = currentSheetBitmap.width;
  currentSheetCanvas.height = currentSheetBitmap.height;
  currentCanvasContext.drawImage(currentSheetBitmap, 0, 0);
  return measureMotionBounds(
    currentFrameRows,
    ({ x, y, width, height }) => currentCanvasContext.getImageData(x, y, width, height).data,
  );
}

export default function SpriteMotionFit({ original, rows, blockedReason, referenceHeight, onApply }) {
  const [currentFitResult, setCurrentFitResult] = useState(null);
  const [currentFitStatus, setCurrentFitStatus] = useState('');
  const [currentFitBusy, setCurrentFitBusy] = useState(false);
  const comparisonHelpId = useId(),
    comparisonButtonRef = useRef(null),
    comparisonRequestRef = useRef(null);
  const disabled = Boolean(blockedReason);
  // 비교 중 좌표가 바뀌면 이전 요청의 결과와 오류를 새 편집 상태에 표시하지 않는다.
  useEffect(() => {
    setCurrentFitResult(null);
    setCurrentFitBusy(false);
    setCurrentFitStatus('');
    return () => {
      comparisonRequestRef.current?.abort();
      comparisonRequestRef.current = null;
    };
  }, [rows, referenceHeight]);
  const currentIdleDirectory = original.path.split('/animations/walk/')[0] + '/animations/idle/';
  async function compareMotionSheets() {
    if (comparisonRequestRef.current || disabled) return;
    const comparisonRequestController = new AbortController();
    const comparisonAbortSignal = AbortSignal.any([
      comparisonRequestController.signal,
      AbortSignal.timeout(30000),
    ]);
    comparisonRequestRef.current = comparisonRequestController;
    setCurrentFitBusy(true);
    setCurrentFitResult(null);
    setCurrentFitStatus('대기와 걷기 전체 프레임 측정 중…');
    try {
      const currentSearchResult = await managementCommand(
        managementServiceIds.characterAnimation,
        managementCommandIds.sheetSearch,
        { query: currentIdleDirectory },
        { signal: comparisonAbortSignal },
      );
      const matchingIdleSheets = currentSearchResult.items.filter((currentSheetItem) =>
        currentSheetItem.path.startsWith(currentIdleDirectory),
      );
      if (matchingIdleSheets.length !== 1) throw Error('같은 인물의 대기 시트를 하나로 특정할 수 없습니다.');
      const currentIdleSheet = await managementCommand(
        managementServiceIds.characterAnimation,
        managementCommandIds.sheetImage,
        { path: matchingIdleSheets[0].path },
        { signal: comparisonAbortSignal },
      );
      const currentIdleRows = currentIdleSheet.animation.frames.map(({ rect, anchor }) => ({
        ...rect,
        anchorY: anchor.y,
      }));
      const [idleFrameBounds, walkFrameBounds] = await Promise.all([
        measureSheetFrames(currentIdleSheet.image, currentIdleRows),
        measureSheetFrames(original.image, rows),
      ]);
      const currentFitPlan = fitWalkingMotion(
        idleFrameBounds,
        walkFrameBounds,
        currentIdleSheet.runtimeDimensions.referenceBodyHeight,
        referenceHeight,
        original.runtimeDimensions.gameBodyHeight,
        rows,
      );
      comparisonAbortSignal.throwIfAborted();
      setCurrentFitResult({ ...currentFitPlan, input: rows, referenceHeight });
      setCurrentFitStatus('비교 완료 · ' + idleFrameBounds.length + '개 대기 프레임 기준');
    } catch (currentFitError) {
      if (!comparisonRequestController.signal.aborted)
        setCurrentFitStatus(
          comparisonAbortSignal.aborted
            ? '비교 시간이 초과됐습니다. 다시 비교하세요.'
            : currentFitError.message,
        );
    } finally {
      if (comparisonRequestRef.current === comparisonRequestController) {
        comparisonRequestRef.current = null;
        setCurrentFitBusy(false);
      }
    }
  }
  const currentFitPlan =
    currentFitResult?.input === rows && currentFitResult.referenceHeight === referenceHeight
      ? currentFitResult
      : null;
  const hasMatchingMotion =
    currentFitPlan &&
    Math.abs(currentFitPlan.shift) < 0.001 &&
    Math.abs(currentFitPlan.height - referenceHeight) < 0.001;
  return (
    <fieldset className="ui-control-panel sprite-motion-fit">
      <legend>대기와 걷기 크기 맞추기</legend>
      <p>
        전체 프레임의 평균 실루엣과 밑창 위치를 비교합니다. 무기나 장식이 머리·발을 넘으면 직접 확인하세요.
      </p>
      <div className="ui-action-row">
        <button
          type="button"
          ref={comparisonButtonRef}
          aria-describedby={comparisonHelpId}
          disabled={disabled || currentFitBusy}
          onClick={compareMotionSheets}
        >
          대기와 걷기 비교
        </button>
        <small>
          게임 출력 {original.runtimeDimensions.gameBodyHeight}px · 걷기 {rows.length}프레임
        </small>
      </div>
      <span id={comparisonHelpId} role="status">
        {blockedReason || currentFitStatus}
      </span>
      {currentFitPlan && (
        <>
          <div className="sprite-reference-summary">
            {[
              ['그림 높이', currentFitPlan.idleAverageHeight, currentFitPlan.walkHeight],
              ['밑창 Y', currentFitPlan.idleFootOffset, currentFitPlan.walkFoot],
            ].map(([metricDisplayLabel, idleMetricValue, walkMetricValue]) => {
              const motionMetricDifference = Number((walkMetricValue - idleMetricValue).toFixed(2));
              return (
                <div key={metricDisplayLabel}>
                  <small>{metricDisplayLabel} · 걷기 − 대기</small>
                  <strong>
                    {motionMetricDifference > 0 ? '+' : ''}
                    {motionMetricDifference.toFixed(2)}px
                  </strong>
                  <span>
                    대기 {idleMetricValue.toFixed(2)}px · 걷기 {walkMetricValue.toFixed(2)}px
                  </span>
                </div>
              );
            })}
          </div>
          {hasMatchingMotion ? (
            <strong>이미 대기와 일치합니다.</strong>
          ) : (
            <>
              <p>
                원본 신체 높이 {referenceHeight.toFixed(2)} → {currentFitPlan.height.toFixed(2)}px · 전체 앵커
                Y 이동 {Number(currentFitPlan.shift.toFixed(2))}px
              </p>
              <div className="ui-action-row">
                <button
                  type="button"
                  disabled={disabled}
                  onClick={() => {
                    comparisonButtonRef.current?.focus();
                    onApply(currentFitPlan);
                  }}
                >
                  걷기 보정안 반영
                </button>
                <small>편집 중인 좌표에만 반영합니다.</small>
              </div>
            </>
          )}
        </>
      )}
    </fieldset>
  );
}
