import { storyField, storyMusicAction, storyOp } from './storyIds.mjs';
import React,{useEffect,useRef,useState} from "react";
import {getStoryPreviewTiming} from "./storyEditorState.mjs";

const TRACK_ID_PREFIX = 'track';
const DIRECTION_ID_PREFIX = 'direction-';
const INITIAL_HOLD_ID = 'hold';

const labels={camera:"카메라",appear:"등장",disappear:"퇴장",moveVisual:"이동",motion:"동작",face:"방향",emote:"표정",
  wait:"대기",sound:"효과음",music:"음악",fade:"전환",show:"삽화",say:"대사"};
const fields={
  [storyOp.show]: [storyField.asset,storyField.durationMs],
  [storyOp.say]: [storyField.actor,storyField.text],
  [storyOp.music]: [storyField.action,storyField.asset],
  [storyOp.camera]: [storyField.focus,storyField.durationMs],
  [storyOp.appear]: [storyField.actor,storyField.anchor],
  [storyOp.disappear]: [storyField.actor],
  [storyOp.moveVisual]: [storyField.actor,storyField.path,storyField.durationMs],
  [storyOp.motion]: [storyField.actor,storyField.clip],
  [storyOp.face]: [storyField.actor,storyField.direction],
  [storyOp.emote]: [storyField.actor,storyField.expression],
  [storyOp.wait]: [storyField.durationMs],
  [storyOp.sound]: [storyField.asset],
  [storyOp.fade]: [storyField.direction,storyField.durationMs]
};
const fieldLabels={id:"명령 ID",actor:"배우",focus:"대상",mode:"방식",zoom:"확대율",durationMs:"시간(ms)",path:"경로",
  anchor:"지점",direction:"방향",clip:"동작",asset:"에셋",expression:"표정",text:"대사",action:"행동",portrait:"초상"};
const hiddenTrackFields = new Set([storyField.next, storyField.op, storyField.at, storyField.portrait]);

function editableTrackFields(item, parallel) {
  return Object.entries(item).filter(([key, value]) => {
    if (hiddenTrackFields.has(key)) return false;
    if (key === storyField.id && !parallel) return false;
    return typeof value === "string" || typeof value === "number";
  });
}

const lane=item=>item.actor||({camera:"카메라",sound:"소리",music:"소리",wait:"대기"}[item.op]||"화면");
const getTrackDurationMs=storyCommand=>getStoryPreviewTiming(storyCommand).durationMs;

