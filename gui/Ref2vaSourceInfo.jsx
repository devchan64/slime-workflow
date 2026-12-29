import React,{useEffect,useState} from 'react';
import {readVideoInfo} from './ref2vaVideoInfo.mjs';

export default function Ref2vaSourceInfo({file}){
  const [result,setResult]=useState(null);
  useEffect(()=>{
    if(!file)return;
    let active=true;
    file.arrayBuffer().then(readVideoInfo).catch(()=>null).then(info=>{
      if(active)setResult({file,info});
    });
    return ()=>{active=false;};
  },[file]);
  if(!file)return null;
  const info=result?.info;
  return <p role="status">{result?.file!==file?'원본 규격 확인 중…':info?
    <><strong>원본 {info.width}×{info.height}</strong> · 평균 {info.fps}fps · {info.frames}프레임 · {info.seconds}초</>:
    '원본 규격을 읽을 수 없습니다. 접수 시 서버에서 확인합니다.'}</p>;
}
