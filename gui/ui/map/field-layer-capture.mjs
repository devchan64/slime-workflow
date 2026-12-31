import {inspectFieldLayers} from './field-occlusion.mjs';

export const fieldLayerKinds = Object.freeze({
  actor:'actor', building:'building', guard:'guard', road:'road',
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
  const roadCoverRecords = [];
  const foregroundLayerList = orderedDisplayLayers.map(displayLayerRecord => ({...displayLayerRecord,target:false}));
  for (const {position,points} of projectedRoadCells) {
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
      kind:fieldLayerKinds.road,target:true,alpha:1};
    const {measuredLayerRecords} = inspectFieldLayers([roadLayerRecord,...foregroundLayerList]);
    roadCoverRecords.push(...measuredLayerRecords);
  }
  return {...inspectFieldLayers(orderedDisplayLayers),roadCoverRecords,captureLayerErrors};
}
