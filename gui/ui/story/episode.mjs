import { storyBattleResult, storyEpisode, storyField, storyInput, storyMode, storyOp, storyScope } from '../../storyIds.mjs';
const APPROACH_SCREEN = 'approach';
const APPROACH_NOTICE_ACTOR = '접근';
const PROLOGUE_ART_SCENE = 'CS-GARAM-SC0014';
const PROLOGUE_ART_SCREEN = 'step-09.2';
const UNKNOWN_EPISODE = 'unknown_episode';
const EPISODE_QUERY = 'episode';

// 기존 링크와 로컬 검수본은 읽을 때만 현재 가람편 ID로 해석한다.
export function currentStoryIds(text){
  return text.replace(/\bMS-S01-(?=EP\d{2})/g,"CS-GARAM-")
    .replace(/\bMS-(?=(?:SC|EV|CH|PT|IT|FL)\d)/g,"CS-GARAM-")
    .replace(/\bMS-01\b/g,"CS-GARAM").replace(/\bms-s01-(?=ep\d{2})/g,"cs-garam-");
}

export function storyLabel(id){
  if(typeof id!=="string")return id;
  const match=/^(?:cs-garam|ms-s01)-ep([0-9]{2})(?:-art-([0-9]{3})(?:-(main|v[0-9]+))?)?$/i.exec(id);
  if(!match)return id;
  const [,episode,art,version]=match;
  return ["가람편 EP"+episode,art&&"삽화 "+art,version].filter(Boolean).join(" · ");
}

export function matchesStoryImage(id,frame,query){
  const term=currentStoryIds(query.trim()).toLowerCase();
  return [id,storyLabel(id),frame].some(value=>value?.toLowerCase().includes(term));
}

export const screenKey=r=>r.scene+"/"+r.screen+(r.variant?"/"+r.asset:"");
export const screenLabel=r=>[r.scene,r.screen,r.variant&&storyLabel(r.asset)].filter(Boolean).join(" · ");
export const stepId=r=>r.screen.split(".")[0];
// 접근 안내와 실제 이동 명령 모두 approach라는 화면 ID를 쓴다.
export const reviewStep=r=>r.screen===APPROACH_SCREEN&&r.actor===APPROACH_NOTICE_ACTOR?null:stepId(r);
export const routeKey=r=>r.scene+"/"+r.route;

export const reviewKind=note=>note?.kind||"";

export const reviewState={unchecked:"미검토",waiting:"작업 대기",fixed:"수정 완료",complete:"검수 완료",held:"보류"};
export const markedOnly="판정만";
export const reviewStatus=note=>note?.status||reviewState.unchecked;

// 장면·경로로 좁힌 목록에서 현재 검수 기록만 판정에 반영한다.
export function filterReviewScreens(screens,notes,filter){
  if(!filter)return screens;
  return screens.filter(screen=>{
    const note=notes[screenKey(screen)];
    const kind=reviewKind(note);
    if(filter===markedOnly)return Boolean(kind);
    return filter===kind||filter===reviewStatus(note);
  });
}

export function productionRequest(episode,row,note,context,candidate){
  return {episode,kind:reviewKind(note),context:context.map(({prior,...screen})=>screen),
    reference:row.asset,instructions:note?.memo||"",proposal:candidate};
}

// 필터와 삽화 변형에 관계없이 장면별 선행 지문 다음에 본 단계 번호를 붙인다.
export function displayScreenFor(rows){
  const last=new Map();
  for(const {scene,screen} of rows){
    const match=/^(step-\d+)\.(\d+)$/.exec(screen);
    if(!match)continue;
    const key=scene+"/"+match[1];
    last.set(key,Math.max(last.get(key)||0,Number(match[2])));
  }
  return ({scene,screen})=>{
    const n=last.get(scene+"/"+screen);
    return n?screen+"."+(n+1):screen;
  };
}

export function screens(rows){
  const unique=new Map();
  const first=new Map(),variants=new Set();
  for(const r of rows){
    const key=screenKey(r);
    if(first.has(key)&&first.get(key)!==r.asset)variants.add(key);
    first.set(key,r.asset);
  }
  const tails=new Map(),edges=new Map(),incoming=new Map();
  for(const r of rows){
    const row={...r,variant:variants.has(screenKey(r))};
    const key=screenKey(row);
    if(!unique.has(key))unique.set(key,{...row,routes:[]});
    const routes=unique.get(key).routes;
    if(!routes.includes(r.route))routes.push(r.route);
    const path=routeKey(r),prev=tails.get(path);
    if(!edges.has(key))edges.set(key,new Set());
    if(prev&&prev!==key&&!edges.get(prev).has(key)){
      edges.get(prev).add(key);
      incoming.set(key,(incoming.get(key)||0)+1);
    }
    tails.set(path,key);
  }
  // 경로별 순서를 모두 만족하면서 먼저 등장한 분기를 끝까지 보여 준다.
  const ordered=[];
  while(unique.size){
    const key=Array.from(unique.keys()).find(id=>!incoming.get(id));
    // 순환 경로는 남은 화면을 원래 순서로 보존한다.
    if(key===undefined)return ordered.concat([...unique.values()]);
    ordered.push(unique.get(key));
    unique.delete(key);
    for(const next of edges.get(key))incoming.set(next,incoming.get(next)-1);
  }
  return ordered;
}

