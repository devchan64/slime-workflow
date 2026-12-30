import React,{useEffect,useMemo,useRef,useState} from 'react';
import {managementServiceIds as services,managementCommandIds as commands} from './managementIds.mjs';
import {managementCommand} from './managementCommand.js';
import {chains,projectMotion} from './animationGptMotion.mjs';
import VideoFramePlayer from './VideoFramePlayer.jsx';

function Skeleton({data,initialYaw}){
  const [yaw,rotate]=useState(initialYaw),[index,seek]=useState(0),[playing,play]=useState(false);
  const frames=useMemo(()=>projectMotion(data.joints,yaw),[data,yaw]);
  const cursor=useRef(0);
  useEffect(()=>{
    if(!playing)return;
    const start=performance.now(),first=cursor.current;
    let animation;
    function tick(now){
      const next=first+Math.floor((now-start)*data.fps/1000);
      cursor.current=Math.min(next,frames.length-1);
      seek(cursor.current);
      if(next>=frames.length-1)play(false);
      else animation=requestAnimationFrame(tick);
    }
    animation=requestAnimationFrame(tick);
    return ()=>cancelAnimationFrame(animation);
  },[playing,frames.length,data.fps]);
  function move(value){play(false);cursor.current=value;seek(value);}
  const joints=frames[index];
  return <section aria-label="관절 모션 검수">
    <svg role="img" aria-label="22관절 모션" viewBox="0 0 832 480" style={{width:'100%',maxHeight:'52vh',background:'#18222e',borderRadius:8}}>
      <path d="M30 427 H802" stroke="#526275"/>
      {chains.map(([color,ids])=><polyline key={ids.join('-')} points={ids.map(id=>joints[id].join(',')).join(' ')}
          stroke={color} fill="none" strokeWidth="7" strokeLinecap="round" strokeLinejoin="round"/>)}
      {joints.map(([x,y],id)=><circle key={id} cx={x} cy={y} r={id===15?15:4} fill="#f2f7ff" stroke="#192532"/>)}
    </svg>
    <p>청록은 왼쪽 팔다리, 주황은 오른쪽 팔다리입니다. 회전은 미리보기에만 적용됩니다.</p>
    <div className="ag-actions">
      <button type="button" onClick={()=>{if(index===frames.length-1)move(0);play(!playing);}}>{playing?'일시정지':'재생'}</button>
      <button type="button" onClick={()=>move(Math.max(0,index-1))}>이전 프레임</button>
      <button type="button" onClick={()=>move(Math.min(frames.length-1,index+1))}>다음 프레임</button>
      <label>프레임 {index+1}/{frames.length} <input type="range" min="0" max={frames.length-1} value={index} onChange={e=>move(Number(e.target.value))}/></label>
      <label>시점 {yaw}° <input type="range" min="-180" max="180" value={yaw} onChange={e=>rotate(Number(e.target.value))}/></label>
    </div>
  </section>;
}

export default function AnimationGptPreview({job}){
  const [data,setData]=useState(null),[error,setError]=useState('');
  const video=useRef(null);
  useEffect(()=>{
    const controller=new AbortController();
    managementCommand(services.animationGpt,commands.motionPreview,{id:job.id},{signal:controller.signal})
      .then(result=>{if(!controller.signal.aborted)setData(result);})
      .catch(problem=>{if(!controller.signal.aborted)setError(problem.message);});
    return ()=>controller.abort();
  },[job.id]);
  return <>
    {error && <p role="alert">{error}</p>}
    {!data && !error && <p role="status">관절을 불러오는 중…</p>}
    {data && <Skeleton data={data} initialYaw={job.request.yaw_degrees}/>}
    {data?.video && <details><summary>BODY18 영상 · 832×480 · 16fps</summary>
      <VideoFramePlayer videoRef={video} frames={Math.floor((job.frames-1)*16/job.fps)+1} fps={16}
        src={'data:video/mp4;base64,'+data.video} onError={()=>setError('포즈 영상 재생 실패 · ZIP에서 확인하세요.')}/>
    </details>}
    {job.pose_error && <p>관절 데이터만 저장했습니다. {job.pose_error}</p>}
  </>;
}
