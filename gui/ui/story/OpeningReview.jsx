import { storyOp } from '../../storyIds.mjs';
import {managementRequestPaths} from '../../managementPaths.mjs';
import {storyLabel} from "./episode.mjs";
import React,{useEffect,useRef,useState} from "react";
import {storySpeakerName,getStoryPreviewTiming,openingRows,readStoryPreviewResult} from "../../storyEditorState.mjs";
import StoryImage from "./StoryImage.jsx";

export default function OpeningReview({current,stale,busy,openScene}){
  const [original,setOriginal]=useState(null),[error,setError]=useState("");
  const [retry,setRetry]=useState(0),[zoom,setZoom]=useState("");
  const dialog=useRef(null);
  // 다른 대본을 편집 중이면 재생을 요청하기 전까지 편집기 상태와 분리한다.
  const load=!current&&!stale;
  useEffect(()=>{
    if(!load)return;
    const controller=new AbortController();
    setError("");
    setOriginal(null);
    fetch(managementRequestPaths.storyPreview,{
      method:"POST",headers:{"Content-Type":"application/json"},signal:controller.signal,
      body:JSON.stringify({sceneId:"opening",facts:{openingPending:true},inputs:[]}),
    }).then(readStoryPreviewResult).then(value=>{
      if(!controller.signal.aborted)setOriginal(value);
    }).catch(problem=>{if(!controller.signal.aborted)setError(problem.message);});
    return ()=>controller.abort();
  },[load,retry]);

  if(stale)return <p role="status">오프닝을 수정했습니다. 편집에서 ‘검사 후 처음부터’를 실행해 주세요.</p>;
  const preview=current??original;
  if(!preview)return error?<p role="alert">{error} <button onClick={()=>setRetry(n=>n+1)}>다시 시도</button></p>
    :<p role="status">오프닝을 불러오는 중입니다…</p>;
  const rows=openingRows(preview);
  return <div className="episode-reader">
    <h3>{preview.header.title} · {rows.length}단계</h3>
    {rows.map(({step,pages},index)=><div className="episode-block" key={step.id}>
      <div>{pages.map(({asset,alt},i)=>asset&&<React.Fragment key={i}>
        <StoryImage asset={asset} alt={alt} loading="lazy" onZoom={()=>{setZoom(asset);dialog.current.showModal();}}/>
        <div>{storyLabel(asset)}</div>
      </React.Fragment>)}</div>
      <div className="episode-line">
        <b>{index+1}단계 · {step.id}</b> {current?.cursor===step.id&&<strong>현재 위치</strong>}
        {step.op===storyOp.complete?<p>오프닝 종료 {step.nextScene&&"→ "+step.nextScene}</p>:<>
          {step.op===storyOp.show&&<p>삽화 · {getStoryPreviewTiming(step).label}</p>}
          {pages.map(({text},i)=><p key={i}>{!step.readingTurns?.length&&step.actor&&<b>{storySpeakerName(step.actor)}　</b>}{text||"대사 없음"}</p>)}
        </>}
        <button disabled={busy} onClick={event=>openScene("opening",step.id,true,event.currentTarget)}>이 단계부터 재생</button>
      </div>
    </div>)}
    <dialog ref={dialog} onClose={()=>setZoom("")}>
      <button onClick={()=>dialog.current.close()}>닫기</button>
      {zoom&&<StoryImage asset={zoom}/>}
    </dialog>
  </div>;
}
