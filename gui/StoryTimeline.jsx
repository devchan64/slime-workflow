import React,{useState} from "react";
import {getStoryPreviewTiming} from "./storyEditorState.mjs";

const labels={camera:"카메라",appear:"등장",disappear:"퇴장",moveVisual:"이동",motion:"동작",face:"방향",emote:"표정",
  wait:"대기",sound:"효과음",music:"음악",fade:"전환",show:"삽화",say:"대사"};
const fields={camera:["focus","durationMs"],appear:["actor","anchor"],disappear:["actor"],moveVisual:["actor","path","durationMs"],
  motion:["actor","clip"],face:["actor","direction"],emote:["actor","expression"],wait:["durationMs"],sound:["asset"],fade:["direction","durationMs"]};
const fieldLabels={id:"명령 ID",actor:"배우",focus:"대상",mode:"방식",zoom:"확대율",durationMs:"시간(ms)",path:"경로",
  anchor:"지점",direction:"방향",clip:"동작",asset:"에셋",expression:"표정",text:"대사",action:"행동",portrait:"초상"};
const lane=item=>item.actor||({camera:"카메라",sound:"소리",music:"소리",wait:"대기"}[item.op]||"화면");
const getTrackDurationMs=storyCommand=>getStoryPreviewTiming(storyCommand).durationMs;

function Segment({step,apply,busy}){
  const [items,setItems]=useState(step.children??[step]);
  const dirty=JSON.stringify(items)!==JSON.stringify(step.children??[step]);
  const [op,setOp]=useState("camera");
  const update=(index,change)=>setItems(items.map((item,i)=>index===i?{...item,...change}:item));
  const span=Math.max(...items.map(getTrackDurationMs),1);
  function add(){
    let n=items.length+1;
    while(items.some(item=>item.id==="track"+n))n++;
    const next={id:"track"+n,op};
    fields[op].forEach(key=>next[key]=key==="durationMs"?span:"");
    setItems([...items,next]);
  }
  return <form onSubmit={event=>{
    event.preventDefault();
    apply(step.children?{...step,children:items}:items[0]);
  }}>
    <fieldset disabled={busy}>
      <legend>{step.id} · {step.children?"병렬 구간":"단일 연출"} · 0 ~ {span} ms</legend>
      {items.map((item,index)=><div className="story-track" key={index}>
        <strong>{lane(item)} · {labels[item.op]||item.op}</strong>
        <div className="story-track-time"><i aria-hidden="true" style={{width:100*getTrackDurationMs(item)/span+"%"}}/><span>{getStoryPreviewTiming(item).label}</span></div>
        <div className="story-toolbar">{Object.entries(item).filter(([key,value])=>!["next","op","at"].includes(key)&&
          (key!=="id"||step.children)&&["string","number"].includes(typeof value)).map(([key,value])=>
          <label key={key}>{fieldLabels[key]||key}
            <input required aria-label={step.id+" "+(index+1)+" "+(fieldLabels[key]||key)}
              type={typeof value==="number"?"number":"text"} min={key==="durationMs"?1:undefined} step={key==="zoom"?"any":undefined}
              value={value} onChange={event=>update(index,{[key]:typeof value==="number"?Number(event.target.value):event.target.value})}/>
          </label>)}
          {step.children&&<button type="button" disabled={items.length===1} onClick={()=>setItems(items.filter((_,i)=>i!==index))}>행 삭제</button>}
        </div>
      </div>)}
      <div className="story-toolbar">
        {step.children&&<>
          <select aria-label="추가할 연출" value={op} onChange={event=>setOp(event.target.value)}>
            {Object.keys(fields).map(key=><option key={key} value={key}>{labels[key]}</option>)}
          </select>
          <button type="button" onClick={add}>병렬 행 추가</button>
          <button type="button" disabled={items.filter(item=>"durationMs" in item).length<2}
            onClick={()=>setItems(items.map(item=>"durationMs" in item?{...item,durationMs:span}:item))}>긴 연출에 맞추기</button>
        </>}
        <button type="button" disabled={!dirty} onClick={()=>setItems(step.children??[step])}>수정 취소</button>
        <button disabled={!dirty}>검사 후 대본에 적용</button>
      </div>
    </fieldset>
  </form>;
}

export default function StoryTimeline({result,busy,apply}){
  const steps=result.steps.filter(step=>step.children||Object.hasOwn(labels,step.op)&&step.op!=="say");
  const [selected,select]=useState("");
  if(!steps.length)return null;
  const current=steps.find(s=>s.id===selected)??steps.find(s=>s.id===result.cursor)??steps[0];
  const lanes=[...new Set(steps.flatMap(step=>(step.children??[step]).map(lane)))];
  return <details className="story-timeline">
    <summary>배우별 타임라인 · 병렬 구간 편집</summary>
    <p>대본 순서로 연출 구간을 표시합니다. 같은 열의 명령은 동시에 시작합니다. ‘검수 기본값’은 대본에 시간이 지정되지 않은 명령의 표시 시간입니다. 구간을 선택해 수정한 뒤 적용하면 처음부터 검수합니다.</p>
    <div className="story-track-scroll" tabIndex={0} role="region" aria-label="배우별 타임라인 표"><table>
      <thead><tr><th scope="col">배우 / 대상</th>{steps.map(step=><th scope="col" key={step.id}>
        <button disabled={busy} aria-pressed={step===current} onClick={()=>select(step.id)}>{step.id}</button>
      </th>)}</tr></thead>
      <tbody>{lanes.map(name=><tr key={name}><th scope="row">{name}</th>{steps.map(step=>{
        const items=step.children??[step];
        const max=Math.max(...items.map(getTrackDurationMs),1);
        return <td key={step.id}>{items.filter(item=>lane(item)===name).map(item=>
          <button key={item.id} disabled={busy} onClick={()=>select(step.id)} aria-pressed={step===current}
            style={{"--portion":100*getTrackDurationMs(item)/max+"%"}}>{labels[item.op]||item.op} · {getStoryPreviewTiming(item).label}</button>)}</td>;
      })}</tr>)}</tbody>
    </table></div>
    <Segment key={result.digest+current.id} step={current} busy={busy}
      apply={updated=>apply({steps:result.steps.map(step=>step===current?updated:step)})}/>
  </details>;
}
