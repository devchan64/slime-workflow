import {encode,decode} from 'fast-png';
import {validRef2vaVideoFile} from './ref2vaVideoFile.mjs';
import {readVideoInfo} from './ref2vaVideoInfo.mjs';

export const protection='protect';
export const layers={
  person:['인물','#ff735c'], weapon:['무기','#ffd254'], shadow:['그림자','#c293ff'],
  effect:['효과','#ff80cb'], [protection]:['보호','#16e5df']
};
export const maskLimit=6*1024*1024;

export async function sourceInfo(file){
  if(!validRef2vaVideoFile(file))throw Error('27MiB 이하 MP4를 선택하세요.');
  const bytes=await file.arrayBuffer();
  const info=readVideoInfo(bytes);
  if(!info || info.fps!==24 || info.frames<39 || info.frames>345 || (info.frames-39)%17 ||
      info.width*info.height>1024*1024)
    throw Error('24fps, 39~345프레임(17 간격)의 지원 해상도 MP4를 선택하세요.');
  const hash=await crypto.subtle.digest('SHA-256',bytes);
  return {...info,source:Array.from(new Uint8Array(hash),x=>x.toString(16).padStart(2,'0')).join('')};
}

export function encodeLayer({width,height,data}){
  const mono=new Uint8Array(width*height);
  for(let i=0;i<mono.length;i++)if(data[i*4]>=128 && data[i*4+3]>=128)mono[i]=255;
  if(!mono.some(Boolean))return null;
  const png=encode({width,height,data:mono,channels:1,depth:8});
  let binary='';
  for(let i=0;i<png.length;i+=8192)binary+=String.fromCharCode(...png.subarray(i,i+8192));
  return btoa(binary);
}

export function readLayer(value,{width,height}){
  if(!value)return new Uint8Array(width*height);
  const bytes=Uint8Array.from(atob(value),c=>c.charCodeAt(0));
  const header=new DataView(bytes.buffer);
  if(header.getUint32(16)!==width || header.getUint32(20)!==height)throw Error('마스크 해상도를 확인하세요.');
  const png=decode(bytes);
  if(png.channels!==1 || png.depth!==8)throw Error('8비트 흑백 마스크가 필요합니다.');
  return png.data;
}

export function replaceRange(edit,start,frames){
  const next=edit.layers.slice();
  if(start<0 || !frames.length || start+frames.length>next.length)throw Error('끝 프레임 범위를 확인하세요.');
  next.splice(start,frames.length,...frames);
  const result={...edit,layers:next};
  if(JSON.stringify(result).length>maskLimit)throw Error('마스크 사본은 6MiB 이하로 줄이세요.');
  return result;
}

export function withLayer(frame,key,value){
  const next={...frame};
  if(value)next[key]=value;
  else delete next[key];
  return next;
}

export function coverage(frame,info){
  const target=new Uint8Array(info.width*info.height);
  const protect=readLayer(frame[protection],info);
  let overlaps=0;
  for(const key of Object.keys(frame)){
    if(key===protection)continue;
    const mask=readLayer(frame[key],info);
    for(let i=0;i<mask.length;i++)if(mask[i])target[i]=255;
  }
  for(let i=0;i<target.length;i++)if(protect[i] && target[i]){overlaps++;target[i]=0;}
  return {target,overlaps};
}

export function importSnapshot(edit,info){
  if(edit?.source!==info.source || !Array.isArray(edit.layers) || edit.layers.length!==info.frames)
    throw Error('마스크와 원본 파일 또는 길이가 다릅니다.');
  for(const [value,max] of [[edit.expand,32],[edit.feather,16]]){
    if(!Number.isInteger(value) || value<0 || value>max)throw Error('경계 설정을 확인하세요.');
  }
  for(const frame of edit.layers){
    if(!frame || typeof frame!=='object' || Array.isArray(frame))throw Error('프레임이 누락됐습니다.');
    for(const [key,value] of Object.entries(frame)){
      if(!Object.hasOwn(layers,key) || !value || typeof value!=='string')throw Error('레이어를 확인하세요.');
      readLayer(value,info);
    }
  }
  return {source:info.source,layers:edit.layers,expand:edit.expand,feather:edit.feather};
}

// 모델 가이드는 사각형 팽창 후 보호 영역을 다시 뺀다. 서버와 같은 픽셀 좌표를 사용한다.
export function modelGuide(frame,info,expand){
  const {width,height}=info;
  const {target}=coverage(frame,info);
  const protect=readLayer(frame[protection],info);
  if(!expand)return target;
  const stride=width+1;
  const sums=new Uint32Array(stride*(height+1));
  for(let y=0;y<height;y++){
    let sum=0;
    for(let x=0;x<width;x++){
      sum+=target[y*width+x];
      sums[(y+1)*stride+x+1]=sums[y*stride+x+1]+sum;
    }
  }
  for(let y=0;y<height;y++){
    const top=Math.max(0,y-expand)*stride,bottom=Math.min(height,y+expand+1)*stride;
    for(let x=0;x<width;x++){
      const left=Math.max(0,x-expand),right=Math.min(width,x+expand+1);
      const sum=sums[bottom+right]-sums[top+right]-sums[bottom+left]+sums[top+left];
      target[y*width+x]=sum && !protect[y*width+x] ? 255 : 0;
    }
  }
  return target;
}
