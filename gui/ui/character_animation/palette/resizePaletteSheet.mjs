import * as gifEncoderModule from "gifenc";
const quantize = gifEncoderModule.quantize ?? gifEncoderModule.default.quantize;
import { buildPaletteLookup } from "./processSpritePalette.mjs";
import { maxSheetPixelCount } from "./composeSpriteSheet.mjs";

const minimumOutputPadding = 2;

export function validateResizeLayout(sourceWidthPixels, sourceHeightPixels, settings) {
  const { columns, rows, width, height } = settings;
  if (
    ![width, height, columns, rows].every((value) => Number.isInteger(value) && value > 0) ||
    sourceWidthPixels % columns ||
    sourceHeightPixels % rows ||
    columns * rows > 256
  )
    throw Error("열·행과 목표 크기에 양의 정수를 입력하세요.");
  const margin = settings.processing?.margin ?? 2;
  if (!Number.isInteger(margin) || margin < 0 || margin > 8192)
    throw Error("여백은 0~8192px 정수로 입력하세요.");
  const cellWidthPixels = sourceWidthPixels / columns,
    cellHeightPixels = sourceHeightPixels / rows;
  const samplingScaleValue = Math.max(cellWidthPixels / width, cellHeightPixels / height);
  if (samplingScaleValue < 1) throw Error("목표 크기가 원본 프레임보다 큽니다. 축소할 크기를 입력하세요.");
  if (width * columns * height * rows > maxSheetPixelCount || Math.max(width * columns, height * rows) > 8192)
    throw Error("출력 시트가 1,677만 픽셀 또는 긴 변 8192px을 초과합니다.");
  return { cellWidthPixels, cellHeightPixels, samplingScaleValue, margin };
}

// 모든 칸에 같은 좌표 변환을 적용해 프레임 간 움직임을 유지한다.
export function fitSheetBounds({ data, width, height }, layout, settings) {
  const { cellWidthPixels: w, cellHeightPixels: h, margin } = layout;
  let left = w,
    top = h,
    right = 0,
    bottom = 0;
  for (let y = 0; y < height; y++) {
    const row = y % h;
    for (let x = 0, alpha = y * width * 4 + 3; x < width; x++, alpha += 4) {
      if (!data[alpha]) continue;
      const col = x % w;
      left = Math.min(left, col);
      right = Math.max(right, col + 1);
      top = Math.min(top, row);
      bottom = Math.max(bottom, row + 1);
    }
  }
  if (!right) throw Error("시트 전체가 투명합니다. 마스크를 확인하세요.");
  // 작은 색상 견본은 최소 한 픽셀을 남긴다. 일반 출력은 원본 여백과 별개로 사방 2px을 확보한다.
  const outputPaddingPixels = Math.min(minimumOutputPadding, Math.floor((Math.min(settings.width, settings.height) - 1) / 2));
  const contentLeftPixel = left;
  const contentRightPixel = right;
  const contentTopPixel = top;
  const contentBottomPixel = bottom;
  left = Math.max(0, left - margin);
  right = Math.min(w, right + margin);
  top = Math.max(0, top - margin);
  bottom = Math.min(h, bottom + margin);
  const scale = Math.max(
    1, (right - left) / settings.width, (bottom - top) / settings.height,
    (contentRightPixel - contentLeftPixel) / (settings.width - 2 * outputPaddingPixels),
    (contentBottomPixel - contentTopPixel) / (settings.height - 2 * outputPaddingPixels),
  );
  // 원본 경계에서 한쪽 여백이 잘렸을 때에도 그림이 출력 여백 안으로 들어오게 한다.
  function fitSamplingOrigin(centeredOriginValue, contentStartPixel, contentEndPixel, outputSizePixels) {
    return Math.min(contentStartPixel - outputPaddingPixels * scale,
      Math.max(centeredOriginValue, contentEndPixel - (outputSizePixels - outputPaddingPixels) * scale));
  }
  return {
    ...layout,
    samplingScaleValue: scale,
    outputPaddingPixels,
    originX: fitSamplingOrigin((left + right - settings.width * scale) / 2, contentLeftPixel, contentRightPixel, settings.width),
    originY: fitSamplingOrigin((top + bottom - settings.height * scale) / 2, contentTopPixel, contentBottomPixel, settings.height),
  };
}

