import { gifEdge, sheetSourceId } from './spriteSheetIds.mjs';
export function invalidSpriteGridCount(value){
  return value==null || String(value).trim()==='' || !Number.isInteger(Number(value)) || Number(value)<1 || Number(value)>128;
}
export function invalidSpriteGrid(columns,rows,size){
  if(invalidSpriteGridCount(columns) || invalidSpriteGridCount(rows) || !size)return true;
  const cols=Number(columns),lines=Number(rows);
  return cols*lines>128 || cols>size.width || lines>size.height;
}

export function spriteFrameRangeIssues(first,last,count){
  const invalid=value=>!Number.isInteger(count) || !Number.isInteger(Number(value)) || Number(value)<1 || Number(value)>count;
  const firstInvalid=invalid(first),lastInvalid=invalid(last);
  const reversed=!firstInvalid && !lastInvalid && Number(first)>Number(last);
  return {first:firstInvalid || reversed,last:lastInvalid || reversed};
}
export function invalidSpriteFrameRange(first,last,count){
  const issues=spriteFrameRangeIssues(first,last,count);
  return issues.first || issues.last;
}

export function markedGifRange(first,last,count,edge,frame){
  if(edge===gifEdge.all)return [1,count];
  const start=edge===gifEdge.first ? frame : Number(first);
  const end=edge===gifEdge.last ? frame : Number(last);
  // 반대쪽 경계가 비었거나 순서가 뒤집히면 현재 프레임부터 다시 잡는다.
  return invalidSpriteFrameRange(start,end,count) ? [frame,frame] : [start,end];
}

const coordinateLimit=16777216;
const coordinateInput={min:-coordinateLimit,max:coordinateLimit,step:1};
const dimensionInput={min:1,step:1};
const anchorInput={min:-coordinateLimit,max:coordinateLimit,step:"any"};
export const spriteFrameInputs={
  x:coordinateInput,y:coordinateInput,width:dimensionInput,height:dimensionInput,
  anchorX:anchorInput,anchorY:anchorInput,
};

export function spriteFrameFieldIssues(row){
  const number=key=>row[key]==null || String(row[key]).trim()==='' ? NaN : Number(row[key]);
  const values=Object.fromEntries(['x','y','width','height','anchorX','anchorY'].map(key=>[key,number(key)]));
  const issues={};
  for(const key of ['x','y'])if(!Number.isInteger(values[key]) || Math.abs(values[key])>coordinateLimit)issues[key]='좌표는 허용 범위의 정수여야 합니다.';
  for(const key of ['width','height'])if(!Number.isInteger(values[key]) || values[key]<=0)issues[key]='크기는 양의 정수여야 합니다.';
  for(const key of ['anchorX','anchorY'])if(!Number.isFinite(values[key]) || Math.abs(values[key])>coordinateLimit)issues[key]='앵커는 허용 범위의 유한한 숫자여야 합니다.';
  return issues;
}
export function spriteFrameIssue(row){return Object.values(spriteFrameFieldIssues(row))[0] || '';}

const sheetPixelLimit=50_331_648;

function spriteAnchorCanvasSize(rows){
  const canvasWidth=Math.ceil(Math.max(0,...rows.map(frame=>Number(frame.anchorX))))+Math.ceil(Math.max(0,...rows.map(frame=>Number(frame.width)-Number(frame.anchorX))));
  const canvasHeight=Math.ceil(Math.max(0,...rows.map(frame=>Number(frame.anchorY))))+Math.ceil(Math.max(0,...rows.map(frame=>Number(frame.height)-Number(frame.anchorY))));
  return {canvasWidth,canvasHeight};
}

export function alignedSpriteSizeExceeded(rows,columns){
  if(!rows.length || invalidSpriteGridCount(columns) || rows.some(spriteFrameIssue))return false;
  const {canvasWidth,canvasHeight}=spriteAnchorCanvasSize(rows);
  const usedColumns=Math.min(Number(columns),rows.length);
  return canvasWidth*usedColumns*canvasHeight*Math.ceil(rows.length/Number(columns))>sheetPixelLimit;
}

export function spriteOutputSizeIssues(rows,columns,gif=false){
  if(!rows.length || invalidSpriteGridCount(columns) || rows.some(spriteFrameIssue))return [];
  const count=Number(columns);
  let width=0,height=0;
  for(let i=0;i<rows.length;i+=count){
    const row=rows.slice(i,i+count);
    width=Math.max(width,row.reduce((sum,frame)=>sum+Number(frame.width),0));
    height+=Math.max(...row.map(frame=>Number(frame.height)));
  }
  const issues=[];
  if(width*height>sheetPixelLimit)issues.push(gif ? 'GIF용 출력 시트는 50,331,648픽셀 이하여야 합니다. 프레임 크기나 선택 범위를 줄이세요.' : '출력 시트는 50,331,648픽셀 이하여야 합니다. 프레임 크기나 출력 열 수를 조정하세요.');
  if(gif){
    const {canvasWidth,canvasHeight}=spriteAnchorCanvasSize(rows);
    if(canvasWidth*canvasHeight*rows.length>64_000_000)issues.push('GIF 전체 프레임 크기가 허용 범위를 초과합니다. 프레임 크기나 선택 범위를 줄이세요.');
  }
  return issues;
}


// 내보내기와 같은 순서로 빈틈없이 배치된 원본만 열 수를 복원할 수 있다.
export function packedSpriteColumnCount(frames){
  if(!frames?.length)return undefined;
  const nextRow=frames.findIndex(frame=>frame.rect.y!==0);
  const columns=nextRow<0 ? frames.length : nextRow;
  if(invalidSpriteGridCount(columns))return undefined;
  let top=0;
  for(let start=0;start<frames.length;start+=columns){
    let left=0,rowHeight=0;
    for(const {rect} of frames.slice(start,start+columns)){
      if(rect.x!==left || rect.y!==top || rect.width<=0 || rect.height<=0)return undefined;
      left+=rect.width;
      rowHeight=Math.max(rowHeight,rect.height);
    }
    top+=rowHeight;
  }
  return columns;
}

export function canReuseBaselineImage(original,rows,columns){
  const frames=original?.animation?.frames;
  return original?.source===sheetSourceId.baseline && original.layout?.columns===Number(columns)
    && rows.length>0 && frames?.length===rows.length
    && rows.every((row,i)=>["x","y","width","height"].every(key=>Number(row[key])===frames[i].rect[key]));
}