function Segment({step,apply,busy,onDirtyChange}){
  const [items,setItems]=useState(step.children??[step]);
  const fieldsetRef=useRef(null);
  const dirty=JSON.stringify(items)!==JSON.stringify(step.children??[step]);
  const [op,setOp]=useState(storyOp.camera);
  const changeItems=next=>{setItems(next);onDirtyChange(JSON.stringify(next)!==JSON.stringify(step.children??[step]));};
  const update=(index,change)=>changeItems(items.map((item,i)=>index===i?{...item,...change}:item));
  const canAlignDurations = items.filter(item => storyField.durationMs in item).length >= 2;
  const span=Math.max(...items.map(getTrackDurationMs),1);
  function add(){
    let n=items.length+1;
    while(items.some(item=>item.id===TRACK_ID_PREFIX+n))n++;
    const next={id:TRACK_ID_PREFIX+n,op};
    fields[op].forEach(key=>next[key]=key===storyField.durationMs?span:"");
    if(op===storyOp.music)next.action=storyMusicAction.play;
    changeItems([...items,next]);
  }
  return <form onSubmit={event=>{
    event.preventDefault();
    apply(step.children?{...step,children:items}:items[0]);
  }}>
    <fieldset ref={fieldsetRef} disabled={busy}>
      <legend>{step.id} · {step.children?"병렬 구간":"단일 연출"} · 0 ~ {span} ms</legend>
      {items.map((item,index)=><div className="story-track" key={index}>
        <strong>{lane(item)} · {labels[item.op]||item.op}</strong>
        <div className="story-track-time"><i aria-hidden="true" style={{width:100*getTrackDurationMs(item)/span+"%"}}/><span>{getStoryPreviewTiming(item).label}</span></div>
        <div className="story-toolbar">{editableTrackFields(item, step.children).map(([key,value])=>
          item.op===storyOp.music&&key===storyField.action?<label key={key}>음악
            <select value={value} onChange={event=>{
              const replacement={...item,action:event.target.value};
              if(replacement.action===storyMusicAction.stop)delete replacement.asset;else replacement.asset??="";
              changeItems(items.map((entry,i)=>index===i?replacement:entry));
            }}><option value={storyMusicAction.play}>재생</option><option value={storyMusicAction.stop}>종료</option></select></label>:
          <label key={key}>{fieldLabels[key]||key}
            <input required aria-label={step.id+" "+(index+1)+" "+(fieldLabels[key]||key)}
              type={typeof value==="number"?"number":"text"} min={key===storyField.durationMs?1:undefined} step={key===storyField.zoom?"any":undefined}
              value={value} onChange={event=>update(index,{[key]:typeof value==="number"?Number(event.target.value):event.target.value})}/>
          </label>)}
          {[storyOp.say,storyOp.emote].includes(item.op)&&<label>초상 ID (선택)
            <input value={item.portrait??""} onChange={event=>{
              const replacement={...item,portrait:event.target.value.trim()};
              if(!replacement.portrait)delete replacement.portrait;
              changeItems(items.map((entry,i)=>index===i?replacement:entry));
            }}/>
          </label>}
          {step.children&&<button type="button" disabled={items.length===1} onClick={()=>changeItems(items.filter((_,i)=>i!==index))}>행 삭제</button>}
        </div>
      </div>)}
      <div className="story-toolbar">
        {step.children&&<>
          <select aria-label="추가할 연출" value={op} onChange={event=>setOp(event.target.value)}>
            {Object.keys(fields).map(key=><option key={key} value={key}>{labels[key]}</option>)}
          </select>
          <button type="button" onClick={add}>병렬 행 추가</button>
          <button type="button" disabled={!canAlignDurations}
            onClick={()=>changeItems(items.map(item=>storyField.durationMs in item?{...item,durationMs:span}:item))}>긴 연출에 맞추기</button>
        </>}
        <button type="button" disabled={!dirty} onClick={event=>{const trigger=event.currentTarget;const restoreFocus=document.activeElement===trigger;changeItems(step.children??[step]);if(restoreFocus)requestAnimationFrame(()=>{if(document.activeElement===document.body||document.activeElement===trigger)fieldsetRef.current?.querySelector('input:not(:disabled),select:not(:disabled)')?.focus();});}}>수정 취소</button>
        <button disabled={!dirty}>검사 후 대본에 적용</button>
      </div>
      {step.children&&items.length===1&&<small>병렬 구간에 한 행 이상 남겨야 합니다.</small>}
      {step.children&&!canAlignDurations&&<small>시간을 맞추려면 길이가 지정된 연출 두 개가 필요합니다.</small>}
      <p role="status">{dirty ? "이 구간에 적용하지 않은 변경이 있습니다." : "이 구간에 변경된 내용이 없습니다."}</p>
    </fieldset>
  </form>;
}

function StoryDirectionInsert({result,busy,apply,select}){
  const slots=result.field?.saveSlots?.slice(0,-1)??[];
  const candidates=result.steps.filter(item=>slots.includes(item.id)&&item.next);
  const maps=result.stage?[result.stage]:result.mapViews??[];
  if(!candidates.length||!maps.length)return null;
  return <form className="story-toolbar" onSubmit={event=>{
    event.preventDefault();
    const values=new FormData(event.currentTarget);
    const steps=structuredClone(result.steps);
    const index=steps.findIndex(item=>item.id===values.get("slot"));
    const before=steps[index];
    let count=1;
    while(steps.some(item=>item.id===DIRECTION_ID_PREFIX+count))count++;
    const id=DIRECTION_ID_PREFIX+count;
    steps.splice(index+1,0,{op:storyOp.parallel,id,children:[{id:INITIAL_HOLD_ID,op:storyOp.wait,durationMs:500}],next:before.next});
    before.next=id;
    const field=structuredClone(result.field);
    if(!result.stage){
      const mapId=values.get("map");
      field.bindings.stages??={};
      field.bindings.stages[mapId]??={mapId,anchors:{},cast:{},paths:{}};
      field.bindings.directionMaps??={};
      field.bindings.directionMaps[before.id]=mapId;
    }
    select(id);apply({steps,field});
  }}>
    <fieldset disabled={busy}>
      <legend>저장 단계 사이에 연출 추가</legend>
      <label>직전 단계<select name="slot" defaultValue={result.cursor}>
        {candidates.map(item=><option key={item.id} value={item.id}>{item.id} · {item.label||item.text||item.objective}</option>)}
      </select></label>
      <label>연출 맵<select name="map">{maps.map(item=><option key={item.mapId}>{item.mapId}</option>)}</select></label>
      <button>병렬 구간 추가</button>
      <small>기본 대기 500ms가 들어갑니다. 배우·대사·카메라 등을 추가한 뒤 대기 행을 조정하세요.</small>
    </fieldset>
  </form>;
}

