import { storyField, storyOp } from './storyIds.mjs';
import React,{useState} from "react";

const storyEdgeLabels={next:"다음",victory:"승리",defeat:"패배",escape:"도주",fallback:"그 외"};

function listStoryEdges(currentStoryStep){
  const currentStoryEdges=[];
  for(const [key,label] of Object.entries(storyEdgeLabels)){
    if(currentStoryStep[key])currentStoryEdges.push({label,path:[key],to:currentStoryStep[key]});
  }
  for(const [index,option] of (currentStoryStep.options??[]).entries()){
    currentStoryEdges.push({label:option.label,path:[storyField.options,index,storyField.next],to:option.next});
  }
  for(const [index,item] of (currentStoryStep.cases??[]).entries()){
    currentStoryEdges.push({label:JSON.stringify(item.when),path:[storyField.cases,index,storyField.next],to:item.next});
  }
  return currentStoryEdges;
}

export default function StoryConnections({result,busy,apply,seek,select}){
  const [editedStorySteps,setEditedStorySteps]=useState(null);
  const currentStorySteps=editedStorySteps??result.steps;
  function changeStoryEdge(index,path,value){
    const updatedStorySteps=structuredClone(currentStorySteps);
    const currentEdgeObject=path.slice(0,-1).reduce((item,key)=>item[key],updatedStorySteps[index]);
    currentEdgeObject[path.at(-1)]=value;
    setEditedStorySteps(updatedStorySteps);
  }
  return <details className="story-workbench-panel">
    <summary>분기 연결 편집 · 단계부터 재생</summary>
    <p>검수 이동은 현재 조건에서 가장 짧은 입력 경로를 재생합니다. 선택과 전투 결과는 실행 기록에 남습니다. 연결 변경은 모아서 적용하세요.</p>
    <div className="story-edges">
      {currentStorySteps.map((item,index)=><section key={item.id} aria-current={result.cursor===item.id?"step":undefined}>
        <div className="story-toolbar">
          <button onClick={()=>select(item.id)}>{item.id} · {item.op}</button>
          {item.op!==storyOp.branch&&<button disabled={busy||!!editedStorySteps} onClick={()=>seek(item.id)}>여기부터 재생</button>}
        </div>
        {listStoryEdges(item).map(edge=><label key={edge.path.join(".")}>
          <span>{edge.label} →</span>
          <select aria-label={item.id+" · "+edge.label+" 연결"} disabled={busy} value={edge.to}
            onChange={event=>changeStoryEdge(index,edge.path,event.target.value)}>
            {currentStorySteps.map(target=><option key={target.id} value={target.id}>{target.id} · {target.op}</option>)}
          </select>
        </label>)}
        {item.op===storyOp.complete&&<p>{item.nextScene??"장면 종료"}</p>}
      </section>)}
    </div>
    <div className="story-toolbar">
      <button disabled={busy||!editedStorySteps} onClick={()=>apply({steps:editedStorySteps})}>연결 검사 후 적용</button>
      <button disabled={busy||!editedStorySteps} onClick={()=>setEditedStorySteps(null)}>연결 수정 취소</button>
    </div>
  </details>;
}