// 선택지의 표시 순서와 DSL 경로 번호가 다를 수 있어 단계 ID로 연결한다.
export function choiceDisplay(rows){
  const questions=new Map(),branches=new Map();
  for(const row of rows){
    if(row.actor!=="선택")continue;
    const lines=row.text.split(/\r?\n/);
    const start=lines.findIndex(line=>line.trimStart().startsWith("`"));
    if(start<0)continue;
    const matches=lines.slice(start).filter(line=>line.trim()).map(line=>/^\s*`([^`]+)`\s+(.+)$/.exec(line));
    if(!matches.length||matches.some(match=>!match))continue;
    const options=matches.map(([,id,text],index)=>({id,text,number:index+1}));
    questions.set(row,{prompt:lines.slice(0,start).join("\n").trim(),options});
    for(const option of options)branches.set(row.scene+"/"+row.screen+"-"+option.id,option.number);
  }
  return {questions,branchNumber:row=>branches.get(row.scene+"/"+stepId(row).replace(/-\d+$/,""))};
}

// 프롤로그는 의도적인 무삽화 화면과 제작 지시가 남은 화면을 구분한다.
export function needsIllustration(episode,row){
  return episode!==storyEpisode.prologue || (row.scene===PROLOGUE_ART_SCENE && row.screen===PROLOGUE_ART_SCREEN);
}

export function groups(rows,notes,episode){
  const result=[];
  for(const row of rows){
    const asset=notes[screenKey(row)]?.asset||row.asset;
    const pending=!asset&&needsIllustration(episode,row);
    const last=result.at(-1);
    if(!last||last.asset!==asset||last.scene!==row.scene||last.pending!==pending)
      result.push({scene:row.scene,asset,pending,items:[]});
    result.at(-1).items.push(row);
  }
  return result;
}

export function changePictures(field,changes,episode,assets){
  const draft=structuredClone(field);
  const bindings=draft?.bindings;
  if(!bindings?.illustrations)throw Error("이 장면에는 편집 가능한 삽화 바인딩이 없습니다.");
  const {screens,palette}=bindings.illustrations;
  for(const {screen,asset} of changes){
    const parts=/^(cs-garam-ep\d+)-(art-\d+)-(?:main|v\d+)$/.exec(asset);
    if(!parts||!assets[asset])throw Error("등록 삽화를 선택하세요.");
    const owner=parts[1].toUpperCase();
    const ref=(owner===episode?"":owner+"/")+parts[2];
    let name=Object.keys(palette).find(k=>palette[k].ref===ref);
    if(!name){
      name="review-"+asset;
      palette[name]={kind:"scene",ref,alt:assets[asset].frame||asset};
    }
    const [step,page]=screen.split(".");
    const turns=bindings.narration?.[step];
    if(page){
      const turn=turns?.[Number(page)-1];
      if(!turn||turn.op!==storyOp.say)throw Error(screen+" 지문을 확인하세요.");
      turn.picture=name;
    }else{
      if(!Object.hasOwn(screens,step)||typeof screens[step]!=="string")throw Error(screen+" 연결을 직접 확인하세요.");
      // 기본 그림을 바꿔도 해당 그림을 상속하던 개별 지문은 보존한다.
      if(Array.isArray(turns))for(const turn of turns){
        if(turn.op===storyOp.say&&!turn.picture&&palette[screens[step]])turn.picture=screens[step];
      }
      screens[step]=name;
    }
  }
  return draft;
}

// 경로표에서 사라진 버전만 같은 삽화 번호의 main으로 연결한다.
export function currentReviewAssets(notes,assets){
  function resolve(note){
    if(typeof note?.asset!=="string"||Object.hasOwn(assets,note.asset))return note;
    const id=note.asset.replace(/^(cs-garam-ep\d+-art-\d+)-v[1-9]\d*$/,"$1-main");
    return Object.hasOwn(assets,id)?{...note,asset:id}:note;
  }
  let result=notes;
  for(const [key,note] of Object.entries(notes)){
    let next=resolve(note);
    if(Array.isArray(note?.log)){
      const log=note.log.map(resolve);
      if(log.some((entry,i)=>entry!==note.log[i]))next={...next,log};
    }
    if(next===note)continue;
    if(result===notes)result={...notes};
    result[key]=next;
  }
  return result;
}

// 브라우저 기록은 현재 경로표와 등록 삽화에 맞는 경우에만 편집에 사용한다.
export function readNotes(text,rows,assets){
  const raw=JSON.parse(text);
  if(raw&&typeof raw==="object"&&!Array.isArray(raw)){
    for(const [key,note] of Object.entries(raw)){
      const next=currentStoryIds(key);
      if(next!==key){
        if(Object.hasOwn(raw,next))return null;
        delete raw[key];
        raw[next]=note;
      }
      for(const entry of [note,...(Array.isArray(note?.log)?note.log:[])])
        if(typeof entry?.asset==="string")entry.asset=currentStoryIds(entry.asset);
    }
  }
  const object=value=>value!==null&&typeof value==="object"&&!Array.isArray(value);
  const valid=value=>object(value)&&Object.entries(value).every(([name,item])=>
    ["kind","status",storyField.asset,"memo","at"].includes(name)&&typeof item==="string"&&
    (name!==storyField.asset||!item||Object.hasOwn(assets,item)));
  if(!object(raw))return null;
  const notes=currentReviewAssets(raw,assets);
  const byKey=new Map(rows.map(row=>[screenKey(row),row]));
  for(const [key,note] of Object.entries(notes)){
    if(!byKey.has(key)||!object(note))return null;
    const {log=[],...current}=note;
    if(!valid(current)||!Array.isArray(log)||!log.every(valid))return null;
    if(byKey.get(key).variant&&(current.asset||log.some(x=>x.asset)))return null;
  }
  return notes;
}

// 경로표에는 연출 전용 단계가 생략될 수 있으므로 화면으로 등록된 단계끼리 비교한다.
export function playbackPath(rows,scene,route,target){
  const steps=new Set(),expected=[];
  for(const row of rows){
    if(row.scene!==scene)continue;
    const id=reviewStep(row);
    if(!id)continue;
    steps.add(id);
    if(row.route===route&&expected.at(-1)!==id&&expected.at(-1)!==target)expected.push(id);
  }
  if(expected.at(-1)!==target)throw Error("선택한 경로에서 재생할 단계를 찾지 못했습니다.");
  return {steps,expected};
}

// 서버의 최단 경로가 다른 선택지를 지났다면 갈라진 구간만 실제 검수 입력으로 다시 진행한다.
export async function followPlaybackPath(initial,path,preview,choices){
  const {steps,expected}=path;
  const target=expected.at(-1);
  const mismatch=()=>new Error("선택한 경로와 대본의 단계가 다릅니다. 경로와 분기 연결을 확인하세요.");
  const suffix=new Map(initial.inputs.map((input,i)=>[input.step,i]));
  let current=initial;
  for(let count=0;count<=256;count++){
    const trace=[...current.inputs.map(input=>input.step),current.cursor].filter(id=>steps.has(id));
    const wrong=trace.findIndex((id,i)=>id!==expected[i]);
    if(wrong<0&&current.cursor===target&&trace.length===expected.length)return current;
    if(wrong>=0){
      const previous=expected[wrong-1];
      const choice=current.steps.find(s=>s.id===previous&&s.op===storyOp.choice);
      const option=choice?.options.find(o=>o.next===expected[wrong]);
      const index=current.inputs.findIndex(i=>i.step===previous);
      if(!option||index<0||current.inputs[index].value===option.id)throw mismatch();
      current=await preview([...current.inputs.slice(0,index),{step:previous,event:storyInput.choice,value:option.id}]);
      continue;
    }
    const index=suffix.get(current.cursor);
    if(index!==undefined){
      current=await preview([...current.inputs,...initial.inputs.slice(index)]);
      continue;
    }
    const available=choices(current.view);
    const next=available.find(([,event,value])=>event===storyInput.battle&&value===storyBattleResult.victory)??
      (available.length===1?available[0]:null);
    if(!next)throw mismatch();
    const [,event,value]=next;
    current=await preview([...current.inputs,{step:current.cursor,event,value}]);
  }
  throw mismatch();
}

export function storySelection(search){
  const key=currentStoryIds(new URLSearchParams(search).get(EPISODE_QUERY)??"");
  const opening=key===storyScope.opening;
  const edit=key===storyScope.all||key===storyScope.special;
  return {
    episode:/^CS-GARAM-EP\d+$/.test(key)?key:storyEpisode.defaultEpisode,
    scope:opening||edit?key:storyScope.episode,
    mode:edit?storyMode.edit:storyMode.review,
    scene:opening?storyScope.opening:""
  };
}

export function storySelectionUrl(href,key){
  const url=new URL(href);
  url.searchParams.set(EPISODE_QUERY,key);
  return url.href;
}

export async function readEpisodeResponse(response,episode,initial){
  const value=await response.json().catch(()=>null);
  if(response.ok&&value?.rows&&value?.scenes)return value;
  if(initial&&response.status===422&&value?.code===UNKNOWN_EPISODE&&episode!==storyEpisode.defaultEpisode)return null;
  const reason=value?.error||"검수 응답을 읽지 못했습니다. 워크플로 서버 상태를 확인하세요.";
  throw Error(episode+" · HTTP "+response.status+" · "+reason);
}