export default function StoryTimeline({result,busy,apply,dirty,setDirty}){
  const steps=result.steps.filter(step=>step.children||Object.hasOwn(labels,step.op)&&step.op!==storyOp.say);
  const [selected,select]=useState("");
  useEffect(()=>setDirty(false),[result.digest,setDirty]);
  const insert=<StoryDirectionInsert result={result} busy={busy||dirty} apply={apply} select={select}/>;
  if(!steps.length)return result.field?<details className="story-timeline"><summary>배우별 타임라인 · 병렬 구간 편집</summary>{insert}</details>:null;
  const current=steps.find(s=>s.id===selected)??steps.find(s=>s.id===result.cursor)??steps[0];
  const position=steps.indexOf(current);
  const lanes=[...new Set(steps.flatMap(step=>(step.children??[step]).map(lane)))];
  return <details className="story-timeline">
    <summary>배우별 타임라인 · 병렬 구간 편집</summary>
    <p>대본 순서로 연출 구간을 표시합니다. 같은 열의 명령은 동시에 시작합니다. ‘검수 기본값’은 대본에 시간이 지정되지 않은 명령의 표시 시간입니다. 구간을 선택해 수정한 뒤 적용하면 처음부터 검수합니다.</p>
    {insert}
    <div className="story-timeline-navigation">
      <label>편집할 구간 <select aria-label="편집할 구간" value={current.id} disabled={busy||dirty} onChange={event=>select(event.target.value)}>{steps.map((step,index)=><option key={step.id} value={step.id}>{index+1}. {step.id}</option>)}</select></label>
      <button type="button" disabled={busy||dirty||position===0} onClick={()=>select(steps[position-1].id)}>이전 구간</button>
      <button type="button" disabled={busy||dirty||position===steps.length-1} onClick={()=>select(steps[position+1].id)}>다음 구간</button>
      <span>{position+1} / {steps.length}</span>
    </div>
    {dirty&&<p role="status">다른 구간으로 이동하려면 변경을 적용하거나 수정 취소하세요.</p>}
    <div className="story-track-scroll" tabIndex={0} role="region" aria-label="배우별 타임라인 표"><table>
      <thead><tr><th scope="col">배우 / 대상</th>{steps.map(step=><th scope="col" key={step.id}>
        <button disabled={busy||dirty} aria-pressed={step===current} onClick={()=>select(step.id)}>{step.id}</button>
      </th>)}</tr></thead>
      <tbody>{lanes.map(name=><tr key={name}><th scope="row">{name}</th>{steps.map(step=>{
        const items=step.children??[step];
        const max=Math.max(...items.map(getTrackDurationMs),1);
        return <td key={step.id}>{items.filter(item=>lane(item)===name).map(item=>
          <button key={item.id} disabled={busy||dirty} onClick={()=>select(step.id)} aria-pressed={step===current}
            style={{"--portion":100*getTrackDurationMs(item)/max+"%"}}>{labels[item.op]||item.op} · {getStoryPreviewTiming(item).label}</button>)}</td>;
      })}</tr>)}</tbody>
    </table></div>
    <Segment key={result.digest+current.id} step={current} busy={busy} onDirtyChange={value=>{if(value)select(current.id);setDirty(value);}}
      apply={updated=>apply({steps:result.steps.map(step=>step===current?updated:step)})}/>
  </details>;
}
