import { wandCombine } from './paletteIds.mjs';
// 클릭한 색과의 거리를 비교해 색이 조금씩 변하는 경사에서 선택이 새는 것을 방지한다.
export function selectWandPixels(
  frameColorIndices,
  frameWidthPixels,
  colorDistanceTable,
  selectionSettings,
  protectedPixelMask,
) {
  const {
    seedPixelIndex,
    colorToleranceValue,
    requireAdjacentPixels,
    includeDiagonalPixels,
    expansionLevelCount,
  } = selectionSettings;
  const resultPixelMask = new Uint8Array(frameColorIndices.length);
  const seedColorIndex = frameColorIndices[seedPixelIndex];
  if (!seedColorIndex || protectedPixelMask?.[seedPixelIndex]) return resultPixelMask;
  const pendingPixelQueue = new Uint32Array(frameColorIndices.length);
  const maximumColorDistance = (colorToleranceValue / 100) ** 2;
  let pendingQueueLength = 0;
  function enqueueSelectionPixel(framePixelIndex, checkSeedColor) {
    const frameColorIndex = frameColorIndices[framePixelIndex];
    if (!frameColorIndex || resultPixelMask[framePixelIndex] || protectedPixelMask?.[framePixelIndex]) return;
    if (checkSeedColor && colorDistanceTable[seedColorIndex - 1][frameColorIndex - 1] > maximumColorDistance)
      return;
    resultPixelMask[framePixelIndex] = 1;
    pendingPixelQueue[pendingQueueLength++] = framePixelIndex;
  }
  function visitPixelNeighbors(framePixelIndex, checkSeedColor) {
    const pixelColumnIndex = framePixelIndex % frameWidthPixels;
    enqueueSelectionPixel(framePixelIndex - frameWidthPixels, checkSeedColor);
    enqueueSelectionPixel(framePixelIndex + frameWidthPixels, checkSeedColor);
    for (const horizontalPixelStep of [-1, 1]) {
      if (
        pixelColumnIndex + horizontalPixelStep < 0 ||
        pixelColumnIndex + horizontalPixelStep >= frameWidthPixels
      )
        continue;
      enqueueSelectionPixel(framePixelIndex + horizontalPixelStep, checkSeedColor);
      if (includeDiagonalPixels) {
        enqueueSelectionPixel(framePixelIndex + horizontalPixelStep - frameWidthPixels, checkSeedColor);
        enqueueSelectionPixel(framePixelIndex + horizontalPixelStep + frameWidthPixels, checkSeedColor);
      }
    }
  }
  if (requireAdjacentPixels) {
    enqueueSelectionPixel(seedPixelIndex, true);
    for (let queueReadIndex = 0; queueReadIndex < pendingQueueLength; queueReadIndex++)
      visitPixelNeighbors(pendingPixelQueue[queueReadIndex], true);
  } else {
    for (let framePixelIndex = 0; framePixelIndex < frameColorIndices.length; framePixelIndex++)
      enqueueSelectionPixel(framePixelIndex, true);
  }
  let pendingLayerStart = 0;
  for (let layerStepIndex = 0; layerStepIndex < expansionLevelCount; layerStepIndex++) {
    const pendingLayerEnd = pendingQueueLength;
    for (let queueReadIndex = pendingLayerStart; queueReadIndex < pendingLayerEnd; queueReadIndex++)
      visitPixelNeighbors(pendingPixelQueue[queueReadIndex], false);
    pendingLayerStart = pendingLayerEnd;
  }
  return resultPixelMask;
}

// 보조 키는 현재 클릭에만 적용하고 사용자가 선택한 기본 모드는 바꾸지 않는다.
export function resolveWandCombineMode({shiftKey, altKey}, defaultMode) {
  if (shiftKey && altKey) return wandCombine.intersect;
  if (shiftKey) return wandCombine.add;
  if (altKey) return wandCombine.subtract;
  return defaultMode;
}

