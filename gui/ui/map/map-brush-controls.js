export const brushTool = Object.freeze({
  pan: 'pan',
  place: 'place',
  delete: 'delete',
  raise: 'raise',
  lower: 'lower',
  floor: 'floor',
  wall: 'wall',
});

export function installMapBrushControls(currentMapCanvas,currentResolveTarget){
 let currentStrokeEvents=null;
 let currentStrokePointer=null;
 let currentStrokeSettings=null;
 let currentStrokeVisited=new Set();
 window.mapReviewBrushTool=brushTool.pan;
 window.mapReviewBrushQueue=[];
 window.mapReviewBrushBusy=false;
 window.mapReviewBrushActive=false;
 window.mapReviewFlushBrushQueue=()=>{
  if(window.mapReviewBrushBusy||!window.mapReviewBrushQueue.length)return;
  window.mapReviewBrushBusy=true;
  window.dispatchEvent(new CustomEvent('map-editor-brush'));
 };
 function appendMapBrushPoint(currentPointerEvent){
  const currentToolName=currentStrokeSettings.tool;
  const currentTargetRecord=currentResolveTarget(currentPointerEvent,currentToolName);
  if(!currentTargetRecord)return;
  const currentTargetKey=currentToolName===brushTool.delete?currentTargetRecord.object:`${currentTargetRecord.column},${currentTargetRecord.row}`;
  if(currentStrokeVisited.has(currentTargetKey))return;
  currentStrokeVisited.add(currentTargetKey);
  currentStrokeEvents.push({...currentTargetRecord,...currentStrokeSettings});
  window.mapReviewSelectedCell={column:currentTargetRecord.column,row:currentTargetRecord.row};
  document.querySelector('#status').textContent=`도구 적용 대상 ${currentStrokeEvents.length}곳 · 포인터를 놓으면 검증합니다.`;
 }
 return {
  beginBrushStroke(currentPointerEvent){
   if(currentStrokeEvents!==null)return true;
   if(window.mapReviewBrushReadOnly||!window.mapReviewEditingEnabled||!window.mapReviewBrushTool||window.mapReviewBrushTool===brushTool.pan)return false;
   if(window.mapReviewBrushTool===brushTool.place&&!window.mapReviewBrushTexture){document.querySelector('#status').textContent='빌보드 선택기에서 배치할 에셋을 먼저 선택하세요.';return true;}
   currentStrokeEvents=[];currentStrokeVisited=new Set();
   currentMapCanvas.setPointerCapture(currentPointerEvent.pointerId);
   currentStrokePointer=currentPointerEvent.pointerId;
   currentStrokeSettings={tool:window.mapReviewBrushTool,tile:window.mapReviewBrushTile,wall:window.mapReviewBrushWall,texture:window.mapReviewBrushTexture};
   window.mapReviewBrushActive=true;
   appendMapBrushPoint(currentPointerEvent);return true;
  },
  moveBrushStroke(currentPointerEvent){if(currentStrokeEvents===null)return false;if(currentPointerEvent.pointerId===currentStrokePointer)appendMapBrushPoint(currentPointerEvent);return true;},
  finishBrushStroke(currentCancelledStroke=false,currentPointerId=null){
   if(currentStrokeEvents===null || (currentPointerId!==null && currentPointerId!==currentStrokePointer))return false;
   if(!currentCancelledStroke&&currentStrokeEvents.length){window.mapReviewBrushQueue.push(currentStrokeEvents);window.mapReviewFlushBrushQueue();}
   currentStrokeEvents=null;currentStrokePointer=null;currentStrokeSettings=null;currentStrokeVisited.clear();window.mapReviewBrushActive=false;return true;
  }
 };
}
