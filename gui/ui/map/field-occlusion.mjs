// 각 레이어는 같은 화면 좌표계에서 잘라낸 원본 알파와 접근 감쇠 후의 표시 알파를 분리한다.
const opaqueChannelValue = 255;

function validateLayerPixels(displayLayerRecord) {
  const {left, top, width, height, pixels, alpha} = displayLayerRecord;
  return [left, top, width, height].every(Number.isSafeInteger)
    && width > 0 && height > 0 && pixels instanceof Uint8Array
    && pixels.length === width * height && Number.isFinite(alpha) && alpha >= 0 && alpha <= 1;
}

// 앞쪽부터 남은 투과율을 줄여 같은 픽셀에 겹친 여러 물체의 기여도를 한 번씩만 센다.
function measureForegroundCover(targetLayerRecord, foregroundLayerList) {
  const remainingPixelAlpha = new Float64Array(targetLayerRecord.pixels.length);
  let originalPixelArea = 0;
  for (let layerPixelIndex = 0; layerPixelIndex < remainingPixelAlpha.length; layerPixelIndex++) {
    const normalizedPixelAlpha = targetLayerRecord.pixels[layerPixelIndex] / opaqueChannelValue;
    remainingPixelAlpha[layerPixelIndex] = normalizedPixelAlpha;
    originalPixelArea += normalizedPixelAlpha;
  }
  const coveringLayerAreas = [];
  let coveredPixelArea = 0;
  for (const foregroundLayerRecord of foregroundLayerList) {
    // 같은 빌보드에서 나뉜 여러 그림은 서로를 가림 원인으로 보고하지 않는다.
    if (targetLayerRecord.id && targetLayerRecord.id === foregroundLayerRecord.id
        && targetLayerRecord.kind === foregroundLayerRecord.kind && targetLayerRecord.position === foregroundLayerRecord.position) continue;
    const offsetPixelLeft = foregroundLayerRecord.left - targetLayerRecord.left;
    const offsetPixelTop = foregroundLayerRecord.top - targetLayerRecord.top;
    const overlapRightEdge = Math.min(targetLayerRecord.width, offsetPixelLeft + foregroundLayerRecord.width);
    const overlapBottomEdge = Math.min(targetLayerRecord.height, offsetPixelTop + foregroundLayerRecord.height);
    if (overlapRightEdge <= Math.max(0, offsetPixelLeft)
        || overlapBottomEdge <= Math.max(0, offsetPixelTop)) continue;
    let layerPixelArea = 0;
    for (let targetPixelRow = Math.max(0, offsetPixelTop); targetPixelRow < overlapBottomEdge; targetPixelRow++) {
      for (let targetPixelColumn = Math.max(0, offsetPixelLeft); targetPixelColumn < overlapRightEdge; targetPixelColumn++) {
        const targetPixelIndex = targetPixelRow * targetLayerRecord.width + targetPixelColumn;
        const coverPixelIndex = (targetPixelRow - offsetPixelTop) * foregroundLayerRecord.width
          + targetPixelColumn - offsetPixelLeft;
        const blockedPixelAlpha = remainingPixelAlpha[targetPixelIndex] * foregroundLayerRecord.alpha
          * foregroundLayerRecord.pixels[coverPixelIndex] / opaqueChannelValue;
        remainingPixelAlpha[targetPixelIndex] -= blockedPixelAlpha;
        layerPixelArea += blockedPixelAlpha;
      }
    }
    if (layerPixelArea > 0) {
      coveringLayerAreas.push({id: foregroundLayerRecord.id, kind: foregroundLayerRecord.kind, approximate: !!foregroundLayerRecord.approximate, area: layerPixelArea});
      coveredPixelArea += layerPixelArea;
    }
  }
  return {
    id: targetLayerRecord.id, kind: targetLayerRecord.kind, position: targetLayerRecord.position, textureKey: targetLayerRecord.textureKey,
    originalPixelArea, coveredPixelArea, coveringLayerAreas, approximate: !!targetLayerRecord.approximate,
    visiblePixelArea: (originalPixelArea - coveredPixelArea) * targetLayerRecord.alpha,
    coveredRatio: originalPixelArea ? coveredPixelArea / originalPixelArea : null,
  };
}

// 입력 순서는 실제 그리기 순서다. 같은 depth의 컨테이너와 자식을 다시 정렬하지 않는다.
// 읽을 수 없는 앞쪽 레이어가 있으면 측정치를 하한으로만 남긴다.
export function inspectFieldLayers(orderedDisplayLayers, projectedRoadLayers = []) {
  const foregroundLayerList = [];
  const unavailableLayerIds = [];
  const measuredLayerRecords = [];
  for (let displayLayerIndex = orderedDisplayLayers.length - 1; displayLayerIndex >= 0; displayLayerIndex--) {
    const displayLayerRecord = orderedDisplayLayers[displayLayerIndex];
    if (displayLayerRecord.visible === false || displayLayerRecord.alpha === 0) continue;
    if (!validateLayerPixels(displayLayerRecord)) {
      unavailableLayerIds.push(displayLayerRecord.id);
      continue;
    }
    if (displayLayerRecord.target) {
      const measuredLayerRecord = measureForegroundCover(displayLayerRecord, foregroundLayerList);
      measuredLayerRecords.push({...measuredLayerRecord,
        incomplete: unavailableLayerIds.length > 0 || measuredLayerRecord.coveredRatio === null});
    }
    foregroundLayerList.push(displayLayerRecord);
  }
  // 도로 상면끼리는 가리지 않는다. 이미 검증한 표시 순서를 매 칸 다시 만들지 않는다.
  const roadCoverRecords = projectedRoadLayers.map(roadLayerRecord => {
    const measuredRoadRecord = measureForegroundCover(roadLayerRecord, foregroundLayerList);
    return {...measuredRoadRecord, incomplete:unavailableLayerIds.length > 0 || measuredRoadRecord.coveredRatio === null};
  });
  return {measuredLayerRecords, unavailableLayerIds, roadCoverRecords};
}
