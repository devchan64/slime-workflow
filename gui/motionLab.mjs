import {spriteAction, sheetCategoryId} from './spriteSheetIds.mjs';
import {sheetCategory, enemyKeyForCharacter, enemyDisplayName} from './spriteSourceLink.mjs';
import {decode,convertIndexedToRgb} from 'fast-png';
import * as gif from 'gifenc';

const PLAYER_ID = 'garam';
const MONSTER_PREFIX = 'monster.';
const BATTLE_SUFFIX = 'Battle';
const battleActions = new Set([
  spriteAction.ready, spriteAction.attack, spriteAction.hurt, spriteAction.slash, spriteAction.boxing,
]);
const loopActions = new Set([spriteAction.idle, spriteAction.walk, spriteAction.ready]);
export const motionArea = Object.freeze({field:'field', battle:'battle'});
export const facing = Object.freeze({left:'left', right:'right'});

function actorKind(actor, path) {
  if (sheetCategory(path).startsWith(sheetCategoryId.humanEnemy)) return '인간형 적';
  if (actor) return actor === PLAYER_ID ? '플레이어' : '동료';
  return '몬스터';
}

export const labels={idle:'대기',walk:'걷기',ready:'전투 준비',attack:'공격',hurt:'피격',rest:'휴식'};
export const stage={width:512,height:288,ground:236};
export function catalog(items){
  const groups=new Map();
  for(const item of items){
    const actor=item.path.match(/^assets\/characters\/([^/]+)\/animations\//)?.[1];
    const monster=item.animationIds?.find(id=>id.startsWith(MONSTER_PREFIX))?.split('.')[1];
    if(!actor&&!monster)continue;
    const kind = actorKind(actor, item.path);
    const actorId = enemyKeyForCharacter(actor) ?? actor ?? monster;
    const key = kind + '/' + actorId;
    const name = enemyDisplayName(actorId) ?? (actor ? item.label.split(' · ')[0] : monster);
    if(!groups.has(key))groups.set(key,{key,kind,name,items:[]});
    groups.get(key).items.push(item);
  }
  return [...groups.values()];
}

// 요청 수는 관리 명령의 공용 큐가 제한한다. 응답 순서에 따라 기본 클립이 바뀌지 않게 한다.
export async function loadMotionClips(items,readSheet,signal,onProgress){
  let completed=0;
  const results=await Promise.all(items.map(async item=>{
    try{
      const sheet=await readSheet(item);
      signal.throwIfAborted();
      return {clips:clipsFor(item,sheet)};
    }catch(error){
      signal.throwIfAborted();
      return {warning:item.label+' · '+error.message};
    }finally{
      if(!signal.aborted)onProgress(++completed);
    }
  }));
  return {clips:results.flatMap(result=>result.clips??[]),
    warnings:results.flatMap(result=>result.warning?[result.warning]:[])};
}

export function clipsFor(item,sheet){
  if(item.sha256!==sheet.imageSha256)throw Error('시트가 변경됐습니다. 목록을 새로고침하세요.');
  const png=decode(Uint8Array.from(atob(sheet.image),c=>c.charCodeAt(0)));
  const pixels=png.palette?convertIndexedToRgb(png):png.data;
  if(pixels.length!==png.width*png.height*4||pixels.BYTES_PER_ELEMENT!==1)throw Error('RGBA 시트가 필요합니다.');
  const frames=new Map(sheet.animation.frames.map(f=>[f.frameId,f]));
  const dim=sheet.runtimeDimensions||{};
  const ref=dim.bodyReference;
  const height=ref?frames.get(ref.frameId)?.anchor.y-ref.headY:dim.referenceBodyHeight;
  return sheet.animation.clips.map(clip=>{
    const cells=clip.frames.map(({frameId,durationMs})=>{
      const frame=frames.get(frameId);
      if(!frame||!(durationMs>0))throw Error('프레임 또는 재생 시간 오류');
      return {...frame,durationMs};
    });
    if(!cells.length)throw Error('빈 동작입니다.');
    return {...clip,referenceId:ref?.frameId,imageSha256:sheet.imageSha256,metadataSha256:sheet.metadataSha256,
      cells,pixels,stride:png.width,path:item.path,
      name:(labels[clip.action]||clip.action)+' · '+clip.clipId,
      height:height>0?height:cells[0].rect.height,estimated:!(height>0)};
  });
}

export function motionScope(clip){
  if (battleActions.has(clip.action)) return motionArea.battle;
  return sheetCategory(clip.path).endsWith(BATTLE_SUFFIX) ? motionArea.battle : motionArea.field;
}

export function segment(clip){
  return {clip,start:1,count:clip.cells.length,repeat:1,height:clip.height,x:0,y:0,offsets:{}};
}
// 정수리 좌표는 기준 셀에서만 해석한다. 다른 자세의 실루엣 상단에는 무기가 포함될 수 있다.
export function alignment(row){
  const {clip}=row;
  const index=clip.referenceId==null?0:clip.cells.findIndex(cell=>cell.frameId===clip.referenceId);
  if(index<0)return null;
  const {ax,ay}=pose(row,index,false);
  return {cell:index+1,anchorX:ax,anchorY:ay,headY:ay-row.height,height:row.height,
    inferred:clip.referenceId==null};
}

export function comparisonSide({row,index}){
  const {clip}=row;
  const offset=row.offsets[index]??{};
  return {path:clip.path,clipId:clip.clipId,cell:index+1,x:row.x,y:row.y,cellX:offset.x??0,cellY:offset.y??0,
    height:row.height,imageSha256:clip.imageSha256,metadataSha256:clip.metadataSha256};
}

export function preset(clips,actions){
  return actions.map(action=>clips.find(c=>c.action===action)).filter(Boolean)
    .map(clip=>({...segment(clip),repeat:clip.action === spriteAction.walk && clip.loop ? 2 : 1}));
}

// 실험과 등록본이 같은 구간에서 시작하도록 구간마다 시간을 맞춘다.
export function timeline(rows){
  const list=[];
  let time=0;
  rows.forEach((row,part)=>{
    const {clip,start,count,repeat}=row,n=clip.cells.length;
    if(!Number.isInteger(start)||start<1||start>n||!Number.isInteger(count)||count<1||count>n||
        !Number.isInteger(repeat)||repeat<1||repeat>8||(!clip.loop&&(start+count-1>n||repeat>1)))
      throw Error('재생 범위를 확인하세요.');
    for(let i=0;i<count*repeat;i++){
      const index=(start-1+i%count)%n;
      const duration=clip.cells[index].durationMs;
      list.push({row,part,index,original:i%count,time,duration,position:i});
      time+=duration;
    }
  });
  return {list,time};
}

export function pose(row,index,left,original=false){
  const {clip}=row,cell=clip.cells[index],offset=row.offsets[index]||{};
  const scale=180/(original?clip.height:row.height);
  const flip=left!==Boolean(clip.direction?.endsWith(facing.left));
  const ax=cell.anchor.x+(original?0:row.x+(offset.x||0));
  const ay=cell.anchor.y+(original?0:row.y+(offset.y||0));
  return {clip,cell,scale,flip,ax,ay};
}

// 화면과 GIF가 동일한 원본 셀, 앵커 및 반전 기준을 사용한다.
export function raster({clip,cell,scale,flip,ax,ay}){
  const {width,height,ground}=stage,rect=cell.rect;
  const data=new Uint8ClampedArray(width*height*4);
  let top=height,bottom=-1,sum=0,count=0,area=0,edge=false;
  for(let y=0;y<height;y++){
    const sy=Math.floor((y+.5-ground)/scale+ay);
    if(sy<0||sy>=rect.height)continue;
    for(let x=0;x<width;x++){
      const sx=Math.floor((x+.5-width/2)*(flip?-1:1)/scale+ax);
      if(sx<0||sx>=rect.width)continue;
      const src=4*((rect.y+sy)*clip.stride+rect.x+sx),dst=4*(y*width+x);
      if(!clip.pixels[src+3])continue;
      for(let k=0;k<4;k++)data[dst+k]=clip.pixels[src+k];
      if(data[dst+3]<128)continue;
      top=Math.min(top,y);bottom=y;area++;
      if(x===0||x===width-1)edge=true;
      if(y>=ground-130&&y<ground-72){sum+=x+.5;count++;}
    }
  }
  return {data,area,height:area?bottom-top+1:0,foot:bottom+1-ground,
    center:count?sum/count-width/2:null,clipped:edge||top===0||bottom===height-1};
}

export function compare(a,b){
  if(!a.area||!b.area||a.center===null||b.center===null||a.clipped||b.clipped)return null;
  let overlap=0;
  for(let i=3;i<a.data.length;i+=4)if(a.data[i]>=128&&b.data[i]>=128)overlap++;
  const shape=100*(1-overlap/(a.area+b.area-overlap));
  const foot=b.foot-a.foot,center=b.center-a.center,height=b.height-a.height;
  return {shape,foot,center,height,top:foot-height,score:shape+Math.abs(center)+2*Math.abs(foot)+Math.abs(height)};
}
export function candidates(from,row,left){
  if(!row.clip.loop||!loopActions.has(row.clip.action))return [];
  return row.clip.cells.map((_,i)=>{
    const metric=compare(from,raster(pose(row,i,left)));
    return metric&&{start:i+1,...metric};
  }).filter(Boolean).sort((a,b)=>a.score-b.score).slice(0,3);
}

export function pair(entry,left){
  const {row,index,original}=entry;
  return [raster(pose(row,original,left,true)),raster(pose(row,index,left))];
}

export async function exportComparison(list,left,signal){
  const {GIFEncoder,quantize,applyPalette}=gif.GIFEncoder?gif:gif.default;
  const encoder=GIFEncoder(),{width,height}=stage;
  let elapsed=0,written=0;
  for(const entry of list){
    signal.throwIfAborted();
    const data=new Uint8Array(width*2*height*4);
    pair(entry,left).forEach(({data:src},side)=>{
      for(let i=0;i<src.length;i+=4){
        const pos=i+4*width*(Math.floor(i/(4*width))+side);
        const alpha=src[i+3]/255;
        for(let k=0;k<3;k++)data[pos+k]=Math.round(src[i+k]*alpha+[17,34,39][k]*(1-alpha));
        data[pos+3]=255;
      }
    });
    elapsed+=entry.duration;
    const delay=Math.max(10,Math.round(elapsed/10)*10-written);
    written+=delay;
    const palette=quantize(data,256);
    encoder.writeFrame(applyPalette(data,palette),width*2,height,{palette,delay,repeat:0});
    await new Promise(resolve=>setTimeout(resolve,0));
  }
  encoder.finish();
  return encoder.bytes();
}

// 마지막 반복만 잘라 앞서 재생한 온전한 주기를 보존한다.
export function endAt(rows,entry,position){
  const {row,part}=entry;
  const complete=Math.floor(position/row.count);
  const tail=position%row.count+1;
  const parts=tail===row.count?[{...row,repeat:complete+1}]:
    [...(complete?[{...row,repeat:complete}]:[]),{...row,count:tail,repeat:1}];
  return [...rows.slice(0,part),...parts,...rows.slice(part+1)];
}

// 확대는 진단용 렌더링이 끝난 두 화면에서 동일한 영역만 잘라 표시한다.
export const focusViews=Object.freeze({
  full:{label:'전체',zoom:1},
  head:{label:'머리',zoom:2.5,centerY:stage.ground-180},
  feet:{label:'발',zoom:2.5,centerY:stage.ground},
});

export function previewWindow(view){
  const width=Math.round(stage.width/view.zoom);
  const height=Math.round(stage.height/view.zoom);
  const x=Math.floor((stage.width-width)/2);
  const y=Math.min(stage.height-height,Math.max(0,Math.round((view.centerY??stage.height/2)-height/2)));
  return {x,y,width,height};
}

// 공통 윤곽에는 실험본의 명암을 남기고 서로 다른 영역만 구분한다.
export function silhouetteOverlay(registered,experiment,removed,added){
  const data=experiment.data.slice();
  for(let i=0;i<data.length;i+=4){
    const before=registered.data[i+3]>=128,after=data[i+3]>=128;
    if(before!==after)data.set(after?added:removed,i);
    else if(after)data[i+3]=155;
    else data[i+3]=0;
  }
  return {...experiment,data};
}
