import { WHITE_HEX, colorRole, maskMode, paletteView } from './paletteIds.mjs';
import { findBladeProtection } from "./bladeProtection.mjs";
import { classifyFootShadows } from "./footShadowIndices.mjs";
import { detectSpriteFace, createEyeGuard } from "./detectSpriteFace.mjs";
import {
  buildBackgroundMask,
  buildPaletteLookup,
  indexSpritePixels,
  cleanSpritePixels,
} from "./processSpritePalette.mjs";
import { createFrameRestorer } from "./restoreSpriteFrame.mjs";

export const paletteViewNames = {
  [paletteView.source]: "원본",
  [paletteView.palette]: "팔레트",
  [paletteView.transparent]: "투명 결과",
  [paletteView.mask]: "흑백 마스크",
  [paletteView.key]: "컬러키",
};
export const maskModeNames = {
  [maskMode.similar]: "전체 유사색 + 연결된 그림자",
  [maskMode.connected]: "배경색 + 연결된 그림자",
  [maskMode.white]: "배경색만",
  [maskMode.border]: "외곽에서 연결된 색만",
  [maskMode.all]: "배경·그림자 전체",
};
export const defaultColorRoles = {
  [WHITE_HEX]: colorRole.background,
  "948E8C": colorRole.shadow,
  BBB8B7: colorRole.shadow,
  D6D5D5: colorRole.shadow,
  E6E6E6: colorRole.shadow,
  F3F3F3: colorRole.shadow,
};
export const maxSheetPixelCount = 16777216;
export function validateFrameLayout(sourceSheetCanvas, columnCountValue, rowCountValue) {
  if (
    ![columnCountValue, rowCountValue].every(
      (gridCountValue) => Number.isInteger(gridCountValue) && gridCountValue > 0,
    ) ||
    columnCountValue * rowCountValue > 256 ||
    sourceSheetCanvas.width % columnCountValue ||
    sourceSheetCanvas.height % rowCountValue
  )
    throw Error("시트 크기를 나누어떨어지게 하는 열·행을 입력하세요. 최대 256프레임입니다.");
  return {
    frameWidthPixels: sourceSheetCanvas.width / columnCountValue,
    frameHeightPixels: sourceSheetCanvas.height / rowCountValue,
  };
}
export async function convertSheetFrames(
  sourceSheetCanvas,
  processingSettings,
  updateProgressMessage,
  abortSignalValue,
) {
  const { columnCountValue, rowCountValue, colorHexValues, restoreStrengthPercent, removeIsolatedPixels } =
    processingSettings;
  const frameGridLayout = validateFrameLayout(sourceSheetCanvas, columnCountValue, rowCountValue);
  const { processWholeSheet } = processingSettings;
  const frameWidthPixels = processWholeSheet ? sourceSheetCanvas.width : frameGridLayout.frameWidthPixels;
  const frameHeightPixels = processWholeSheet ? sourceSheetCanvas.height : frameGridLayout.frameHeightPixels;
  const sourcePixelContext = sourceSheetCanvas.getContext("2d", { willReadFrequently: true });
  const paletteLookupTable = buildPaletteLookup(colorHexValues);
  const frameFaceBounds = [],
    frameIndexList = [],
    frameShadowIndices = [],
    bladeGuards = [],
    paletteUsageCounts = new Uint32Array(colorHexValues.length + 1);
  const totalFrameCount = processWholeSheet ? 1 : columnCountValue * rowCountValue;
  const frameRestoreEngine = restoreStrengthPercent
    ? createFrameRestorer(frameWidthPixels, frameHeightPixels)
    : null;
  try {
    for (let currentFrameIndex = 0; currentFrameIndex < totalFrameCount; currentFrameIndex++) {
      updateProgressMessage(`팔레트 변환 중 · ${currentFrameIndex + 1} / ${totalFrameCount}`);
      await new Promise((resolveFrameDelay) => setTimeout(resolveFrameDelay, 10));
      abortSignalValue.throwIfAborted();
      const originalFrameBytes = sourcePixelContext.getImageData(
        (currentFrameIndex % columnCountValue) * frameWidthPixels,
        Math.floor(currentFrameIndex / columnCountValue) * frameHeightPixels,
        frameWidthPixels,
        frameHeightPixels,
      ).data;
      if (processWholeSheet) {
        // 색상과 마스크는 한 장에서 처리하되 얼굴 검출기는 셀마다 한 얼굴을 찾는다.
        const { frameWidthPixels: cellWidthPixels, frameHeightPixels: cellHeightPixels } = frameGridLayout;
        for (let cellFrameIndex = 0; cellFrameIndex < columnCountValue * rowCountValue; cellFrameIndex++) {
          updateProgressMessage(
            `시트 전체 · 얼굴 검출 ${cellFrameIndex + 1} / ${columnCountValue * rowCountValue}`,
          );
          await new Promise((resolveFrameDelay) => setTimeout(resolveFrameDelay, 0));
          abortSignalValue.throwIfAborted();
          const cellLeftPixel = (cellFrameIndex % columnCountValue) * cellWidthPixels;
          const cellTopPixel = Math.floor(cellFrameIndex / columnCountValue) * cellHeightPixels;
          const cellImageBytes = sourcePixelContext.getImageData(
            cellLeftPixel,
            cellTopPixel,
            cellWidthPixels,
            cellHeightPixels,
          ).data;
          const cellFaceBounds = detectSpriteFace(cellImageBytes, cellWidthPixels, cellHeightPixels);
          frameFaceBounds.push(
            cellFaceBounds && [
              cellLeftPixel + cellFaceBounds[0],
              cellTopPixel + cellFaceBounds[1],
              cellFaceBounds[2],
            ],
          );
        }
        updateProgressMessage("시트 전체 · 팔레트 변환 중");
      } else frameFaceBounds.push(detectSpriteFace(originalFrameBytes, frameWidthPixels, frameHeightPixels));
      frameShadowIndices.push(
        classifyFootShadows(
          originalFrameBytes,
          frameWidthPixels,
          frameGridLayout.frameWidthPixels,
          frameGridLayout.frameHeightPixels,
        ),
      );
      const restoredFrameBytes =
        frameRestoreEngine?.restoreFramePixels(originalFrameBytes) ?? originalFrameBytes;
      const originalColorIndices = indexSpritePixels(
        originalFrameBytes,
        restoredFrameBytes,
        restoreStrengthPercent,
        paletteLookupTable,
      );
      const frameColorIndices = removeIsolatedPixels
        ? cleanSpritePixels(originalColorIndices, frameWidthPixels, paletteLookupTable.colorDistanceTable)
        : originalColorIndices;
      if (processingSettings.protectBlade) {
        const guard = findBladeProtection(originalFrameBytes, frameWidthPixels,
          frameGridLayout.frameWidthPixels, frameGridLayout.frameHeightPixels);
        bladeGuards.push(guard);
        // 복원 필터가 밝은 금속을 흰 배경으로 바꾼 경우 원본 색으로 다시 양자화한다.
        for (let i = 0; i < guard.length; i++) {
          if (!guard[i]) continue;
          const j = i * 4;
          frameColorIndices[i] = paletteLookupTable.selectPaletteIndex(
            originalFrameBytes[j], originalFrameBytes[j + 1], originalFrameBytes[j + 2]);
        }
      }
      for (const frameColorIndex of frameColorIndices) paletteUsageCounts[frameColorIndex]++;
      frameIndexList.push(frameColorIndices);
    }
    return {
      ...processingSettings,
      frameWidthPixels,
      frameHeightPixels,
      frameIndexList,
      frameFaceBounds,
      frameShadowIndices,
      bladeGuards,
      paletteUsageCounts,
      colorDistanceTable: paletteLookupTable.colorDistanceTable,
    };
  } finally {
    frameRestoreEngine?.releaseFrameRestorer();
  }
}

