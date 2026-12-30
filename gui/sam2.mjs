import {hex} from './cpuArchive.mjs';
export {downloadCpuArchive as downloadSam} from './cpuArchive.mjs';
import {layers,replaceRange,withLayer} from './videoMasks.mjs';
import {readVideoInfo} from './ref2vaVideoInfo.mjs';
import {validRef2vaVideoFile} from './ref2vaVideoFile.mjs';

export const samState=Object.freeze({active:'running',done:'completed',failed:'failed',canceled:'cancelled'});
export const samSizes=[[512,512],[768,512],[512,768],[768,768],[1024,1024],[1344,768]];


export async function samSource(file){
  if(!validRef2vaVideoFile(file))throw Error('27MiB 이하의 MP4가 필요합니다.');
  const bytes=await file.arrayBuffer();
  const meta=readVideoInfo(bytes);
  if(!meta || meta.fps!==24 || meta.frames<22 || meta.frames>107 ||
     !samSizes.some(([w,h])=>w===meta.width && h===meta.height))
    throw Error('지원 해상도의 24fps, 22~107프레임 MP4를 선택하세요.');
  return {...meta,source:hex(await crypto.subtle.digest('SHA-256',bytes))};
}

export function samPoint(event,meta,label){
  const bounds=event.currentTarget.getBoundingClientRect();
  const scale=(n,size)=>Math.max(0,Math.min(size-1,Math.floor(n*size)));
  return [scale((event.clientX-bounds.left)/bounds.width,meta.width),
          scale((event.clientY-bounds.top)/bounds.height,meta.height),label];
}

export function importSamLayer(meta,edit,layer,result){
  if(!Object.hasOwn(layers,layer) || result.source!==meta.source ||
     result.masks.length!==meta.frames || (edit && edit.source!==meta.source))
    throw Error('같은 원본의 추적 결과와 레이어를 선택하세요.');
  if(meta.frames<39 || (meta.frames-39)%17)throw Error('공용 마스크는 39·56·73·90·107프레임만 지원합니다.');
  const current=edit ?? {source:meta.source,expand:5,feather:0,layers:Array.from({length:meta.frames},()=>({}))};
  return replaceRange(current,0,result.masks.map((png,i)=>withLayer(current.layers[i],layer,png)));
}
