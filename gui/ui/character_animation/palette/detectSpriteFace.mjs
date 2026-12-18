// nagadomi/lbpcascade_animeface의 24×24 LBP 분류기. 원본과 MIT 고지는 가중치 파일에 보존한다.
import { animeFaceCascadeXml } from "./animeFaceCascade.mjs";
const cascadeWindowSize = 24;
const detectionPyramidRatio = 1.04;
const maximumDetectionWidth = 384;
const readCascadeNumbers = (cascadeNumberText) => cascadeNumberText.trim().split(/\s+/).map(Number);
const cascadeFeatureRects = Array.from(animeFaceCascadeXml.matchAll(/<rect>([^<]+)</g), (featureRectMatch) =>
  readCascadeNumbers(featureRectMatch[1]),
);
const faceDetectionStages = Array.from(
  animeFaceCascadeXml.matchAll(/<stageThreshold>([^<]+)<\/stageThreshold>([\s\S]*?)<\/weakClassifiers>/g),
  (stageMatchRecord) => ({
    threshold: Number(stageMatchRecord[1]),
    classifiers: Array.from(
      stageMatchRecord[2].matchAll(/<internalNodes>([^<]+)<\/internalNodes>\s*<leafValues>([^<]+)</g),
      (classifierMatchRecord) => {
        const classifierNodeValues = readCascadeNumbers(classifierMatchRecord[1]);
        return {
          feature: cascadeFeatureRects[classifierNodeValues[2]],
          bits: classifierNodeValues.slice(3),
          values: readCascadeNumbers(classifierMatchRecord[2]),
        };
      },
    ),
  }),
);

function evaluateFaceWindow(integralPixelSums, integralRowStride, windowStartIndex) {
  for (const cascadeStageRecord of faceDetectionStages) {
    let currentStageScore = 0;
    for (const featureNodeRecord of cascadeStageRecord.classifiers) {
      const [featureLeftOffset, featureTopOffset, cellWidthPixels, cellHeightPixels] =
        featureNodeRecord.feature;
      const cellRowOffset = cellHeightPixels * integralRowStride;
      const featureStartIndex = windowStartIndex + featureLeftOffset + featureTopOffset * integralRowStride;
      function sumCellPixels(cellStartIndex) {
        return (
          integralPixelSums[cellStartIndex] +
          integralPixelSums[cellStartIndex + cellRowOffset + cellWidthPixels] -
          integralPixelSums[cellStartIndex + cellWidthPixels] -
          integralPixelSums[cellStartIndex + cellRowOffset]
        );
      }
      const centralCellSum = sumCellPixels(featureStartIndex + cellRowOffset + cellWidthPixels);
      const neighborPatternBits =
        ((sumCellPixels(featureStartIndex) >= centralCellSum) << 7) |
        ((sumCellPixels(featureStartIndex + cellWidthPixels) >= centralCellSum) << 6) |
        ((sumCellPixels(featureStartIndex + 2 * cellWidthPixels) >= centralCellSum) << 5) |
        ((sumCellPixels(featureStartIndex + cellRowOffset + 2 * cellWidthPixels) >= centralCellSum) << 4) |
        ((sumCellPixels(featureStartIndex + 2 * cellRowOffset + 2 * cellWidthPixels) >= centralCellSum) <<
          3) |
        ((sumCellPixels(featureStartIndex + 2 * cellRowOffset + cellWidthPixels) >= centralCellSum) << 2) |
        ((sumCellPixels(featureStartIndex + 2 * cellRowOffset) >= centralCellSum) << 1) |
        (sumCellPixels(featureStartIndex + cellRowOffset) >= centralCellSum);
      currentStageScore +=
        featureNodeRecord.values[
          featureNodeRecord.bits[neighborPatternBits >> 5] & (1 << (neighborPatternBits & 31)) ? 0 : 1
        ];
    }
    if (currentStageScore < cascadeStageRecord.threshold) return false;
  }
  return true;
}

