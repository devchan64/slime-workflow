import React,{useEffect,useRef,useState} from "react";
import {videoFramePosition} from "./videoFramePosition.mjs";

export default function VideoFramePlayer({videoRef,src,poster,frames,fps,onError}) {
  const [time,setTime]=useState(0),callbackId=useRef(null),active=useRef(false);
  const position=videoFramePosition(time,frames,fps);
  function stop() {
    active.current=false;
    if(callbackId.current!==null && videoRef.current?.cancelVideoFrameCallback)videoRef.current.cancelVideoFrameCallback(callbackId.current);
    callbackId.current=null;
  }
  function start(event) {
    const video=event.currentTarget;
    if(active.current || !video.requestVideoFrameCallback)return;
    active.current=true;
    const tick=(_now,metadata)=>{
      if(!active.current)return;
      setTime(metadata.mediaTime);
      callbackId.current=video.requestVideoFrameCallback(tick);
    };
    callbackId.current=video.requestVideoFrameCallback(tick);
  }
  useEffect(()=>()=>stop(),[]);
  return <div className="video-frame-player">
    <video ref={videoRef} aria-label="생성 결과 영상" controls loop playsInline preload="metadata" src={src} poster={poster} style={{maxWidth:"100%"}} onLoadedMetadata={event=>setTime(event.currentTarget.currentTime)} onTimeUpdate={event=>setTime(event.currentTarget.currentTime)} onSeeked={event=>setTime(event.currentTarget.currentTime)} onPlay={start} onPause={stop} onEnded={stop} onError={onError}/>
    {position!==null && <p className="video-frame-position">현재 프레임 {position} / {frames-1} · {fps}fps · 0부터 시작 · 재생 위치 기준</p>}
  </div>;
}