// 프레임 중앙에 맞추고 각 출력 픽셀이 덮는 원본 면적을 적분한다. 투명색은 RGB 평균에서 제외한다.
function sampleFramePixels(sourceImageData, settings, layout, cellFrameIndex) {
  const { width, height, columns } = settings;
  const { cellWidthPixels, cellHeightPixels, samplingScaleValue: scale } = layout;
  const sourceLeftPixel = (cellFrameIndex % columns) * cellWidthPixels;
  const sourceTopPixel = Math.floor(cellFrameIndex / columns) * cellHeightPixels;
  const outputFrameBytes = new Uint8ClampedArray(width * height * 4);
  const { outputPaddingPixels } = layout;
  for (let targetRowIndex = outputPaddingPixels; targetRowIndex < height - outputPaddingPixels; targetRowIndex++) {
    const topEdgeValue = layout.originY + targetRowIndex * scale;
    const bottomEdgeValue = Math.min(topEdgeValue + scale, cellHeightPixels);
    for (let targetColumnIndex = outputPaddingPixels; targetColumnIndex < width - outputPaddingPixels; targetColumnIndex++) {
      const leftEdgeValue = layout.originX + targetColumnIndex * scale;
      const rightEdgeValue = Math.min(leftEdgeValue + scale, cellWidthPixels);
      let redWeightSum = 0,
        greenWeightSum = 0,
        blueWeightSum = 0,
        opaqueAreaSum = 0;
      for (let rowIndex = Math.max(0, Math.floor(topEdgeValue)); rowIndex < bottomEdgeValue; rowIndex++) {
        const verticalOverlapValue =
          Math.min(rowIndex + 1, bottomEdgeValue) - Math.max(rowIndex, topEdgeValue);
        for (
          let columnIndex = Math.max(0, Math.floor(leftEdgeValue));
          columnIndex < rightEdgeValue;
          columnIndex++
        ) {
          const byteOffset =
            ((sourceTopPixel + rowIndex) * sourceImageData.width + sourceLeftPixel + columnIndex) * 4;
          const pixelAreaWeight =
            (verticalOverlapValue *
              (Math.min(columnIndex + 1, rightEdgeValue) - Math.max(columnIndex, leftEdgeValue)) *
              sourceImageData.data[byteOffset + 3]) /
            255;
          opaqueAreaSum += pixelAreaWeight;
          redWeightSum += sourceImageData.data[byteOffset] * pixelAreaWeight;
          greenWeightSum += sourceImageData.data[byteOffset + 1] * pixelAreaWeight;
          blueWeightSum += sourceImageData.data[byteOffset + 2] * pixelAreaWeight;
        }
      }
      if (opaqueAreaSum * 2 < scale * scale) continue;
      outputFrameBytes.set(
        [
          Math.round(redWeightSum / opaqueAreaSum),
          Math.round(greenWeightSum / opaqueAreaSum),
          Math.round(blueWeightSum / opaqueAreaSum),
          255,
        ],
        (targetRowIndex * width + targetColumnIndex) * 4,
      );
    }
  }
  return outputFrameBytes;
}

function packColorHex(colorChannels) {
  return colorChannels
    .map((value) => value.toString(16).padStart(2, "0"))
    .join("")
    .toUpperCase();
}

export async function extractSpritePalette(data, yieldProgressUpdate = async () => {}) {
  const unique = new Set();
  let hasWhite = false;
  for (let i = 0; i < data.length; i += 4) {
    if (data[i + 3] < 128) continue;
    const rgb = (data[i] << 16) | (data[i + 1] << 8) | data[i + 2];
    if (unique.size <= 64) unique.add(rgb);
    if (rgb === 0xffffff) hasWhite = true;
  }
  if (!unique.size) throw Error("시트에서 불투명한 색을 찾지 못했습니다.");
  if (unique.size <= 64) return Array.from(unique, (rgb) => rgb.toString(16).padStart(6, "0").toUpperCase());
  const colors = await optimizeSheetPalette([data], hasWhite ? 63 : 64, yieldProgressUpdate, true);
  if (hasWhite) colors.unshift("FFFFFF");
  return colors;
}

async function optimizeSheetPalette(
  framePixelArrays,
  maximumColorCount,
  yieldProgressUpdate,
  excludeWhite = false,
) {
  const include = (bytes, i) =>
    bytes[i] >= 128 &&
    !(excludeWhite && bytes[i - 3] === 255 && bytes[i - 2] === 255 && bytes[i - 1] === 255);
  let opaquePixelCount = 0;
  for (const framePixelBytes of framePixelArrays)
    for (let index = 3; index < framePixelBytes.length; index += 4)
      if (include(framePixelBytes, index)) opaquePixelCount++;
  if (!opaquePixelCount) throw Error("축소 후 남은 픽셀이 없습니다. 마스크 또는 목표 크기를 확인하세요.");
  const samplePixelCount = Math.min(opaquePixelCount, 100000);
  const samplePixelBytes = new Uint8Array(samplePixelCount * 4);
  let currentSampleIndex = 0,
    currentOpaqueIndex = 0;
  for (const framePixelBytes of framePixelArrays) {
    for (let index = 0; index < framePixelBytes.length; index += 4) {
      if (!include(framePixelBytes, index + 3)) continue;
      if (currentOpaqueIndex++ !== Math.floor((currentSampleIndex * opaquePixelCount) / samplePixelCount))
        continue;
      samplePixelBytes.set(framePixelBytes.subarray(index, index + 4), currentSampleIndex++ * 4);
    }
  }
  let colorHexValues =
    maximumColorCount === 1
      ? ["000000"]
      : quantize(samplePixelBytes, maximumColorCount, { format: "rgb565" }).map(packColorHex);
  for (let iterationIndex = 0; iterationIndex < 10; iterationIndex++) {
    await yieldProgressUpdate(`공통 팔레트 최적화 · ${iterationIndex + 1}/10`);
    const { selectPaletteIndex } = buildPaletteLookup(colorHexValues);
    const channelSumValues = colorHexValues.map(() => [0, 0, 0, 0]);
    for (let index = 0; index < samplePixelBytes.length; index += 4) {
      const colorSums =
        channelSumValues[
          selectPaletteIndex(
            samplePixelBytes[index],
            samplePixelBytes[index + 1],
            samplePixelBytes[index + 2],
          ) - 1
        ];
      for (let channel = 0; channel < 3; channel++) colorSums[channel] += samplePixelBytes[index + channel];
      colorSums[3]++;
    }
    const nextColorValues = channelSumValues.map((sums, index) =>
      sums[3]
        ? packColorHex(sums.slice(0, 3).map((value) => Math.round(value / sums[3])))
        : colorHexValues[index],
    );
    if (nextColorValues.join() === colorHexValues.join()) break;
    colorHexValues = nextColorValues;
  }
  return [...new Set(colorHexValues)];
}

