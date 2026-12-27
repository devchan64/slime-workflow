import { colorRole } from './paletteIds.mjs';
// 라이트아머의 밝은 잔상을 가까운 어두운 머리색으로 교체한다.
// 원본 인덱스만 참조해 순회 방향에 따른 색 번짐을 막는다.
const hairSampleOffsets = [];
for (let rowOffsetValue = -7; rowOffsetValue <= 7; rowOffsetValue++) {
  for (let columnOffsetValue = -7; columnOffsetValue <= 7; columnOffsetValue++) {
    const squaredPixelDistance = rowOffsetValue ** 2 + columnOffsetValue ** 2;
    if (squaredPixelDistance <= 49)
      hairSampleOffsets.push({ rowOffsetValue, columnOffsetValue, squaredPixelDistance });
  }
}
hairSampleOffsets.sort(
  (firstPixelOffset, secondPixelOffset) =>
    firstPixelOffset.squaredPixelDistance - secondPixelOffset.squaredPixelDistance,
);

export function correctHairOutline(
  sheetFrameData,
  sheetFrameIndex,
  backgroundPixelMask,
  protectedPixelMask,
  paletteColorRoles = {},
) {
  const {
    frameWidthPixels,
    frameHeightPixels,
    frameFaceBounds,
    frameIndexList,
    colorHexValues,
    processWholeSheet,
  } = sheetFrameData;
  const sourceColorIndices = frameIndexList[sheetFrameIndex];
  const cellWidthPixels = processWholeSheet
    ? frameWidthPixels / sheetFrameData.columnCountValue
    : frameWidthPixels;
  const cellHeightPixels = processWholeSheet
    ? frameHeightPixels / sheetFrameData.rowCountValue
    : frameHeightPixels;
  const detectedFaceList = processWholeSheet ? frameFaceBounds : [frameFaceBounds[sheetFrameIndex]];
  let outputColorIndices = sourceColorIndices;
  let changedPixelCount = 0;
  const paletteColorInfo = [
    null,
    ...colorHexValues.map((colorHexToken) => {
      const packedColorValue = parseInt(colorHexToken, 16);
      const redChannelValue = packedColorValue >> 16;
      const greenChannelValue = (packedColorValue >> 8) & 255;
      return {
        greenChannelValue,
        isDarkSample: greenChannelValue < 84 && redChannelValue < 139,
        isBrightCandidate:
          greenChannelValue >= 103 &&
          redChannelValue - greenChannelValue <= 43 &&
          paletteColorRoles[colorHexToken] !== colorRole.keep,
      };
    }),
  ];
  detectedFaceList.forEach((detectedFaceBounds, cellFrameIndex) => {
    if (!detectedFaceBounds) return;
    const [faceLeftPixel, faceTopPixel, faceSizePixels] = detectedFaceBounds;
    const cellLeftPixel = (cellFrameIndex * cellWidthPixels) % frameWidthPixels;
    const cellTopPixel = Math.floor((cellFrameIndex * cellWidthPixels) / frameWidthPixels) * cellHeightPixels;
    const cellRightPixel = cellLeftPixel + cellWidthPixels;
    const cellBottomPixel = cellTopPixel + cellHeightPixels;
    for (
      let pixelRowIndex = Math.max(cellTopPixel, faceTopPixel - faceSizePixels);
      pixelRowIndex < Math.min(cellBottomPixel, faceTopPixel + 0.96 * faceSizePixels);
      pixelRowIndex++
    ) {
      for (
        let pixelColumnIndex = Math.max(cellLeftPixel, faceLeftPixel - faceSizePixels);
        pixelColumnIndex < Math.min(cellRightPixel, faceLeftPixel + 1.5 * faceSizePixels);
        pixelColumnIndex++
      ) {
        const framePixelIndex = pixelRowIndex * frameWidthPixels + pixelColumnIndex;
        if (
          backgroundPixelMask[framePixelIndex] ||
          protectedPixelMask?.[framePixelIndex] ||
          !paletteColorInfo[sourceColorIndices[framePixelIndex]]?.isBrightCandidate
        )
          continue;
        const relativeFaceColumn = (pixelColumnIndex - faceLeftPixel) / faceSizePixels;
        const relativeFaceRow = (pixelRowIndex - faceTopPixel) / faceSizePixels;
        if (
          relativeFaceColumn < 0.81 &&
          ((relativeFaceRow > 0.12 && relativeFaceColumn > 0.01) ||
            (relativeFaceRow > 0.55 && relativeFaceColumn > -0.035))
        )
          continue;
        let touchesTransparentPixel = false;
        const nearbyColorIndices = [];
        for (const { rowOffsetValue, columnOffsetValue } of hairSampleOffsets) {
          const sampleColumnIndex = pixelColumnIndex + columnOffsetValue;
          const sampleRowIndex = pixelRowIndex + rowOffsetValue;
          if (
            sampleColumnIndex < cellLeftPixel ||
            sampleColumnIndex >= cellRightPixel ||
            sampleRowIndex < cellTopPixel ||
            sampleRowIndex >= cellBottomPixel
          )
            continue;
          const samplePixelIndex = sampleRowIndex * frameWidthPixels + sampleColumnIndex;
          const sampleColorIndex = sourceColorIndices[samplePixelIndex];
          if (backgroundPixelMask[samplePixelIndex] || !sampleColorIndex) touchesTransparentPixel = true;
          else if (nearbyColorIndices.length < 5 && paletteColorInfo[sampleColorIndex].isDarkSample)
            nearbyColorIndices.push(sampleColorIndex);
          if (touchesTransparentPixel && nearbyColorIndices.length === 5) break;
        }
        if (!touchesTransparentPixel || nearbyColorIndices.length < 2) continue;
        nearbyColorIndices.sort(
          (firstColorIndex, secondColorIndex) =>
            paletteColorInfo[firstColorIndex].greenChannelValue -
            paletteColorInfo[secondColorIndex].greenChannelValue,
        );
        if (!changedPixelCount) outputColorIndices = sourceColorIndices.slice();
        outputColorIndices[framePixelIndex] = nearbyColorIndices[nearbyColorIndices.length >> 1];
        changedPixelCount++;
      }
    }
  });
  return { outputColorIndices, changedPixelCount };
}
