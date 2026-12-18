import React,{useLayoutEffect,useRef,useState,useMemo} from "react";
import SegmentedControl from "./SegmentedControl.jsx";
import SeeThroughBrush from "./SeeThroughBrush.jsx";
import {composePixels,patternMask,patternOffset} from "./seeThroughMerge.mjs";

export default function SeeThroughPattern({width,height,layers,visible,stack,index,onApply,onCancel}){
  const patterns=stack.patterns??[];
  const first=Math.max(0,visible.indexOf(true));
  const [patch,setPatch]=useState(()=>patterns[index]??{source:first,target:first,size:16,feather:4,pick:null,strokes:[]});
  const {source,target,size,feather,pick,strokes}=patch;
  const [tool,setTool]=useState(pick?"add":"pick");
  const [zoom,setZoom]=useState(1);
  const [diameter,setDiameter]=useState(20);
  const [overlay,setOverlay]=useState(true);
  const [error,setError]=useState("");
  const canvas=useRef(null),swatch=useRef(null),viewport=useRef(null);
  const origin=layers[source];
  const update=changes=>setPatch(prev=>({...prev,...changes}));
  const mask=useMemo(()=>patternMask(width,height,patch),[width,height,patch]);
  const picking=tool==="pick" || !pick;
  const valid=pick && visible[target] && mask?.some(Boolean);
  useLayoutEffect(()=>{
    const ctx=canvas.current.getContext("2d");
    ctx.clearRect(0,0,width,height);
    if(picking){
      ctx.putImageData(new ImageData(origin.rgba,origin.width,origin.height),origin.x,origin.y);
    }else{
      const next=patterns.slice();
      next[index]=patch;
      const pixels=composePixels(width,height,layers,visible.flatMap((v,i)=>v?[i]:[]),false,{...stack,patterns:next});
      ctx.putImageData(new ImageData(pixels,width,height),0,0);
      if(overlay && mask){
        const tint=ctx.createImageData(width,height);
        for(let i=0;i<mask.length;i++)if(mask[i]){
          tint.data[i*4+1]=190;tint.data[i*4+2]=255;tint.data[i*4+3]=105;
        }
        const sheet=window.document.createElement("canvas");
        sheet.width=width;sheet.height=height;
        sheet.getContext("2d").putImageData(tint,0,0);
        ctx.drawImage(sheet,0,0);
      }
    }
    if(pick){
      const preview=swatch.current.getContext("2d");
      preview.clearRect(0,0,size,size);
      preview.putImageData(new ImageData(origin.rgba,origin.width,origin.height),
        origin.x-pick[0]+Math.floor(size/2),origin.y-pick[1]+Math.floor(size/2));
    }
  },[patch,stack,visible,picking,overlay,width,height,index,layers,mask]);
  function stroke({points,radius,value}){
    if(picking){
      const point=points[0].map(Math.floor);
      const k=patternOffset(origin,...point);
      if(k<0 || !origin.rgba[k+3])return setError("원본 레이어에서 색이 있는 곳을 선택하세요.");
      update({pick:point});
      setError("");setTool("add");
    }else{
      if(!value && !strokes.length)return;
      update({strokes:[...strokes,{points,radius,value,serial:strokes.length+1}]});
    }
  }
  function scale(next){
    const el=viewport.current;
    const x=(el.scrollLeft+el.clientWidth/2)*next/zoom;
    const y=(el.scrollTop+el.clientHeight/2)*next/zoom;
    setZoom(next);
    requestAnimationFrame(()=>el.scrollTo(x-el.clientWidth/2,y-el.clientHeight/2));
  }
  const options=stack.order.map(i=><option key={i} value={i}>{i+1} · {layers[i].name}{visible[i]?"":" (숨김)"}</option>);
  return <div className="see-brush-tools">
    <div className="choice-buttons">
      <label>원본<select value={source} onChange={e=>{update({source:+e.target.value,pick:null});setTool("pick");setError("");}}>{options}</select></label>
      <label>보정 대상<select value={target} onChange={e=>update({target:+e.target.value})}>{options}</select></label>
      {pick && <canvas ref={swatch} width={size} height={size} style={{width:44,height:44,imageRendering:"pixelated"}} aria-label="채취한 패턴"/>}
    </div>
    <div className="choice-buttons">
      <SegmentedControl label="패턴 도구" value={tool} onChange={v=>{setTool(v);setError("");}} options={[
        {value:"pick",label:"피킹"},{value:"add",label:"추가",disabled:!pick},
        {value:"erase",label:"지우개",disabled:!pick},{value:"pan",label:"이동"}]}/>
      <button type="button" disabled={zoom===1} onClick={()=>scale(zoom/2)} aria-label="축소">−</button>
      <span>{zoom}×</span>
      <button type="button" disabled={zoom===8} onClick={()=>scale(zoom*2)} aria-label="확대">＋</button>
    </div>
    <small role="status">{error || (tool==="pan"?"드래그하여 이동하세요.":picking?"원본만 표시 중입니다. 무늬 중심을 클릭하세요.":!visible[target]?"보정 대상 레이어를 표시하세요.":"마스크 안에만 채웁니다. 마스크 표시를 끄면 결과를 확인할 수 있습니다.")}</small>
    <div ref={viewport} style={{overflow:"auto",width:"100%",minHeight:0,alignSelf:"start",aspectRatio:width+"/"+height,minWidth:0}}>
      <div className="see-psd-canvas" style={{width:zoom*100+"%",aspectRatio:width+"/"+height}}>
        <canvas ref={canvas} width={width} height={height} aria-label="패턴 보정 미리보기"
          style={{opacity:1,cursor:tool==="pan"?"grab":"crosshair"}}
          onPointerDown={e=>{if(tool==="pan")e.currentTarget.setPointerCapture(e.pointerId);}}
          onPointerMove={e=>{if(e.currentTarget.hasPointerCapture(e.pointerId))viewport.current.scrollBy(-e.movementX,-e.movementY);}}/>
        {tool!=="pan" && (picking || visible[target]) && <SeeThroughBrush key={tool} width={width} height={height}
          label={picking?"패턴 채취":"패턴 마스크"} radius={(picking?size:diameter)/2} value={tool==="erase"?0:1} onStroke={stroke}/>}
      </div>
    </div>
    <label><input type="checkbox" checked={overlay} onChange={e=>setOverlay(e.target.checked)}/> 마스크 표시</label>
    <label>패턴 한 변 {size}px<input type="range" min="2" max="128" value={size} onChange={e=>update({size:+e.target.value})}/></label>
    <label>브러시 지름 {diameter}px<input type="range" min="2" max="200" value={diameter} onChange={e=>setDiameter(+e.target.value)}/></label>
    <label>경계 부드러움 {feather}px<input type="range" min="0" max="32" value={feather} onChange={e=>update({feather:+e.target.value})}/></label>
    <div className="choice-buttons">
      <button type="button" disabled={!strokes.length} onClick={()=>update({strokes:strokes.slice(0,-1)})}>한 획 취소</button>
      <button type="button" disabled={!strokes.length} onClick={()=>update({strokes:[]})}>마스크 초기화</button>
      <button type="button" onClick={onCancel}>취소</button>
      <button type="button" data-variant="primary" disabled={!valid || picking} onClick={()=>onApply(patch)}>보정 적용</button>
    </div>
  </div>;
}