export function cleanReducedPixels(sourceIndices, frameWidthPixels, paletteRgbValues) {
  const outputIndices = sourceIndices.slice();
  for (let index = frameWidthPixels; index < sourceIndices.length - frameWidthPixels; index++) {
    const centerIndex = sourceIndices[index];
    if (!centerIndex || index % frameWidthPixels === 0 || index % frameWidthPixels === frameWidthPixels - 1)
      continue;
    const neighborIndices = [
      sourceIndices[index - 1],
      sourceIndices[index + 1],
      sourceIndices[index - frameWidthPixels],
      sourceIndices[index + frameWidthPixels],
    ];
    if (neighborIndices.includes(0) || neighborIndices.includes(centerIndex)) continue;
    const replacementIndex = neighborIndices.find(
      (value, position) => neighborIndices.indexOf(value, position + 1) !== -1,
    );
    if (
      replacementIndex &&
      paletteRgbValues[centerIndex].every(
        (value, channel) => Math.abs(value - paletteRgbValues[replacementIndex][channel]) <= 10,
      )
    )
      outputIndices[index] = replacementIndex;
  }
  return outputIndices;
}

export async function resizePaletteSheet(
  sourceImageData,
  settings,
  sourceColorValues,
  yieldProgressUpdate = async () => {},
) {
  const validated = validateResizeLayout(sourceImageData.width, sourceImageData.height, settings);
  await yieldProgressUpdate("축소 전 전체 프레임 공통 여백 정리 중");
  const layout = fitSheetBounds(sourceImageData, validated, settings);
  const { width, height, columns, rows, optimize, cleanup } = settings;
  const framePixelArrays = [];
  for (let index = 0; index < columns * rows; index++) {
    await yieldProgressUpdate(`프레임 축소 · ${index + 1}/${columns * rows}`);
    framePixelArrays.push(sampleFramePixels(sourceImageData, settings, layout, index));
  }
  const colorHexValues = optimize
    ? await optimizeSheetPalette(framePixelArrays, sourceColorValues.length, yieldProgressUpdate)
    : sourceColorValues;
  const paletteRgbValues = [
    null,
    ...colorHexValues.map((hex) => hex.match(/../g).map((pair) => parseInt(pair, 16))),
  ];
  const { selectPaletteIndex } = buildPaletteLookup(colorHexValues);
  const outputPixelBytes = new Uint8ClampedArray(width * height * columns * rows * 4);
  for (const [frameIndex, frameBytes] of framePixelArrays.entries()) {
    await yieldProgressUpdate(`팔레트 적용 · ${frameIndex + 1}/${columns * rows}`);
    const frameIndices = new Uint8Array(width * height);
    for (let index = 0; index < frameIndices.length; index++) {
      const offset = index * 4;
      if (frameBytes[offset + 3])
        frameIndices[index] = selectPaletteIndex(
          frameBytes[offset],
          frameBytes[offset + 1],
          frameBytes[offset + 2],
        );
    }
    const outputIndices = cleanup ? cleanReducedPixels(frameIndices, width, paletteRgbValues) : frameIndices;
    const startPixelOffset =
      (Math.floor(frameIndex / columns) * height * columns + (frameIndex % columns)) * width;
    for (let index = 0; index < outputIndices.length; index++) {
      if (!outputIndices[index]) continue;
      const offset = (startPixelOffset + Math.floor(index / width) * columns * width + (index % width)) * 4;
      outputPixelBytes.set(paletteRgbValues[outputIndices[index]], offset);
      outputPixelBytes[offset + 3] = 255;
    }
  }
  return { data: outputPixelBytes, width: width * columns, height: height * rows, colorHexValues };
}
