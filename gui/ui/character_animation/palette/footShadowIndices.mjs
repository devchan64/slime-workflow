import { colorRole } from './paletteIds.mjs';
// 색상 팔레트와 별도 배열을 사용해 사용자 팔레트가 255색이어도 충돌하지 않는다.
const whiteBackgroundIndex = 65;
const lightShadowIndex = 66;
const darkShadowIndex = 67;

export function classifyFootShadows(originalFrameBytes, frameWidthPixels, cellWidthPixels, cellHeightPixels) {
  const framePixelCount = originalFrameBytes.length / 4;
  const shadowIndexValues = new Uint8Array(framePixelCount);
  // 768px 원본에서 검증한 하단 117줄을 프레임 높이에 비례해 적용한다.
  const bandHeightPixels = Math.max(1, Math.round((cellHeightPixels * 117) / 768));
  const candidateIndexValues = new Uint8Array(cellWidthPixels * bandHeightPixels);
  const pendingPixelQueue = new Uint32Array(candidateIndexValues.length);
  for (
    let cellBottomRow = cellHeightPixels;
    cellBottomRow <= framePixelCount / frameWidthPixels;
    cellBottomRow += cellHeightPixels
  ) {
    for (let cellLeftColumn = 0; cellLeftColumn < frameWidthPixels; cellLeftColumn += cellWidthPixels) {
      const bandPixelOffset = (cellBottomRow - bandHeightPixels) * frameWidthPixels + cellLeftColumn;
      let pendingPixelCount = 0;
      candidateIndexValues.fill(0);
      function enqueueShadowPixel(bandPixelIndex) {
        const candidateColorIndex = candidateIndexValues[bandPixelIndex];
        if (!candidateColorIndex) return;
        candidateIndexValues[bandPixelIndex] = 0;
        pendingPixelQueue[pendingPixelCount++] = bandPixelIndex;
        const framePixelIndex =
          bandPixelOffset +
          Math.floor(bandPixelIndex / cellWidthPixels) * frameWidthPixels +
          (bandPixelIndex % cellWidthPixels);
        shadowIndexValues[framePixelIndex] = candidateColorIndex;
      }
      for (let bandRowIndex = 0; bandRowIndex < bandHeightPixels; bandRowIndex++) {
        for (let cellColumnIndex = 0; cellColumnIndex < cellWidthPixels; cellColumnIndex++) {
          const pixelByteOffset = (bandPixelOffset + bandRowIndex * frameWidthPixels + cellColumnIndex) * 4;
          if (originalFrameBytes[pixelByteOffset + 3] < 128) continue;
          const redChannelValue = originalFrameBytes[pixelByteOffset],
            greenChannelValue = originalFrameBytes[pixelByteOffset + 1],
            blueChannelValue = originalFrameBytes[pixelByteOffset + 2];
          const lowestChannelValue = Math.min(redChannelValue, greenChannelValue, blueChannelValue);
          if (
            greenChannelValue < 58 ||
            Math.max(redChannelValue, greenChannelValue, blueChannelValue) - lowestChannelValue > 22
          )
            continue;
          const bandPixelIndex = bandRowIndex * cellWidthPixels + cellColumnIndex;
          candidateIndexValues[bandPixelIndex] =
            lowestChannelValue >= 246
              ? whiteBackgroundIndex
              : greenChannelValue >= 155
                ? lightShadowIndex
                : darkShadowIndex;
          if (
            candidateIndexValues[bandPixelIndex] === whiteBackgroundIndex &&
            (cellColumnIndex === 0 ||
              cellColumnIndex === cellWidthPixels - 1 ||
              bandRowIndex === bandHeightPixels - 1)
          )
            enqueueShadowPixel(bandPixelIndex);
        }
      }
      // 하단 띠의 윗변은 인위적인 경계다. 좌우와 바닥의 흰 배경만 시작점으로 삼는다.
      for (let queueReadIndex = 0; queueReadIndex < pendingPixelCount; queueReadIndex++) {
        const bandPixelIndex = pendingPixelQueue[queueReadIndex];
        if (bandPixelIndex % cellWidthPixels) enqueueShadowPixel(bandPixelIndex - 1);
        if (bandPixelIndex % cellWidthPixels !== cellWidthPixels - 1) enqueueShadowPixel(bandPixelIndex + 1);
        if (bandPixelIndex >= cellWidthPixels) enqueueShadowPixel(bandPixelIndex - cellWidthPixels);
        if (bandPixelIndex + cellWidthPixels < candidateIndexValues.length)
          enqueueShadowPixel(bandPixelIndex + cellWidthPixels);
      }
    }
  }
  return shadowIndexValues;
}

export function mergeFootShadowMask(
  sheetFrameData,
  sheetFrameIndex,
  backgroundPixelMask,
  protectedPixelMask,
  paletteColorRoles,
) {
  const shadowIndexValues = sheetFrameData.frameShadowIndices[sheetFrameIndex];
  const frameColorIndices = sheetFrameData.frameIndexList[sheetFrameIndex];
  const additionalShadowPixels = [];
  for (let framePixelIndex = 0; framePixelIndex < shadowIndexValues.length; framePixelIndex++) {
    if (
      !shadowIndexValues[framePixelIndex] ||
      backgroundPixelMask[framePixelIndex] ||
      protectedPixelMask?.[framePixelIndex]
    )
      continue;
    const colorHexToken = sheetFrameData.colorHexValues[frameColorIndices[framePixelIndex] - 1];
    if (paletteColorRoles[colorHexToken] === colorRole.keep) continue;
    backgroundPixelMask[framePixelIndex] = 1;
    additionalShadowPixels.push(framePixelIndex);
  }
  return additionalShadowPixels;
}
