import { storyAttack, storyBinding, storyFacing } from './storyIds.mjs';
import React,{useState} from "react";

function RuntimeBindings({field,stage,busy,apply}){
  const [draft,setDraft]=useState(field);
  const update=(path,value)=>{
    const next=structuredClone(draft);
    let parent=next.bindings;
    for(const key of path.slice(0,-1))parent=parent[key];
    parent[path.at(-1)]=value;
    setDraft(next);
  };
  const anchors=Object.keys(stage?.anchors??{});
  function property(value,path){
    const key=path.at(-1),group=path[0],label=path.join(" · ");
    if(value&&typeof value==="object"){
      return <fieldset key={label}><legend>{key}</legend>
        {Object.entries(value).map(([name,child])=>property(child,[...path,name]))}
      </fieldset>;
    }
    const choices=key===storyBinding.direction?[storyFacing.left,storyFacing.right]:key===storyBinding.attackMotion?[storyAttack.melee,storyAttack.ranged]:
      stage&&(group===storyBinding.positions||group===storyBinding.formations||[storyBinding.anchor,storyBinding.position,storyBinding.encounterPosition,storyBinding.returnPosition].includes(key))?anchors:null;
    if(typeof value==="boolean")return <label key={label}><input type="checkbox" checked={value}
      onChange={e=>update(path,e.target.checked)}/>{key}</label>;
    return <label key={label}>{key}
      {choices?<select aria-label={label} value={value??""} required onChange={e=>update(path,e.target.value)}>
        <option value="">선택</option>
        {choices.map(name=><option key={name} value={name}>{name}{choices===anchors?" · "+(stage.anchors[name]?.join(", ")??"미배치"):""}</option>)}
      </select>:<input aria-label={label} type={typeof value==="number"?"number":"text"} required
        value={value??""} onChange={e=>update(path,typeof value==="number"?Number(e.target.value):e.target.value)}/>}
    </label>;
  }
  return <form onSubmit={event=>{event.preventDefault();apply({field:draft});}}>
    <fieldset disabled={busy}>
      <legend>저장 순서</legend>
      <p>{draft.saveSlots.join(" → ")}</p>
      {Object.entries(draft.bindings).map(([name,value])=><details key={name}>
        <summary>{{requirements:"달성 요건",contacts:"시설과 NPC",confirmations:"행동 승인 효과",stages:"맵별 무대",presentation:"화면 표시",regions:"목표 영역",positions:"행동 위치",cast:"등장 배우",inspections:"조사 결과",encounters:"전투와 복귀",formations:"합류 대형",records:"기록",rewards:"보상"}[name]||name}</summary>
        {value&&typeof value==="object"?Object.entries(value).map(([id,entry])=>property(entry,[name,id])):property(value,[name])}
      </details>)}
      <div className="story-toolbar">
        <button type="button" onClick={()=>setDraft(field)}>수정 취소</button>
        <button>바인딩 적용 후 처음부터</button>
      </div>
    </fieldset>
  </form>;
}

export default function StoryBindings({result,busy,apply}){
  const field=result.field;
  if(!field?.bindings||!Array.isArray(field.saveSlots))return null;
  return <details className="story-bindings">
    <summary>게임 바인딩 · 위치와 조건 편집</summary>
    <p>대본의 지점 이름으로 실제 필드 좌표를 연결합니다. 변경 후 필드 사전검사를 실행하세요.</p>
    <RuntimeBindings key={result.header.sceneId+JSON.stringify(field)} field={field} stage={result.stage} busy={busy} apply={apply}/>
  </details>;
}