function scanFacePyramid(originalFrameBytes, frameWidthPixels, frameHeightPixels, pyramidScaleFactor) {
  const shortestFrameEdge = Math.min(frameWidthPixels, frameHeightPixels);
  const faceWindowHits = [];
  for (
    let sampleScaleRatio = Math.max(
      1,
      shortestFrameEdge / maximumDetectionWidth,
      shortestFrameEdge / 12 / cascadeWindowSize,
    );
    sampleScaleRatio * cascadeWindowSize <= shortestFrameEdge * 0.95;
    sampleScaleRatio *= pyramidScaleFactor
  ) {
    const scaledImageWidth = Math.floor(frameWidthPixels / sampleScaleRatio),
      scaledImageHeight = Math.floor(frameHeightPixels / sampleScaleRatio);
    const integralRowStride = scaledImageWidth + 1;
    const integralPixelSums = new Float64Array(integralRowStride * (scaledImageHeight + 1));
    for (let scaledRowIndex = 0; scaledRowIndex < scaledImageHeight; scaledRowIndex++) {
      let accumulatedRowSum = 0;
      for (let scaledColumnIndex = 0; scaledColumnIndex < scaledImageWidth; scaledColumnIndex++) {
        const sourcePixelOffset =
          4 *
          (Math.floor((scaledRowIndex + 0.5) * sampleScaleRatio) * frameWidthPixels +
            Math.floor((scaledColumnIndex + 0.5) * sampleScaleRatio));
        const integralPixelIndex = scaledRowIndex * integralRowStride + scaledColumnIndex + 1;
        accumulatedRowSum +=
          originalFrameBytes[sourcePixelOffset + 3] < 128
            ? 255
            : Math.round(
                0.299 * originalFrameBytes[sourcePixelOffset] +
                  0.587 * originalFrameBytes[sourcePixelOffset + 1] +
                  0.114 * originalFrameBytes[sourcePixelOffset + 2],
              );
        integralPixelSums[integralPixelIndex + integralRowStride] =
          integralPixelSums[integralPixelIndex] + accumulatedRowSum;
      }
    }
    for (let windowTopPixel = 0; windowTopPixel <= scaledImageHeight - cascadeWindowSize; windowTopPixel++)
      for (
        let windowLeftPixel = 0;
        windowLeftPixel <= scaledImageWidth - cascadeWindowSize;
        windowLeftPixel++
      )
        if (
          evaluateFaceWindow(
            integralPixelSums,
            integralRowStride,
            windowTopPixel * integralRowStride + windowLeftPixel,
          )
        )
          faceWindowHits.push([
            windowLeftPixel * sampleScaleRatio,
            windowTopPixel * sampleScaleRatio,
            cascadeWindowSize * sampleScaleRatio,
          ]);
  }
  // 단일 캐릭터 시트에서 위치와 크기가 겹치는 검출 결과만 채택한다.
  let strongestFaceGroup = [];
  for (const [faceLeftPixel, faceTopPixel, faceWidthPixels] of faceWindowHits) {
    const matchingFaceGroup = faceWindowHits.filter(
      ([candidateLeftPixel, candidateTopPixel, candidateWidthPixels]) =>
        Math.abs(candidateLeftPixel - faceLeftPixel) < faceWidthPixels * 0.23 &&
        Math.abs(candidateTopPixel - faceTopPixel) < faceWidthPixels * 0.23 &&
        Math.abs(candidateWidthPixels - faceWidthPixels) < faceWidthPixels * 0.32,
    );
    if (matchingFaceGroup.length > strongestFaceGroup.length) strongestFaceGroup = matchingFaceGroup;
  }
  if (strongestFaceGroup.length < 3) return null;
  return [0, 1, 2].map((faceFieldIndex) =>
    Math.round(
      strongestFaceGroup.reduce(
        (fieldValueSum, faceWindowHit) => fieldValueSum + faceWindowHit[faceFieldIndex],
        0,
      ) / strongestFaceGroup.length,
    ),
  );
}
export function detectSpriteFace(originalFrameBytes, frameWidthPixels, frameHeightPixels) {
  return (
    scanFacePyramid(originalFrameBytes, frameWidthPixels, frameHeightPixels, detectionPyramidRatio) ??
    scanFacePyramid(originalFrameBytes, frameWidthPixels, frameHeightPixels, 1.03)
  );
}

// 얼굴 창의 눈높이 영역만 보호한다. 원본이 투명한 곳은 채우지 않는다.
export function createEyeGuard(
  frameColorIndices,
  frameWidthPixels,
  detectedFaceBounds,
  exteriorPixelMask,
  eyeGuardPixels = new Uint8Array(frameColorIndices.length),
) {
  if (!detectedFaceBounds) return null;
  const [faceLeftPixel, faceTopPixel, faceWidthPixels] = detectedFaceBounds;

  for (
    let pixelRowIndex = Math.floor(faceTopPixel + 0.24 * faceWidthPixels);
    pixelRowIndex < faceTopPixel + 0.63 * faceWidthPixels;
    pixelRowIndex++
  ) {
    for (
      let pixelColumnIndex = Math.floor(faceLeftPixel + 0.07 * faceWidthPixels);
      pixelColumnIndex < faceLeftPixel + 0.93 * faceWidthPixels;
      pixelColumnIndex++
    ) {
      const framePixelIndex = pixelRowIndex * frameWidthPixels + pixelColumnIndex;
      if (frameColorIndices[framePixelIndex] && !exteriorPixelMask?.[framePixelIndex])
        eyeGuardPixels[framePixelIndex] = 1;
    }
  }
  return eyeGuardPixels;
}