export function selectFrameMask(
  frameColorIndices,
  convertedSheetData,
  paletteColorRoles,
  backgroundSelectionMode,
  protectedPixelMask,
) {
  const backgroundColorSet = new Set(),
    shadowColorSet = new Set();
  convertedSheetData.colorHexValues.forEach((colorHexToken, paletteIndexValue) => {
    if (paletteColorRoles[colorHexToken] === colorRole.background) backgroundColorSet.add(paletteIndexValue + 1);
    if (paletteColorRoles[colorHexToken] === colorRole.shadow) shadowColorSet.add(paletteIndexValue + 1);
  });
  return buildBackgroundMask(
    frameColorIndices,
    convertedSheetData.frameWidthPixels,
    backgroundColorSet,
    shadowColorSet,
    backgroundSelectionMode,
    protectedPixelMask,
  );
}

export function renderPaletteFrame(
  frameColorIndices,
  backgroundPixelMask,
  colorHexValues,
  selectedViewName,
  keyColorHex,
) {
  const packedColorValues = [0, ...colorHexValues.map((colorHexToken) => parseInt(colorHexToken, 16))];
  const frameOutputBytes = new Uint8ClampedArray(frameColorIndices.length * 4);
  // 0번은 원본 투명 픽셀이다. 배경 마스크는 별도이므로 출력 방식에 따라 투명 기준이 다르다.
  const transparentView = selectedViewName === paletteView.transparent;
  const paletteOnly = selectedViewName === paletteView.palette;
  const maskView = selectedViewName === paletteView.mask;
  const keyView = selectedViewName === paletteView.key;
  const packedKeyColor = parseInt(keyColorHex, 16);
  for (let framePixelIndex = 0; framePixelIndex < frameColorIndices.length; framePixelIndex++) {
    const frameColorIndex = frameColorIndices[framePixelIndex];
    const isBackgroundPixel = backgroundPixelMask[framePixelIndex];
    const pixelByteOffset = framePixelIndex * 4;
    if ((transparentView && isBackgroundPixel) || (paletteOnly && !frameColorIndex)) continue;
    let packedPixelColor = packedColorValues[frameColorIndex];
    if (maskView) packedPixelColor = isBackgroundPixel ? 0 : 0xffffff;
    else if (keyView && isBackgroundPixel) packedPixelColor = packedKeyColor;
    frameOutputBytes[pixelByteOffset] = packedPixelColor >> 16;
    frameOutputBytes[pixelByteOffset + 1] = (packedPixelColor >> 8) & 255;
    frameOutputBytes[pixelByteOffset + 2] = packedPixelColor & 255;
    frameOutputBytes[pixelByteOffset + 3] = 255;
  }
  return frameOutputBytes;
}

// 얼굴 사각형의 일부가 머리 바깥으로 걸치더라도 바깥 배경이 남지 않도록 한다.
export function resolveEyeProtection(convertedSheetData, sheetFrameIndex, paletteColorRoles) {
  const detectedFaceList = convertedSheetData.processWholeSheet
    ? convertedSheetData.frameFaceBounds.filter(Boolean)
    : [convertedSheetData.frameFaceBounds[sheetFrameIndex]].filter(Boolean);
  if (!detectedFaceList.length) return null;
  const frameColorIndices = convertedSheetData.frameIndexList[sheetFrameIndex];
  const exteriorPixelMask = selectFrameMask(
    frameColorIndices,
    convertedSheetData,
    paletteColorRoles,
    maskMode.border,
  );
  const combinedEyeGuard = new Uint8Array(frameColorIndices.length);
  for (const detectedFaceBounds of detectedFaceList)
    createEyeGuard(
      frameColorIndices,
      convertedSheetData.frameWidthPixels,
      detectedFaceBounds,
      exteriorPixelMask,
      combinedEyeGuard,
    );
  return combinedEyeGuard;
}
