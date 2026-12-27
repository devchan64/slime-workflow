import { WHITE_HEX, colorRole, maskMode } from './paletteIds.mjs';
// 8비트 인덱스 0은 투명 전용이다. 팔레트의 첫 색은 1부터 시작한다.
export function parseSpritePalette(paletteSourceText) {
  const colorHexValues = paletteSourceText
    .trim()
    .toUpperCase()
    .split(/[\s,;]+/)
    .map((colorHexToken) => colorHexToken.replace(/^#/, ""));
  if (
    colorHexValues.length > 255 ||
    colorHexValues.some((colorHexToken) => !/^[0-9A-F]{6}$/.test(colorHexToken))
  )
    throw Error("HEX 색상 1~255개를 입력하세요. 예시 #FFFFFF");
  if (new Set(colorHexValues).size !== colorHexValues.length) throw Error("팔레트의 중복 색상을 제거하세요.");
  return colorHexValues;
}

function convertSpriteColor(redChannelByte, greenChannelByte, blueChannelByte) {
  const [linearRedValue, linearGreenValue, linearBlueValue] = [
    redChannelByte,
    greenChannelByte,
    blueChannelByte,
  ].map((colorChannelValue) =>
    colorChannelValue <= 10 ? colorChannelValue / 3294.6 : ((colorChannelValue / 255 + 0.055) / 1.055) ** 2.4,
  );
  const longConeValue = Math.cbrt(
    0.41222 * linearRedValue + 0.53633 * linearGreenValue + 0.05145 * linearBlueValue,
  );
  const mediumConeValue = Math.cbrt(
    0.2119 * linearRedValue + 0.6807 * linearGreenValue + 0.1074 * linearBlueValue,
  );
  const shortConeValue = Math.cbrt(
    0.0883 * linearRedValue + 0.28172 * linearGreenValue + 0.62998 * linearBlueValue,
  );
  return [
    0.21045 * longConeValue + 0.79362 * mediumConeValue - 0.00407 * shortConeValue,
    1.978 * longConeValue - 2.42859 * mediumConeValue + 0.45059 * shortConeValue,
    0.0259 * longConeValue + 0.78277 * mediumConeValue - 0.80867 * shortConeValue,
  ];
}
function squaredColorDistance(firstColorLab, secondColorLab) {
  return (
    (firstColorLab[0] - secondColorLab[0]) ** 2 +
    (firstColorLab[1] - secondColorLab[1]) ** 2 +
    (firstColorLab[2] - secondColorLab[2]) ** 2
  );
}

export function buildPaletteLookup(colorHexValues) {
  const paletteColorLabs = colorHexValues.map((colorHexToken) => {
    const packedColorValue = parseInt(colorHexToken, 16);
    return convertSpriteColor(packedColorValue >> 16, (packedColorValue >> 8) & 255, packedColorValue & 255);
  });
  const colorDistanceTable = paletteColorLabs.map((firstColorLab) =>
    paletteColorLabs.map((secondColorLab) => squaredColorDistance(firstColorLab, secondColorLab)),
  );
  const nearestColorCache = new Map();
  function selectPaletteIndex(redChannelByte, greenChannelByte, blueChannelByte) {
    const packedColorValue = (redChannelByte << 16) | (greenChannelByte << 8) | blueChannelByte;
    if (nearestColorCache.has(packedColorValue)) return nearestColorCache.get(packedColorValue);
    const sourcePixelLab = convertSpriteColor(redChannelByte, greenChannelByte, blueChannelByte);
    let bestColorDistance = Infinity,
      selectedColorIndex = 0;
    for (let paletteIndexValue = 0; paletteIndexValue < paletteColorLabs.length; paletteIndexValue++) {
      const currentColorDistance = squaredColorDistance(sourcePixelLab, paletteColorLabs[paletteIndexValue]);
      if (currentColorDistance < bestColorDistance) {
        bestColorDistance = currentColorDistance;
        selectedColorIndex = paletteIndexValue + 1;
      }
    }
    if (nearestColorCache.size < 100000) nearestColorCache.set(packedColorValue, selectedColorIndex);
    return selectedColorIndex;
  }
  return { selectPaletteIndex, colorDistanceTable };
}

export function indexSpritePixels(
  originalFrameBytes,
  restoredFrameBytes,
  restoreStrengthPercent,
  paletteLookupTable,
) {
  const frameColorIndices = new Uint8Array(originalFrameBytes.length / 4);
  function blendColorChannel(channelByteOffset) {
    return Math.round(
      ((100 - restoreStrengthPercent) * originalFrameBytes[channelByteOffset] +
        restoreStrengthPercent * restoredFrameBytes[channelByteOffset]) /
        100,
    );
  }
  for (let pixelByteOffset = 0; pixelByteOffset < originalFrameBytes.length; pixelByteOffset += 4) {
    if (originalFrameBytes[pixelByteOffset + 3] < 128) continue;
    frameColorIndices[pixelByteOffset / 4] = paletteLookupTable.selectPaletteIndex(
      blendColorChannel(pixelByteOffset),
      blendColorChannel(pixelByteOffset + 1),
      blendColorChannel(pixelByteOffset + 2),
    );
  }
  return frameColorIndices;
}

export function cleanSpritePixels(frameColorIndices, frameWidthPixels, colorDistanceTable) {
  const outputColorIndices = frameColorIndices.slice();
  const neighborIndexOffsets = [
    -1,
    1,
    -frameWidthPixels,
    frameWidthPixels,
    -frameWidthPixels - 1,
    frameWidthPixels + 1,
    -frameWidthPixels + 1,
    frameWidthPixels - 1,
  ];
  // 서로 인접한 픽셀을 동시에 교체하지 않도록 체커보드 두 번으로 나눈다.
  for (let checkerboardPhaseIndex = 0; checkerboardPhaseIndex < 2; checkerboardPhaseIndex++) {
    for (
      let framePixelIndex = frameWidthPixels + 1;
      framePixelIndex < frameColorIndices.length - frameWidthPixels - 1;
      framePixelIndex++
    ) {
      const pixelColumnIndex = framePixelIndex % frameWidthPixels;
      const currentPixelColor = frameColorIndices[framePixelIndex];
      if (
        !currentPixelColor ||
        !pixelColumnIndex ||
        pixelColumnIndex === frameWidthPixels - 1 ||
        ((pixelColumnIndex + Math.floor(framePixelIndex / frameWidthPixels)) & 1) !== checkerboardPhaseIndex
      )
        continue;
      if (
        neighborIndexOffsets.some(
          (neighborIndexOffset, neighborOrderIndex) =>
            neighborOrderIndex < 4 &&
            (frameColorIndices[framePixelIndex + neighborIndexOffset] === currentPixelColor ||
              outputColorIndices[framePixelIndex + neighborIndexOffset] === currentPixelColor),
        )
      )
        continue;
      const surroundingPixelColors = neighborIndexOffsets.map(
        (neighborIndexOffset) => outputColorIndices[framePixelIndex + neighborIndexOffset],
      );
      if (
        surroundingPixelColors.includes(0) ||
        (surroundingPixelColors[4] === currentPixelColor &&
          surroundingPixelColors[5] === currentPixelColor) ||
        (surroundingPixelColors[6] === currentPixelColor && surroundingPixelColors[7] === currentPixelColor)
      )
        continue;
      const candidateColorDistances = colorDistanceTable[currentPixelColor - 1];
      const replacementColorIndex = surroundingPixelColors
        .slice(0, 4)
        .reduce((closestColorIndex, nextColorIndex) =>
          candidateColorDistances[nextColorIndex - 1] < candidateColorDistances[closestColorIndex - 1]
            ? nextColorIndex
            : closestColorIndex,
        );
      if (candidateColorDistances[replacementColorIndex - 1] <= 0.1 ** 2)
        outputColorIndices[framePixelIndex] = replacementColorIndex;
    }
  }
  return outputColorIndices;
}

export function buildBackgroundMask(
  frameColorIndices,
  frameWidthPixels,
  backgroundColorSet,
  shadowColorSet,
  backgroundSelectionMode,
  protectedPixelMask,
) {
  const backgroundPixelMask = new Uint8Array(frameColorIndices.length);
  const pendingPixelQueue = new Uint32Array(frameColorIndices.length);
  let pendingQueueLength = 0;
  function enqueueMaskPixel(framePixelIndex) {
    if (!backgroundPixelMask[framePixelIndex] && !protectedPixelMask?.[framePixelIndex]) {
      backgroundPixelMask[framePixelIndex] = 1;
      pendingPixelQueue[pendingQueueLength++] = framePixelIndex;
    }
  }
  for (let framePixelIndex = 0; framePixelIndex < frameColorIndices.length; framePixelIndex++) {
    const frameColorIndex = frameColorIndices[framePixelIndex];
    const onFrameBoundary =
      framePixelIndex < frameWidthPixels ||
      framePixelIndex >= frameColorIndices.length - frameWidthPixels ||
      framePixelIndex % frameWidthPixels === 0 ||
      framePixelIndex % frameWidthPixels === frameWidthPixels - 1;
    if (
      !frameColorIndex ||
      (backgroundColorSet.has(frameColorIndex) &&
        (backgroundSelectionMode !== maskMode.border || onFrameBoundary)) ||
      (backgroundSelectionMode === maskMode.all && shadowColorSet.has(frameColorIndex))
    )
      enqueueMaskPixel(framePixelIndex);
  }
  function extendMaskPixel(framePixelIndex) {
    const frameColorIndex = frameColorIndices[framePixelIndex];
    if (shadowColorSet.has(frameColorIndex) || backgroundColorSet.has(frameColorIndex))
      enqueueMaskPixel(framePixelIndex);
  }
  if (backgroundSelectionMode === maskMode.connected || backgroundSelectionMode === maskMode.border) {
    for (let pendingQueueIndex = 0; pendingQueueIndex < pendingQueueLength; pendingQueueIndex++) {
      const framePixelIndex = pendingPixelQueue[pendingQueueIndex];
      if (framePixelIndex % frameWidthPixels) extendMaskPixel(framePixelIndex - 1);
      if (framePixelIndex % frameWidthPixels !== frameWidthPixels - 1) extendMaskPixel(framePixelIndex + 1);
      if (framePixelIndex >= frameWidthPixels) extendMaskPixel(framePixelIndex - frameWidthPixels);
      if (framePixelIndex + frameWidthPixels < frameColorIndices.length)
        extendMaskPixel(framePixelIndex + frameWidthPixels);
    }
  }
  return backgroundPixelMask;
}

// 처음 지정한 배경색만 기준으로 삼아 유사색이 연쇄적으로 늘어나지 않게 한다.
export function expandBackgroundRoles(
  convertedSheetData,
  paletteColorRoles,
  backgroundColorTolerance,
  whiteColorTolerance = backgroundColorTolerance,
) {
  const { colorHexValues, colorDistanceTable } = convertedSheetData;
  const backgroundColorIndices = colorHexValues.flatMap((colorHexToken, paletteIndexValue) =>
    paletteColorRoles[colorHexToken] === colorRole.background ? [paletteIndexValue] : [],
  );
  const expandedColorRoles = { ...paletteColorRoles };
  const maximumColorDistance = (backgroundColorTolerance / 100) ** 2;
  const maximumWhiteDistance = (whiteColorTolerance / 100) ** 2;
  // 자동 추출한 팔레트에 순백이 없어도 지정된 흰 배경을 기준으로 비교한다.
  const missingWhiteReference =
    paletteColorRoles[WHITE_HEX] === colorRole.background && !colorHexValues.includes(WHITE_HEX)
      ? convertSpriteColor(255, 255, 255)
      : null;
  colorHexValues.forEach((colorHexToken, paletteIndexValue) => {
    if (paletteColorRoles[colorHexToken] === colorRole.keep) return;
    if (missingWhiteReference) {
      const packedColorValue = parseInt(colorHexToken, 16);
      const paletteEntryLab = convertSpriteColor(
        packedColorValue >> 16,
        (packedColorValue >> 8) & 255,
        packedColorValue & 255,
      );
      if (squaredColorDistance(missingWhiteReference, paletteEntryLab) <= maximumWhiteDistance)
        expandedColorRoles[colorHexToken] = colorRole.background;
    }
    if (
      backgroundColorIndices.some(
        (backgroundColorIndex) =>
          colorDistanceTable[backgroundColorIndex][paletteIndexValue] <=
          (colorHexValues[backgroundColorIndex] === WHITE_HEX ? maximumWhiteDistance : maximumColorDistance),
      )
    )
      expandedColorRoles[colorHexToken] = colorRole.background;
  });
  return expandedColorRoles;
}
