import {PREVIEW_CANVAS_ID, canvasMode} from './spriteCanvasIds.mjs';
export const referenceHeightError = '원본 신체 높이(px)에 0보다 큰 수를 입력하세요.';
export const gameHeightError = '게임 출력 신체 높이(px)에 0보다 큰 수를 입력하세요.';

// 머리부터 앵커까지의 길이를 선택한 체급의 출력 높이로 환산한다.
export function groundTileGuide(metrics, headHeight, outputHeight) {
  if (
    !metrics ||
    !Number.isFinite(headHeight) ||
    headHeight <= 0 ||
    !Number.isFinite(outputHeight) ||
    outputHeight <= 0
  )
    return null;
  const count = outputHeight >= 120 ? 2 : 1;
  const scale = headHeight / outputHeight;
  return {
    count,
    halfWidth: (metrics.tileWidth * scale * count) / 2,
    halfHeight: (metrics.tileHeight * scale * count) / 2,
  };
}

function drawGroundTileGuide(ctx, guide, x, y, scale) {
  const w = guide.halfWidth * scale,
    h = guide.halfHeight * scale;
  ctx.save();
  ctx.beginPath();
  for (let i = 0; i <= guide.count; i++) {
    const t = i / guide.count;
    ctx.moveTo(x - w * (1 - t), y - h * t);
    ctx.lineTo(x + w * t, y + h * (1 - t));
    ctx.moveTo(x - w * (1 - t), y + h * t);
    ctx.lineTo(x + w * t, y - h * (1 - t));
  }
  ctx.lineWidth = 3;
  ctx.strokeStyle = '#19384a';
  ctx.stroke();
  ctx.lineWidth = 1.5;
  ctx.strokeStyle = '#ffed98';
  ctx.setLineDash([6, 4]);
  ctx.stroke();
  ctx.restore();
}

export function maximumSpriteHeadY(currentFrameRow) {
  if (!currentFrameRow) return -1;
  // 머리끝은 크롭 안의 정수 픽셀이며 소수 앵커보다도 엄격히 위에 있어야 한다.
  return Math.min(Math.floor(currentFrameRow[3]) - 1, Math.ceil(currentFrameRow[5]) - 1);
}

export function commitSpriteHeadReference(currentEditorState, currentFrameIndex, currentHeadY) {
  const currentOriginalRow = currentEditorState.rows?.[currentFrameIndex];
  const currentDraftRow = currentEditorState.drafts[currentFrameIndex] ?? currentOriginalRow;
  if (
    !currentOriginalRow ||
    !Number.isInteger(currentHeadY) ||
    currentHeadY < 0 ||
    !(currentHeadY <= maximumSpriteHeadY(currentDraftRow))
  )
    return false;
  if (
    currentDraftRow.some((currentValue, currentIndex) => currentValue !== currentOriginalRow[currentIndex]) &&
    !('referenceBeforeDraft' in currentEditorState)
  ) {
    currentEditorState.referenceBeforeDraft = currentEditorState.bodyReference ?? null;
  }
  currentEditorState.referenceError = '';
  currentEditorState.headValues = { [currentFrameIndex]: currentHeadY };
  currentEditorState.bodyReference = {
    frame: currentFrameIndex + 1,
    row: [...currentDraftRow],
    headY: currentHeadY,
    floorY: currentDraftRow[5],
    height: currentDraftRow[5] - currentHeadY,
  };
  return true;
}

