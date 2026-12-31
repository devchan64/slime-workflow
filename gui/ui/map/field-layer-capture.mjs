import {inspectFieldLayers} from './field-occlusion.mjs';

export const fieldLayerKinds = Object.freeze({
  actor:'actor', building:'building', guard:'guard', road:'road', roadImage:'roadImage', exitMaterial:'exitMaterial',
  sign:'sign', entrance:'entrance', exit:'exit', scenery:'scenery',
});
const alphaChannelIndex = 3;
const rgbaChannelCount = 4;

// 게임의 월드 좌표 1단위당 한 픽셀로 읽는다. 화면 배율은 명패 등의 실제 월드 변환에 이미 포함된다.
function readLayerPixels(layerScreenBounds, drawLayerPixels) {
  const left = Math.floor(layerScreenBounds.x);
  const top = Math.floor(layerScreenBounds.y);
  const width = Math.ceil(layerScreenBounds.x + layerScreenBounds.width) - left;
  const height = Math.ceil(layerScreenBounds.y + layerScreenBounds.height) - top;
  const layerPixelCanvas = document.createElement('canvas');
  layerPixelCanvas.width = width;
  layerPixelCanvas.height = height;
  const layerDrawingContext = layerPixelCanvas.getContext('2d', {willReadFrequently:true});
  layerDrawingContext.translate(-left,-top);
  drawLayerPixels(layerDrawingContext);
  const rgbaPixelData = layerDrawingContext.getImageData(0,0,width,height).data;
  const pixels = new Uint8Array(width * height);
  for (let screenPixelIndex = 0; screenPixelIndex < pixels.length; screenPixelIndex++) {
    pixels[screenPixelIndex] = rgbaPixelData[screenPixelIndex * rgbaChannelCount + alphaChannelIndex];
  }
  layerPixelCanvas.width = 0;
  return {left, top, width, height, pixels};
}

function captureSpritePixels(sceneLayerImage) {
  const spriteLayerFrame = sceneLayerImage.frame;
  if (!spriteLayerFrame?.source?.image || spriteLayerFrame.rotated || spriteLayerFrame.trimmed || sceneLayerImage.mask) return null;
  return readLayerPixels(sceneLayerImage.getBounds(), layerDrawingContext => {
    const {a,b,c,d,e,f} = sceneLayerImage.getWorldTransformMatrix();
    layerDrawingContext.transform(a,b,c,d,e,f);
    layerDrawingContext.scale(sceneLayerImage.flipX ? -1 : 1, sceneLayerImage.flipY ? -1 : 1);
    const {cutX,cutY,cutWidth,cutHeight,source} = spriteLayerFrame;
    layerDrawingContext.drawImage(source.image,cutX,cutY,cutWidth,cutHeight,
      sceneLayerImage.flipX ? sceneLayerImage.displayOriginX - sceneLayerImage.width : -sceneLayerImage.displayOriginX,
      sceneLayerImage.flipY ? sceneLayerImage.displayOriginY - sceneLayerImage.height : -sceneLayerImage.displayOriginY,
      sceneLayerImage.width,sceneLayerImage.height);
  });
}

// 명패는 배경 사각형 전체를 채운 상한 근사치다. 글자 모양과 둥근 모서리를 실측한 것으로 판정하지 않는다.
function captureLabelPlate(sceneLabelContainer) {
  const {a,b,c,d,e,f} = sceneLabelContainer.getWorldTransformMatrix();
  if (b || c) return null;
  const width = Math.abs(a * sceneLabelContainer.width);
  const height = Math.abs(d * sceneLabelContainer.height);
  const x = e - width / 2;
  const y = f - height / 2;
  return readLayerPixels({x,y,width,height}, layerDrawingContext => layerDrawingContext.fillRect(x,y,width,height));
}