export function combineWandSelections(previousPixelMask, newPixelMask, selectionCombineMode) {
  if (!previousPixelMask || selectionCombineMode === wandCombine.replace) return newPixelMask;
  return newPixelMask.map((newPixelValue, framePixelIndex) => {
    const previousPixelValue = previousPixelMask[framePixelIndex];
    if (selectionCombineMode === wandCombine.add) return previousPixelValue | newPixelValue;
    if (selectionCombineMode === wandCombine.subtract) return previousPixelValue && !newPixelValue;
    // 미등록 모드도 기존 동작대로 교집합만 남긴다.
    return previousPixelValue & newPixelValue;
  });
}

// 각 보정은 선택된 위치만 비트 단위로 보관해 전체 시트 복사를 피한다.
export function packSelectionBits(selectedPixelMask) {
  const packedSelectionBits = new Uint8Array(Math.ceil(selectedPixelMask.length / 8));
  for (let framePixelIndex = 0; framePixelIndex < selectedPixelMask.length; framePixelIndex++)
    if (selectedPixelMask[framePixelIndex])
      packedSelectionBits[framePixelIndex >> 3] |= 1 << (framePixelIndex & 7);
  return packedSelectionBits;
}
export function applyManualCorrections(backgroundPixelMask, frameColorIndices, manualEditHistory) {
  for (const { packedSelectionBits, removeSelectedPixels } of manualEditHistory) {
    for (let framePixelIndex = 0; framePixelIndex < backgroundPixelMask.length; framePixelIndex++) {
      if (
        frameColorIndices[framePixelIndex] &&
        packedSelectionBits[framePixelIndex >> 3] & (1 << (framePixelIndex & 7))
      )
        backgroundPixelMask[framePixelIndex] = Number(removeSelectedPixels);
    }
  }
  return backgroundPixelMask;
}

// 빠른 드래그도 빈틈이 생기지 않도록 두 포인터 위치 사이를 채운다.
export function eraseMaskSegment(
  strokePixelMask,
  frameWidthPixels,
  previousBrushPoint,
  currentBrushPoint,
  brushPixelRadius,
) {
  const [startColumnIndex, startRowIndex] = previousBrushPoint;
  const columnDeltaValue = currentBrushPoint[0] - startColumnIndex;
  const rowDeltaValue = currentBrushPoint[1] - startRowIndex;
  const segmentStepCount = Math.max(1, Math.abs(columnDeltaValue), Math.abs(rowDeltaValue));
  const frameHeightPixels = strokePixelMask.length / frameWidthPixels;
  for (let segmentStepIndex = 0; segmentStepIndex <= segmentStepCount; segmentStepIndex++) {
    const centerColumnIndex = Math.round(
      startColumnIndex + (columnDeltaValue * segmentStepIndex) / segmentStepCount,
    );
    const centerRowIndex = Math.round(startRowIndex + (rowDeltaValue * segmentStepIndex) / segmentStepCount);
    for (let rowOffsetValue = -brushPixelRadius; rowOffsetValue <= brushPixelRadius; rowOffsetValue++) {
      const targetRowIndex = centerRowIndex + rowOffsetValue;
      if (targetRowIndex < 0 || targetRowIndex >= frameHeightPixels) continue;
      const halfRowLength = Math.floor(Math.sqrt(brushPixelRadius ** 2 - rowOffsetValue ** 2));
      const firstColumnIndex = Math.max(0, centerColumnIndex - halfRowLength);
      const lastColumnIndex = Math.min(frameWidthPixels - 1, centerColumnIndex + halfRowLength);
      if (firstColumnIndex <= lastColumnIndex)
        strokePixelMask.fill(
          1,
          targetRowIndex * frameWidthPixels + firstColumnIndex,
          targetRowIndex * frameWidthPixels + lastColumnIndex + 1,
        );
    }
  }
}
