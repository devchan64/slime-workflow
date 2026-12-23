import {storyLabel} from "./episode.mjs";
import React,{useLayoutEffect,useRef,useState} from "react";

export const ImageRevision=React.createContext({episode:0,images:{}});

export default function StoryImage(props){
  const {episode,images}=React.useContext(ImageRevision);
  if(!props.asset)return <p>삽화 제작 대기</p>;
  const revision=Math.max(episode??0,images[props.asset]??0);
  return <Picture key={revision} {...props} revision={revision}/>;
}

function Picture({asset,alt,onZoom,loading,revision}){
  const [failed,setFailed]=useState(null);
  const [retrying,setRetrying]=useState(null);
  const retryButton=useRef(null),picture=useRef(null),restore=useRef(false);
  useLayoutEffect(()=>{
    if(restore.current){
      restore.current=false;
      picture.current?.focus({preventScroll:true});
    }
  },[failed]);
  const error=failed===asset;
  const image=<img ref={onZoom?undefined:picture} tabIndex={onZoom?undefined:-1}
    loading={error?"eager":loading} alt={storyLabel(alt||asset)}
    src={"/management/assistant/story-image/"+encodeURIComponent(asset)+(revision?"?refresh="+revision:"")}
    onError={()=>{setFailed(asset);setRetrying(null);}}
    onLoad={()=>{
      if(!error)return;
      restore.current=document.activeElement===retryButton.current;
      setFailed(null);
      setRetrying(null);
    }}/>;
  if(error)return <div className="story-image-error">
    <p role="alert">{retrying===asset?"삽화를 다시 불러오는 중입니다.":"삽화를 불러오지 못했습니다. "+storyLabel(asset)+" · 콘텐츠 API와 등록 상태를 확인하세요."}</p>
    <button type="button" ref={retryButton} aria-disabled={retrying===asset}
      onClick={()=>{if(retrying!==asset)setRetrying(asset);}}>삽화 다시 시도 · {asset}</button>
    {retrying===asset&&<span hidden>{image}</span>}
  </div>;
  return onZoom?<button ref={picture} type="button" aria-label={asset+" 확대"} onClick={onZoom}>{image}</button>:image;
}
