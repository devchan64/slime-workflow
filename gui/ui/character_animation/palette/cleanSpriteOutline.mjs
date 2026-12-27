import { colorRole } from './paletteIds.mjs';
export const defaultMaskSettings = Object.freeze({
  globalTolerance: 10,
  outlineTolerance: 13,
  outlineDepth: 5,
});

// 프레임 경계와 이어진 투명 영역만 외부로 본다. 눈·옷 안쪽 구멍은 제외한다.
export function findOutlineSpecks(
  frameColorIndices,
  frameWidthPixels,
  colorHexValues,
  backgroundPixelMask,
  protectedPixelMask,
  maximumIslandSize,
  trimBrightTips,
  paletteColorRoles = {},
  outlineColorRoles = null,
  outlineDepthPixels = 0,
) {
  const framePixelCount = frameColorIndices.length;
  const removedPixelMask = new Uint8Array(framePixelCount);
  const expandOuterMask = outlineColorRoles && outlineDepthPixels > 0;
  if (!maximumIslandSize && !trimBrightTips && !expandOuterMask) return removedPixelMask;
  const brightPaletteEntries = [
    false,
    ...colorHexValues.map((colorHexToken) => {
      if (paletteColorRoles[colorHexToken] === colorRole.keep) return false;
      const packedColorValue = parseInt(colorHexToken, 16);
      const redChannelValue = packedColorValue >> 16;
      const greenChannelValue = (packedColorValue >> 8) & 255;
      const blueChannelValue = packedColorValue & 255;
      return (
        Math.min(redChannelValue, greenChannelValue, blueChannelValue) >= 128 &&
        Math.max(redChannelValue, greenChannelValue, blueChannelValue) -
          Math.min(redChannelValue, greenChannelValue, blueChannelValue) <=
          64
      );
    }),
  ];
  const pixelVisitState = new Uint8Array(framePixelCount);
  const pendingPixelQueue = new Uint32Array(framePixelCount);
  let pendingPixelCount = 0;
  function enqueueExteriorPixel(framePixelIndex) {
    if (backgroundPixelMask[framePixelIndex] && !pixelVisitState[framePixelIndex]) {
      pixelVisitState[framePixelIndex] = 1;
      pendingPixelQueue[pendingPixelCount++] = framePixelIndex;
    }
  }
  for (let framePixelIndex = 0; framePixelIndex < framePixelCount; framePixelIndex++) {
    if (
      framePixelIndex < frameWidthPixels ||
      framePixelIndex >= framePixelCount - frameWidthPixels ||
      framePixelIndex % frameWidthPixels === 0 ||
      framePixelIndex % frameWidthPixels === frameWidthPixels - 1
    )
      enqueueExteriorPixel(framePixelIndex);
  }
  function visitPixelNeighbors(framePixelIndex, enqueueNeighborPixel) {
    if (framePixelIndex % frameWidthPixels) enqueueNeighborPixel(framePixelIndex - 1);
    if (framePixelIndex % frameWidthPixels !== frameWidthPixels - 1)
      enqueueNeighborPixel(framePixelIndex + 1);
    if (framePixelIndex >= frameWidthPixels) enqueueNeighborPixel(framePixelIndex - frameWidthPixels);
    if (framePixelIndex + frameWidthPixels < framePixelCount)
      enqueueNeighborPixel(framePixelIndex + frameWidthPixels);
  }
  for (let queueReadIndex = 0; queueReadIndex < pendingPixelCount; queueReadIndex++)
    visitPixelNeighbors(pendingPixelQueue[queueReadIndex], enqueueExteriorPixel);

  // 각 단계 시작 시의 큐 끝을 고정해 상하좌우 한 겹씩만 확장한다.
  if (expandOuterMask) {
    const outlinePaletteEntries = [
      false,
      ...colorHexValues.map(
        (colorHexToken) =>
          outlineColorRoles[colorHexToken] === colorRole.background && paletteColorRoles[colorHexToken] !== colorRole.keep,
      ),
    ];
    function enqueueOutlinePixel(framePixelIndex) {
      if (
        pixelVisitState[framePixelIndex] ||
        backgroundPixelMask[framePixelIndex] ||
        protectedPixelMask?.[framePixelIndex] ||
        !outlinePaletteEntries[frameColorIndices[framePixelIndex]]
      )
        return;
      removedPixelMask[framePixelIndex] = 1;
      pixelVisitState[framePixelIndex] = 1;
      pendingPixelQueue[pendingPixelCount++] = framePixelIndex;
    }
    let queueReadIndex = 0;
    for (
      let currentDepthLevel = 0;
      currentDepthLevel < outlineDepthPixels && queueReadIndex < pendingPixelCount;
      currentDepthLevel++
    ) {
      const currentLayerEnd = pendingPixelCount;
      while (queueReadIndex < currentLayerEnd)
        visitPixelNeighbors(pendingPixelQueue[queueReadIndex++], enqueueOutlinePixel);
    }
    if (!maximumIslandSize && !trimBrightTips) return removedPixelMask;
  }
  // 전경은 대각선까지 연결한다. 가장 큰 덩어리와 보호 영역은 유지한다.
  let largestRegionSize = 0;
  let largestRegionPixels = [];
  for (let seedPixelIndex = 0; seedPixelIndex < framePixelCount; seedPixelIndex++) {
    if (backgroundPixelMask[seedPixelIndex] || pixelVisitState[seedPixelIndex]) continue;
    pendingPixelCount = 1;
    pendingPixelQueue[0] = seedPixelIndex;
    pixelVisitState[seedPixelIndex] = 2;
    let allPixelsBright = true,
      touchesFrameExterior = false;
    for (let queueReadIndex = 0; queueReadIndex < pendingPixelCount; queueReadIndex++) {
      const framePixelIndex = pendingPixelQueue[queueReadIndex];
      const pixelColumnIndex = framePixelIndex % frameWidthPixels;
      const isBrightPixel =
        brightPaletteEntries[frameColorIndices[framePixelIndex]] && !protectedPixelMask?.[framePixelIndex];
      if (!isBrightPixel) allPixelsBright = false;
      let exteriorNeighborCount = 0;
      for (let rowOffsetValue = -1; rowOffsetValue <= 1; rowOffsetValue++) {
        for (let columnOffsetValue = -1; columnOffsetValue <= 1; columnOffsetValue++) {
          const neighborPixelIndex = framePixelIndex + rowOffsetValue * frameWidthPixels + columnOffsetValue;
          if (
            pixelColumnIndex + columnOffsetValue < 0 ||
            pixelColumnIndex + columnOffsetValue >= frameWidthPixels ||
            neighborPixelIndex < 0 ||
            neighborPixelIndex >= framePixelCount
          )
            continue;
          if (pixelVisitState[neighborPixelIndex] === 1) exteriorNeighborCount++;
          if (!backgroundPixelMask[neighborPixelIndex] && !pixelVisitState[neighborPixelIndex]) {
            pixelVisitState[neighborPixelIndex] = 2;
            pendingPixelQueue[pendingPixelCount++] = neighborPixelIndex;
          }
        }
      }
      if (exteriorNeighborCount) touchesFrameExterior = true;
      if (trimBrightTips && isBrightPixel && exteriorNeighborCount >= 5)
        removedPixelMask[framePixelIndex] = 1;
    }
    const regionPixelIndices = pendingPixelQueue.subarray(0, pendingPixelCount);
    if (pendingPixelCount > largestRegionSize) {
      largestRegionSize = pendingPixelCount;
      largestRegionPixels = pendingPixelCount <= maximumIslandSize ? regionPixelIndices.slice() : [];
    }
    if (pendingPixelCount <= maximumIslandSize && allPixelsBright && touchesFrameExterior)
      for (const regionPixelIndex of regionPixelIndices) removedPixelMask[regionPixelIndex] = 1;
  }
  for (const regionPixelIndex of largestRegionPixels) removedPixelMask[regionPixelIndex] = 0;
  return removedPixelMask;
}