export default function renderSpriteSheetPreview(
  currentImageData,
  currentFrameRows,
  currentFrameIndex,
  currentPlayEnabled,
  currentShadowEnabled,
  currentEditMode,
  currentSourceBounds,
  currentPlaybackRate = 6,
  currentBaselineEnabled = false,
  currentOnionEnabled = false,
  currentPreviewClip = '',
  currentSourceRecord = {},
  currentGameSizeEnabled = false,
  currentReferenceHeight = 480,
  currentGameBodyHeight = 80,
  currentFeetEnabled = false,
  currentRestoredFeet = {},
  currentHeightGuideEnabled = false,
  currentCanvasElement = document.getElementById(PREVIEW_CANVAS_ID),
) {
  if (!currentCanvasElement) return '미리보기 캔버스가 없습니다.';
  const currentRows = (Array.isArray(currentFrameRows) ? currentFrameRows : currentFrameRows?.data)?.map(
    (currentFrameRow) =>
      currentFrameRow.map((value) => (value == null || String(value).trim() === '' ? NaN : Number(value))),
  );
  const currentCanvasContext = currentCanvasElement.getContext('2d');
  // 배경은 CSS에서만 바꿔 재생 위치와 편집 중인 좌표를 유지한다.
  function drawPreviewText(text, x, y) {
    currentCanvasContext.save();
    currentCanvasContext.strokeStyle = 'rgba(255,255,255,.88)';
    currentCanvasContext.lineWidth = 2;
    currentCanvasContext.strokeText(text, x, y);
    currentCanvasContext.restore();
    currentCanvasContext.fillText(text, x, y);
  }
  const currentPlaybackFps = Number(currentPlaybackRate);
  if (![4, 6, 8, 12, 16, 24, 30].includes(currentPlaybackFps)) return '지원하지 않는 검수 FPS입니다.';
  const currentCanvasSize = 640,
    currentCanvasPadding = 48,
    currentAnchorRadius = 9,
    currentOnionOpacity = 0.28;
  currentCanvasElement.spritePreviewRevision = (currentCanvasElement.spritePreviewRevision || 0) + 1;
  const currentPreviewRevision = currentCanvasElement.spritePreviewRevision;
  currentCanvasElement.onpointerdown =
    currentCanvasElement.onpointermove =
    currentCanvasElement.onpointerup =
    currentCanvasElement.onpointercancel =
      null;
  currentCanvasContext.clearRect(0, 0, currentCanvasSize, currentCanvasSize);
  if (!currentImageData || !currentRows?.length) return '원본 시트를 불러오세요.';
  if (
    currentRows.some(
      (currentFrameRow) =>
        currentFrameRow.length !== 6 ||
        currentFrameRow.some((currentValue) => !Number.isFinite(currentValue)) ||
        currentFrameRow[2] <= 0 ||
        currentFrameRow[3] <= 0,
    )
  )
    return '유효한 프레임 좌표가 필요합니다.';
  const currentClipRecord = currentPreviewClip
    ? (currentSourceRecord.animation?.clips || []).find(
        (currentClipValue) => currentClipValue.clipId === currentPreviewClip,
      )
    : null;
  if (currentPreviewClip && !currentClipRecord) return '선택한 동작을 다시 확인하세요.';
  const repeatPlayback = currentSourceRecord.previewLoop ?? currentClipRecord?.loop !== false;
  const currentPlaybackIndices = currentClipRecord
    ? currentClipRecord.frames.map((currentClipFrame) =>
        (currentSourceRecord.animation.frames || []).findIndex(
          (currentSourceFrame) => currentSourceFrame.frameId === currentClipFrame.frameId,
        ),
      )
    : currentRows.map((currentFrameRow, currentFrameNumber) => currentFrameNumber);
  if (
    !currentPlaybackIndices.length ||
    currentPlaybackIndices.some(
      (currentFrameNumber) => currentFrameNumber < 0 || currentFrameNumber >= currentRows.length,
    )
  )
    return '클립의 프레임 참조가 유효하지 않습니다.';
  const currentSignature = JSON.stringify(currentRows);
  const currentSelectedIndex = Math.max(0, Math.min(currentRows.length - 1, Number(currentFrameIndex) - 1));
  let currentEditorState = currentCanvasElement.spriteEditorState;
  if (!currentEditorState || currentEditorState.image !== currentImageData) {
    currentEditorState = {
      image: currentImageData,
      signature: currentSignature,
      undo: [],
      drafts: {},
      headValues: {},
    };
    currentCanvasElement.spriteEditorState = currentEditorState;
  }
  if (currentEditorState.signature !== currentSignature) {
    if (currentEditorState.expectedSignature !== currentSignature) currentEditorState.undo = [];
    currentEditorState.expectedSignature = null;
    currentEditorState.signature = currentSignature;
    currentEditorState.drafts = {};
    delete currentEditorState.referenceBeforeDraft;
    const reference = currentEditorState.bodyReference;
    const row = reference && currentRows[reference.frame - 1];
    if (
      reference &&
      (!row ||
        reference.row.slice(0, 4).some((value, index) => value !== row[index]) ||
        reference.headY >= row[5])
    ) {
      currentEditorState.headValues = {};
      currentEditorState.bodyReference = null;
      currentEditorState.referenceError = '기준 프레임이 바뀌었습니다. 머리 기준을 다시 지정하세요.';
    } else if (reference) {
      currentEditorState.bodyReference = {
        ...reference,
        row: [...row],
        floorY: row[5],
        height: row[5] - reference.headY,
      };
    }
  }
  if (!currentEditorState.referenceLoaded && currentSourceRecord?.runtimeDimensions?.bodyReference) {
    const currentSavedReference = currentSourceRecord.runtimeDimensions.bodyReference;
    const currentReferenceIndex = (currentSourceRecord.animation?.frames || []).findIndex(
      (currentFrame) => currentFrame.frameId === currentSavedReference.frameId,
    );
    if (
      currentReferenceIndex >= 0 &&
      currentRows[currentReferenceIndex] &&
      Number.isFinite(currentSavedReference.headY) &&
      currentSavedReference.headY >= 0 &&
      currentSavedReference.headY < currentRows[currentReferenceIndex][5]
    ) {
      currentEditorState.headValues[currentReferenceIndex] = currentSavedReference.headY;
      currentEditorState.bodyReference = {
        frame: currentReferenceIndex + 1,
        row: [...currentRows[currentReferenceIndex]],
        headY: currentSavedReference.headY,
        floorY: currentRows[currentReferenceIndex][5],
        height: currentRows[currentReferenceIndex][5] - currentSavedReference.headY,
      };
    }
    currentEditorState.referenceLoaded = true;
  }
  if (!currentEditorState.referenceLoaded && Number.isInteger(currentSourceRecord.estimatedHeadY)) {
    const headY = currentSourceRecord.estimatedHeadY,
      row = currentRows[0];
    currentEditorState.referenceLoaded = true;
    if (row && headY >= 0 && headY < row[5]) {
      currentEditorState.headValues[0] = headY;
      currentEditorState.bodyReference = {
        frame: 1,
        row: [...row],
        headY,
        floorY: row[5],
        height: row[5] - headY,
      };
    }
  }
  const currentBodyReference = currentEditorState.bodyReference || {};
  const currentEffectiveHeight = currentSourceRecord.fieldShadow
    ? Number(currentReferenceHeight)
    : (currentBodyReference.height ?? Number(currentReferenceHeight));
  const currentConfiguredGameHeight = Number(currentGameBodyHeight);
  const useDefaultGameHeight =
    currentBodyReference.height && String(currentGameBodyHeight ?? '').trim() === '';
  const currentEffectiveGameHeight = useDefaultGameHeight ? 80 : currentConfiguredGameHeight;
  const currentOriginalRow = currentRows[currentSelectedIndex];
  const currentDraftRow = currentEditorState.drafts[currentSelectedIndex] ?? [...currentOriginalRow];
  currentEditorState.drafts[currentSelectedIndex] = currentDraftRow;
  currentEditorState.index = currentSelectedIndex;
  currentEditorState.rows = currentRows;
  if (currentGameSizeEnabled) {
    const issues = [];
    if (!Number.isFinite(currentEffectiveHeight) || currentEffectiveHeight <= 0)
      issues.push(referenceHeightError);
    if (!Number.isFinite(currentEffectiveGameHeight) || currentEffectiveGameHeight <= 0)
      issues.push(gameHeightError);
    if (issues.length) return issues.join(' ');
  }
  const currentImageElement = new Image();
  currentImageElement.onload = () => {
    if (currentCanvasElement.spritePreviewRevision !== currentPreviewRevision) return;
    const frontGuide = currentEditMode === canvasMode.front ? currentSourceRecord.frontGuide : null;
    const initialDistance = frontGuide
      ? (frontGuide.distance ?? frontGuide.measure(currentImageElement, currentRows))
      : null;
    let frontDistance = initialDistance;
    // 수동 이동과 재생은 전체 프레임의 공통 배율과 화면 앵커를 사용한다.
    // 비행형의 바닥과 넓은 그림자까지 포함해 재생 중 같은 앵커를 유지한다.
    const tiles = groundTileGuide(
      currentSourceRecord.tileMetrics,
      currentBodyReference.height ?? currentEffectiveHeight,
      currentEffectiveGameHeight,
    );
    const field = currentShadowEnabled && currentSourceRecord.fieldShadow;
    const extent = (dimension) => (field ? (field[dimension] * currentEffectiveHeight) / 2 : 0);
    const currentMaxLeft = Math.max(
      tiles?.halfWidth ?? 0,
      extent('width'),
      ...currentRows.map((row) => row[4]),
    );
    const currentMaxTop = Math.max(
      tiles?.halfHeight ?? 0,
      extent('height'),
      ...currentRows.map((row) => row[5]),
    );
    const currentBoundsWidth =
      currentMaxLeft +
      Math.max(tiles?.halfWidth ?? 0, extent('width'), ...currentRows.map((row) => row[2] - row[4]));
    const currentBoundsHeight =
      currentMaxTop +
      Math.max(tiles?.halfHeight ?? 0, extent('height'), ...currentRows.map((row) => row[3] - row[5]));
    const currentScaleValue = currentGameSizeEnabled
      ? currentEffectiveGameHeight / currentEffectiveHeight
      : Math.min(
          (currentCanvasSize - currentCanvasPadding * 2) / currentBoundsWidth,
          (currentCanvasSize - currentCanvasPadding * 2) / currentBoundsHeight,
        );
    const currentFixedAnchorLeft =
      (currentCanvasSize - currentBoundsWidth * currentScaleValue) / 2 + currentMaxLeft * currentScaleValue;
    const currentFixedAnchorTop =
      (currentCanvasSize - currentBoundsHeight * currentScaleValue) / 2 + currentMaxTop * currentScaleValue;
    const currentOriginLeft = currentFixedAnchorLeft - currentOriginalRow[4] * currentScaleValue,
      currentOriginTop = currentFixedAnchorTop - currentOriginalRow[5] * currentScaleValue;
    const currentStartTime = performance.now();
    const drawCurrentEditorFrame = (currentTime) => {
      if (
        !currentCanvasElement.isConnected ||
        currentCanvasElement.spritePreviewRevision !== currentPreviewRevision
      )
        return;
      currentCanvasContext.clearRect(0, 0, currentCanvasSize, currentCanvasSize);
      const currentPlaybackStep = Math.floor(
        (Math.max(0, currentTime - currentStartTime) * currentPlaybackFps) / 1000,
      );
      const currentPlaybackPosition = !repeatPlayback
        ? Math.min(currentPlaybackStep, currentPlaybackIndices.length - 1)
        : currentPlaybackStep % currentPlaybackIndices.length;
      const playbackEnded = !repeatPlayback && currentPlaybackStep >= currentPlaybackIndices.length - 1;
      const currentActiveIndex = currentPlayEnabled
        ? currentPlaybackIndices[currentPlaybackPosition]
        : currentSelectedIndex;
      currentEditorState.displayedIndex = currentActiveIndex;
      const currentActiveRow = currentPlayEnabled ? currentRows[currentActiveIndex] : currentDraftRow;
      let currentDrawScale = currentScaleValue,
        currentDrawLeft = currentOriginLeft,
        currentDrawTop = currentOriginTop;
      if (currentPlayEnabled) {
        currentDrawLeft = currentFixedAnchorLeft - currentActiveRow[4] * currentDrawScale;
        currentDrawTop = currentFixedAnchorTop - currentActiveRow[5] * currentDrawScale;
      }
      const currentAnchorLeft =
        currentDrawLeft +
        (currentPlayEnabled
          ? currentActiveRow[4]
          : currentActiveRow[0] - currentOriginalRow[0] + currentActiveRow[4]) *
          currentDrawScale;
      const currentAnchorTop =
        currentDrawTop +
        (currentPlayEnabled
          ? currentActiveRow[5]
          : currentActiveRow[1] - currentOriginalRow[1] + currentActiveRow[5]) *
          currentDrawScale;
      const currentDrawRow = currentActiveRow;
      const currentCropOffsetLeft = currentPlayEnabled
        ? 0
        : (currentActiveRow[0] - currentOriginalRow[0]) * currentDrawScale;
      const currentCropOffsetTop = currentPlayEnabled
        ? 0
        : (currentActiveRow[1] - currentOriginalRow[1]) * currentDrawScale;
      const currentSourceRect = currentSourceBounds?.[currentActiveIndex] ?? [
        0,
        0,
        currentImageElement.width,
        currentImageElement.height,
      ];
      const currentClipLeft = Math.max(currentDrawRow[0], currentSourceRect[0]),
        currentClipTop = Math.max(currentDrawRow[1], currentSourceRect[1]);
      const currentClipRight = Math.min(
          currentDrawRow[0] + currentDrawRow[2],
          currentSourceRect[0] + currentSourceRect[2],
        ),
        currentClipBottom = Math.min(
          currentDrawRow[1] + currentDrawRow[3],
          currentSourceRect[1] + currentSourceRect[3],
        );
      if (currentClipRight > currentClipLeft && currentClipBottom > currentClipTop)
        currentCanvasContext.drawImage(
          currentImageElement,
          currentClipLeft,
          currentClipTop,
          currentClipRight - currentClipLeft,
          currentClipBottom - currentClipTop,
          currentDrawLeft + currentCropOffsetLeft + (currentClipLeft - currentDrawRow[0]) * currentDrawScale,
          currentDrawTop + currentCropOffsetTop + (currentClipTop - currentDrawRow[1]) * currentDrawScale,
          (currentClipRight - currentClipLeft) * currentDrawScale,
          (currentClipBottom - currentClipTop) * currentDrawScale,
        );
      const currentClipPosition = currentPlaybackIndices.indexOf(currentActiveIndex);
      const currentPreviousIndex =
        currentClipPosition > 0 ? currentPlaybackIndices[currentClipPosition - 1] : -1;
      if (currentOnionEnabled && currentPreviousIndex >= 0) {
        const currentPreviousRow = currentRows[currentPreviousIndex];
        const currentPreviousBounds = currentSourceBounds?.[currentPreviousIndex] ?? [
          0,
          0,
          currentImageElement.width,
          currentImageElement.height,
        ];
        const currentPreviousLeft = Math.max(currentPreviousRow[0], currentPreviousBounds[0]);
        const currentPreviousTop = Math.max(currentPreviousRow[1], currentPreviousBounds[1]);
        const currentPreviousRight = Math.min(
          currentPreviousRow[0] + currentPreviousRow[2],
          currentPreviousBounds[0] + currentPreviousBounds[2],
        );
        const currentPreviousBottom = Math.min(
          currentPreviousRow[1] + currentPreviousRow[3],
          currentPreviousBounds[1] + currentPreviousBounds[3],
        );
        if (currentPreviousRight > currentPreviousLeft && currentPreviousBottom > currentPreviousTop) {
          currentCanvasContext.save();
          currentCanvasContext.globalAlpha = currentOnionOpacity;
          currentCanvasContext.drawImage(
            currentImageElement,
            currentPreviousLeft,
            currentPreviousTop,
            currentPreviousRight - currentPreviousLeft,
            currentPreviousBottom - currentPreviousTop,
            currentFixedAnchorLeft +
              (currentPreviousLeft - currentPreviousRow[0] - currentPreviousRow[4]) * currentDrawScale,
            currentFixedAnchorTop +
              (currentPreviousTop - currentPreviousRow[1] - currentPreviousRow[5]) * currentDrawScale,
            (currentPreviousRight - currentPreviousLeft) * currentDrawScale,
            (currentPreviousBottom - currentPreviousTop) * currentDrawScale,
          );
          currentCanvasContext.restore();
        }
      }
      if (
        currentShadowEnabled &&
        currentSourceRecord.fieldShadow &&
        currentSourceRecord.drawMonsterFieldShadow
      ) {
        // 엔진에서 계산한 각 타원의 좌표와 합성 농도를 Canvas에 그대로 전달한다.
        const context = currentCanvasContext;
        context.save();
        try {
          const opacity = context.globalAlpha;
          currentSourceRecord.drawMonsterFieldShadow({
            fillStyle(color, alpha) {
              context.fillStyle = '#' + color.toString(16).padStart(6, '0');
              context.globalAlpha = opacity * alpha;
            },
            fillEllipse(x, y, width, height) {
              context.beginPath();
              context.ellipse(x, y, width / 2, height / 2, 0, 0, Math.PI * 2);
              context.fill();
            },
          }, {x: currentAnchorLeft, y: currentAnchorTop},
          currentSourceRecord.fieldShadow, currentEffectiveHeight * currentDrawScale);
        } finally {
          context.restore();
        }
      }
      if (currentShadowEnabled && !currentSourceRecord.fieldShadow) {
        const radiusX = currentOriginalRow[2] * currentDrawScale * 0.24;
        currentCanvasContext.fillStyle = 'rgba(0,0,0,.22)';
        currentCanvasContext.beginPath();
        currentCanvasContext.ellipse(
          currentAnchorLeft,
          currentAnchorTop,
          radiusX,
          radiusX / 2,
          0,
          0,
          Math.PI * 2,
        );
        currentCanvasContext.fill();
      }
      if (tiles)
        drawGroundTileGuide(
          currentCanvasContext,
          tiles,
          currentAnchorLeft,
          currentAnchorTop,
          currentDrawScale,
        );
      if (currentFeetEnabled) {
        const currentOriginalFrame = currentSourceRecord?.animation?.frames?.[currentActiveIndex];
        const currentFootPoints =
          currentRestoredFeet?.[String(currentActiveIndex)] ?? currentOriginalFrame?.contacts;
        if (
          Array.isArray(currentFootPoints) &&
          currentFootPoints.length === 2 &&
          currentFootPoints.every(
            (currentFootPoint) => Number.isFinite(currentFootPoint.x) && Number.isFinite(currentFootPoint.y),
          )
        ) {
          currentCanvasContext.strokeStyle = '#00a4ad';
          for (const currentFootPoint of currentFootPoints) {
            const currentFootLeft =
              currentDrawLeft +
              currentCropOffsetLeft +
              (currentOriginalFrame.rect.x + currentFootPoint.x - currentDrawRow[0]) * currentDrawScale;
            const currentFootTop =
              currentDrawTop +
              currentCropOffsetTop +
              (currentOriginalFrame.rect.y + currentFootPoint.y - currentDrawRow[1]) * currentDrawScale;
            currentCanvasContext.beginPath();
            currentCanvasContext.arc(currentFootLeft, currentFootTop, 5, 0, Math.PI * 2);
            currentCanvasContext.stroke();
          }
        } else {
          currentCanvasContext.fillStyle = '#222';
          drawPreviewText('발 중심 좌표 미등록 · 앵커와 별도 데이터입니다.', 16, 44);
        }
      }
      if (currentBaselineEnabled && currentPlayEnabled) {
        currentCanvasContext.strokeStyle = '#e5bd24';
        currentCanvasContext.beginPath();
        currentCanvasContext.moveTo(0, currentFixedAnchorTop);
        currentCanvasContext.lineTo(currentCanvasSize, currentFixedAnchorTop);
        currentCanvasContext.stroke();
      }
      if (currentHeightGuideEnabled) {
        const currentSourceHeight = currentEffectiveHeight,
          currentOutputHeight = currentEffectiveGameHeight;
        if (
          Number.isFinite(currentSourceHeight) &&
          currentSourceHeight > 0 &&
          Number.isFinite(currentOutputHeight) &&
          currentOutputHeight > 0
        ) {
          const currentUnitsPerGamePixel = (currentSourceHeight / currentOutputHeight) * currentDrawScale;
          for (const [currentPixels, currentLabel, currentColor] of [
            [40, '소형 40px', '#145c8a'],
            [80, '중형 80px', '#075b65'],
            [120, '대형 120px', '#704500'],
          ]) {
            const currentGuideTop = currentAnchorTop - currentPixels * currentUnitsPerGamePixel;
            if (currentGuideTop < 32 || currentGuideTop > currentCanvasSize - 32) {
              currentCanvasContext.fillStyle = currentColor;
              drawPreviewText(
                `${currentLabel} · 화면 밖`,
                16,
                currentGuideTop < 32 ? 32 + (currentPixels / 40) * 16 : currentCanvasSize - 32,
              );
              continue;
            }
            currentCanvasContext.strokeStyle = currentColor;
            currentCanvasContext.lineWidth = 2;
            currentCanvasContext.beginPath();
            currentCanvasContext.moveTo(0, currentGuideTop);
            currentCanvasContext.lineTo(currentCanvasSize, currentGuideTop);
            currentCanvasContext.stroke();
            currentCanvasContext.fillStyle = currentColor;
            drawPreviewText(currentLabel, 16, currentGuideTop - 5);
          }
        } else {
          currentCanvasContext.fillStyle = '#222';
          drawPreviewText('크기 기준선: 원본 신체 높이와 게임 출력 높이를 입력하세요.', 16, 44);
        }
      }
      if (!frontGuide && currentBodyReference?.frame === currentActiveIndex + 1) {
        if (JSON.stringify(currentBodyReference.row) === JSON.stringify(currentDrawRow)) {
          for (const [currentLineY, currentLineLabel] of [
            [currentBodyReference.headY, '머리끝'],
            [currentBodyReference.floorY, '바닥'],
          ]) {
            const currentLinePosition =
              currentDrawTop + currentCropOffsetTop + currentLineY * currentDrawScale;
            currentCanvasContext.strokeStyle = '#176e38';
            currentCanvasContext.lineWidth = 2;
            currentCanvasContext.beginPath();
            currentCanvasContext.moveTo(currentDrawLeft + currentCropOffsetLeft, currentLinePosition);
            currentCanvasContext.lineTo(
              currentDrawLeft + currentCropOffsetLeft + currentDrawRow[2] * currentDrawScale,
              currentLinePosition,
            );
            currentCanvasContext.stroke();
            currentCanvasContext.fillStyle = '#135b2f';
            drawPreviewText(
              currentLineLabel,
              currentDrawLeft + currentCropOffsetLeft + 4,
              currentLinePosition - 4,
            );
          }
        } else {
          currentCanvasContext.fillStyle = '#222';
          drawPreviewText('기준 프레임 좌표가 변경됐습니다. 기준 높이를 다시 계산하세요.', 16, 60);
        }
      }
      if (
        !currentPlayEnabled &&
        currentEditMode === canvasMode.head &&
        Number.isFinite(currentEditorState.headValues?.[currentSelectedIndex])
      ) {
        const currentHeadLine =
          currentDrawTop +
          currentCropOffsetTop +
          currentEditorState.headValues[currentSelectedIndex] * currentDrawScale;
        currentCanvasContext.strokeStyle = '#176e38';
        currentCanvasContext.lineWidth = 2;
        currentCanvasContext.beginPath();
        currentCanvasContext.moveTo(currentDrawLeft + currentCropOffsetLeft, currentHeadLine);
        currentCanvasContext.lineTo(
          currentDrawLeft + currentCropOffsetLeft + currentDrawRow[2] * currentDrawScale,
          currentHeadLine,
        );
        currentCanvasContext.stroke();
        currentCanvasContext.fillStyle = '#135b2f';
        drawPreviewText(
          `머리끝 Y ${currentEditorState.headValues[currentSelectedIndex]}`,
          currentDrawLeft + currentCropOffsetLeft + 4,
          currentHeadLine - 4,
        );
        if (currentBodyReference.height)
          drawPreviewText(
            `신체 높이 ${currentBodyReference.height}px · ${currentEffectiveGameHeight}px 배율 ${(currentEffectiveGameHeight / currentEffectiveHeight).toFixed(4)}`,
            16,
            60,
          );
      }
      if (!frontGuide && !currentPlayEnabled) {
        currentCanvasContext.strokeStyle = '#987000';
        currentCanvasContext.lineWidth = 2;
        currentCanvasContext.strokeRect(
          currentOriginLeft + (currentDraftRow[0] - currentOriginalRow[0]) * currentScaleValue,
          currentOriginTop + (currentDraftRow[1] - currentOriginalRow[1]) * currentScaleValue,
          currentDraftRow[2] * currentScaleValue,
          currentDraftRow[3] * currentScaleValue,
        );
      }
      if (currentBaselineEnabled && !currentPlayEnabled) {
        currentCanvasContext.save();
        currentCanvasContext.strokeStyle = '#e22';
        currentCanvasContext.lineWidth = 1.5;
        currentCanvasContext.setLineDash([6, 5]);
        currentCanvasContext.beginPath();
        currentCanvasContext.moveTo(0, currentAnchorTop);
        currentCanvasContext.lineTo(currentCanvasSize, currentAnchorTop);
        currentCanvasContext.moveTo(currentAnchorLeft, 0);
        currentCanvasContext.lineTo(currentAnchorLeft, currentCanvasSize);
        currentCanvasContext.stroke();
        currentCanvasContext.restore();
      }
      currentCanvasContext.strokeStyle = '#e22';
      currentCanvasContext.beginPath();
      currentCanvasContext.arc(currentAnchorLeft, currentAnchorTop, currentAnchorRadius, 0, Math.PI * 2);
      currentCanvasContext.moveTo(currentAnchorLeft - 14, currentAnchorTop);
      currentCanvasContext.lineTo(currentAnchorLeft + 14, currentAnchorTop);
      currentCanvasContext.moveTo(currentAnchorLeft, currentAnchorTop - 14);
      currentCanvasContext.lineTo(currentAnchorLeft, currentAnchorTop + 14);
      currentCanvasContext.stroke();
      let frontLabel = '전면 거리 미지정';
      if (
        frontGuide &&
        frontDistance != null &&
        frontDistance !== '' &&
        Number(frontDistance) >= 0 &&
        Number(frontDistance) <= 3840
      ) {
        const x = currentAnchorLeft + frontGuide.facing * frontDistance * currentDrawScale;
        frontLabel = `전면 ${frontGuide.facing > 0 ? '오른쪽' : '왼쪽'} · ${Number(Number(frontDistance).toFixed(2))} px${x < 0 || x > currentCanvasSize ? ' · 화면 밖' : ''}`;
        currentCanvasContext.save();
        currentCanvasContext.beginPath();
        currentCanvasContext.moveTo(x, 0);
        currentCanvasContext.lineTo(x, currentCanvasSize);
        currentCanvasContext.strokeStyle = '#473414';
        currentCanvasContext.lineWidth = 4;
        currentCanvasContext.stroke();
        currentCanvasContext.strokeStyle = '#ffd36a';
        currentCanvasContext.lineWidth = 2;
        currentCanvasContext.stroke();
        currentCanvasContext.restore();
      }
      currentCanvasContext.fillStyle = '#222';
      drawPreviewText(
        `프레임 ${currentActiveIndex + 1}/${currentRows.length} · ${currentPlayEnabled ? (playbackEnded ? '재생 완료 · 정지를 눌러 마지막 프레임을 편집하세요.' : '재생 중에는 편집할 수 없습니다.') : frontGuide ? canvasMode.front : currentEditMode === canvasMode.head ? '머리끝을 지정하면 신체 높이를 계산합니다.' : currentEditMode + ' 드래그 후 적용 버튼을 누르세요.'}`,
        16,
        24,
      );
      drawPreviewText(
        frontGuide
          ? frontLabel
          : `크롭 X ${currentActiveRow[0]} · Y ${currentActiveRow[1]} · ${currentActiveRow[2]}×${currentActiveRow[3]} / 앵커 X ${currentActiveRow[4]} · Y ${currentActiveRow[5]}`,
        16,
        currentCanvasSize - 16,
      );
      if (currentPlayEnabled && playbackEnded) currentSourceRecord.onPlaybackEnd?.(currentActiveIndex);
      else if (currentPlayEnabled) requestAnimationFrame(drawCurrentEditorFrame);
    };
    const readCurrentPointer = (currentEvent) => {
      const currentBounds = currentCanvasElement.getBoundingClientRect();
      return [
        Math.round(
          (((currentEvent.clientX - currentBounds.left) * currentCanvasSize) / currentBounds.width -
            currentOriginLeft) /
            currentScaleValue,
        ),
        Math.round(
          (((currentEvent.clientY - currentBounds.top) * currentCanvasSize) / currentBounds.height -
            currentOriginTop) /
            currentScaleValue,
        ),
      ];
    };
    let currentDragStart = null,
      currentDragBackup = null;
    currentCanvasElement.onpointerdown = (currentEvent) => {
      if (currentPlayEnabled) return;
      currentEvent.preventDefault();
      currentCanvasElement.setPointerCapture(currentEvent.pointerId);
      currentDragStart = readCurrentPointer(currentEvent);
      currentDragBackup = [...currentDraftRow];
      currentCanvasElement.onpointermove(currentEvent);
    };
    currentCanvasElement.onpointermove = (currentEvent) => {
      if (!currentDragStart) return;
      const currentPoint = readCurrentPointer(currentEvent);
      if (frontGuide) {
        frontDistance = Math.max(
          0,
          Math.min(
            3840,
            Math.round((currentPoint[0] - currentOriginalRow[4]) * frontGuide.facing * 100) / 100,
          ),
        );
      } else if (currentEditMode === canvasMode.head) {
        currentEditorState.headValues[currentSelectedIndex] = Math.max(
          0,
          Math.min(currentDraftRow[3] - 1, currentOriginalRow[1] + currentPoint[1] - currentDraftRow[1]),
        );
      } else if (currentEditMode === canvasMode.anchor) {
        currentDraftRow[4] = currentOriginalRow[0] + currentPoint[0] - currentDraftRow[0];
        currentDraftRow[5] = currentOriginalRow[1] + currentPoint[1] - currentDraftRow[1];
      } else {
        const currentLeft = Math.min(currentDragStart[0], currentPoint[0]),
          currentTop = Math.min(currentDragStart[1], currentPoint[1]);
        const currentWidth = Math.abs(currentPoint[0] - currentDragStart[0]),
          currentHeight = Math.abs(currentPoint[1] - currentDragStart[1]);
        if (currentWidth && currentHeight) {
          const currentAnchorX = currentDragBackup[0] + currentDragBackup[4],
            currentAnchorY = currentDragBackup[1] + currentDragBackup[5];
          currentDraftRow.splice(
            0,
            6,
            currentOriginalRow[0] + currentLeft,
            currentOriginalRow[1] + currentTop,
            currentWidth,
            currentHeight,
            currentAnchorX - currentOriginalRow[0] - currentLeft,
            currentAnchorY - currentOriginalRow[1] - currentTop,
          );
        }
      }
      drawCurrentEditorFrame(performance.now());
    };
    currentCanvasElement.onpointerup = () => {
      if (frontGuide) {
        if (currentDragStart) frontGuide.onChange(frontDistance);
        currentDragStart = null;
        return;
      }
      currentDragStart = null;
      if (currentEditMode === canvasMode.head) {
        const currentHeadY = currentEditorState.headValues[currentSelectedIndex];
        if (!commitSpriteHeadReference(currentEditorState, currentSelectedIndex, currentHeadY)) {
          currentEditorState.referenceError = '머리끝을 배치 앵커보다 위에 지정하세요.';
          return;
        }
        renderSpriteSheetPreview(
          currentImageData,
          currentFrameRows,
          currentFrameIndex,
          currentPlayEnabled,
          currentShadowEnabled,
          currentEditMode,
          currentSourceBounds,
          currentPlaybackRate,
          currentBaselineEnabled,
          currentOnionEnabled,
          currentPreviewClip,
          currentSourceRecord,
          currentGameSizeEnabled,
          currentReferenceHeight,
          currentGameBodyHeight,
          currentFeetEnabled,
          currentRestoredFeet,
          currentHeightGuideEnabled,
          currentCanvasElement,
        );
      }
    };
    currentCanvasElement.onpointercancel = () => {
      frontDistance = initialDistance;
      if (currentDragBackup) currentDraftRow.splice(0, 6, ...currentDragBackup);
      currentDragStart = null;
      drawCurrentEditorFrame(performance.now());
    };
    drawCurrentEditorFrame(currentStartTime);
  };
  currentImageElement.src = currentImageData;
  return '';
}