export function inspectReviewScene(currentFieldScene, registeredSceneLayers, projectedRoadCells) {
  const orderedDisplayLayers = [];
  const captureLayerErrors = [];
  currentFieldScene.children.depthSort();
  function appendSceneLayer(sceneLayerObject, layerSourceRecord, parentLayerAlpha = 1) {
    if (!sceneLayerObject.visible || !sceneLayerObject.alpha) return;
    const alpha = parentLayerAlpha * sceneLayerObject.alpha;
    const kind = layerSourceRecord.kind;
    if (sceneLayerObject.list && (kind === fieldLayerKinds.exit || kind === fieldLayerKinds.entrance)) {
      const [waypointRingSprite,waypointLabelContainer] = sceneLayerObject.list;
      appendSceneLayer(waypointRingSprite, layerSourceRecord, alpha);
      appendSceneLayer(waypointLabelContainer, {...layerSourceRecord, kind:fieldLayerKinds.sign}, alpha);
      return;
    }
    const isLabelPlate = kind === fieldLayerKinds.sign;
    const layerDisplayRecord = {...layerSourceRecord,
      alpha, target:true, approximate:isLabelPlate};
    try {
      const capturedPixelData = isLabelPlate ? captureLabelPlate(sceneLayerObject) : captureSpritePixels(sceneLayerObject);
      orderedDisplayLayers.push({...layerDisplayRecord,...capturedPixelData});
    } catch (layerCaptureError) {
      captureLayerErrors.push({id:layerSourceRecord.id,reason:layerCaptureError.message});
      orderedDisplayLayers.push(layerDisplayRecord);
    }
  }
  for (const currentSceneChild of currentFieldScene.children.list) {
    const layerSourceRecord = registeredSceneLayers.get(currentSceneChild);
    if (layerSourceRecord) appendSceneLayer(currentSceneChild,layerSourceRecord);
  }
  // 도로는 차폐물이 아니다. 각 도로 칸의 투영 상면과 화면 물체의 겹침만 별도로 집계한다.
  const projectedRoadLayers = [];
  for (const {position,points,kind,textureKey} of projectedRoadCells) {
    const horizontalScreenPoints = points.map(currentScreenPoint => currentScreenPoint.x);
    const verticalScreenPoints = points.map(currentScreenPoint => currentScreenPoint.y);
    const x = Math.min(...horizontalScreenPoints);
    const y = Math.min(...verticalScreenPoints);
    const roadLayerPixels = readLayerPixels({x,y,width:Math.max(...horizontalScreenPoints)-x,
      height:Math.max(...verticalScreenPoints)-y},layerDrawingContext => {
      for (const currentScreenPoint of points) layerDrawingContext.lineTo(currentScreenPoint.x,currentScreenPoint.y);
      layerDrawingContext.fill();
    });
    const roadLayerRecord = {...roadLayerPixels,position,id:position.column+','+position.row,
      kind:kind ?? fieldLayerKinds.road,textureKey,target:true,alpha:1};
    projectedRoadLayers.push(roadLayerRecord);
  }
  return {...inspectFieldLayers(orderedDisplayLayers,projectedRoadLayers),captureLayerErrors};
}

const roadTextureDirectory = 'assets/tiles/terrain/road/';
const adjacentGroundOffsets = [[0,1],[1,0],[0,-1],[-1,0]];

// 원본 타일과 별도로 도로 그림이나 출구에서 이어지는 같은 재질을 찾는다.
// 상하좌우 그림 연결만 비교하므로 고도·통행·보호 경계의 근거로 사용하지 않는다.
export function collectGroundEvidence(currentMapRecord, currentTextureRecords, selectedTextureKeys, reviewRoadSurfaces) {
  const overrideTextureKeys = new Map();
  const visualGroundCells = new Map();
  const cellPositionIndex = ({column,row}) => row * currentMapRecord.columns + column;
  for (const {position,textureKey} of currentMapRecord.groundOverrides ?? []) {
    const terrainSourceCode = currentMapRecord.terrainRows[position.row][position.column];
    if (reviewRoadSurfaces.has(currentMapRecord.terrainCodes[terrainSourceCode])) continue;
    const currentCellIndex = cellPositionIndex(position);
    const selectedTextureRecord = currentTextureRecords?.[selectedTextureKeys?.[textureKey] ?? textureKey];
    if (selectedTextureRecord?.source?.startsWith(roadTextureDirectory)) {
      visualGroundCells.set(currentCellIndex,{kind:fieldLayerKinds.roadImage,textureKey});
    } else {
      overrideTextureKeys.set(currentCellIndex,textureKey);
    }
  }
  const pendingCellPositions = [...(currentMapRecord.connections ?? [])];
  while (pendingCellPositions.length) {
    const currentCellPosition = pendingCellPositions.pop();
    const currentCellIndex = cellPositionIndex(currentCellPosition);
    const currentTextureKey = overrideTextureKeys.get(currentCellIndex);
    if (!currentTextureKey || visualGroundCells.has(currentCellIndex)) continue;
    visualGroundCells.set(currentCellIndex,{kind:fieldLayerKinds.exitMaterial,textureKey:currentTextureKey});
    for (const [neighborColumnOffset,neighborRowOffset] of adjacentGroundOffsets) {
      const column = currentCellPosition.column + neighborColumnOffset;
      const row = currentCellPosition.row + neighborRowOffset;
      if (column < 0 || row < 0 || column >= currentMapRecord.columns || row >= currentMapRecord.rows) continue;
      const neighborCellIndex = cellPositionIndex({column,row});
      if (overrideTextureKeys.get(neighborCellIndex) === currentTextureKey && !visualGroundCells.has(neighborCellIndex)) {
        pendingCellPositions.push({column,row});
      }
    }
  }
  return visualGroundCells;
}
