import React,{useEffect,useLayoutEffect,useRef,useState,useMemo} from "react";
import SegmentedControl from "./SegmentedControl.jsx";
import {zoomOffset,dragPoint,stepDraft,insertPoint,restoreLayer,updateRestore} from "./seeThroughPath.mjs";
import {composePixels} from "./seeThroughMerge.mjs";

const clamp=(n,lo,hi)=>Math.max(lo,Math.min(n,hi));
export function ZoomCanvas({width,height,children}){
  const [zoom,setZoom]=useState(1),[pan,setPan]=useState(false);
  const box=useRef(null),space=useRef(false),drag=useRef(null);
  useEffect(()=>{
    const release=e=>{if(e.type==="blur" || e.code==="Space")space.current=false;};
    window.addEventListener("keyup",release);
    window.addEventListener("blur",release);
    const wheel=e=>{
      if(e.ctrlKey || e.metaKey)return;
      e.preventDefault();
      const r=box.current.getBoundingClientRect();
      scale(zoom*(e.deltaY<0?1.25:.8),e.clientX-r.left,e.clientY-r.top);
    };
    const el=box.current;
    el.addEventListener("wheel",wheel,{passive:false});
    return ()=>{
      window.removeEventListener("keyup",release);window.removeEventListener("blur",release);
      el.removeEventListener("wheel",wheel);
    };
  },[zoom]);
  function scale(value,x,y){
    const el=box.current;
    x??=el.clientWidth/2;y??=el.clientHeight/2;
    const next=clamp(value,1,16),ratio=next/zoom;
    const left=zoomOffset(el.scrollLeft,x,ratio),top=zoomOffset(el.scrollTop,y,ratio);
    setZoom(next);
    if(next===1)setPan(false);
    requestAnimationFrame(()=>el.scrollTo(left,top));
  }
  return <>
    <div className="choice-buttons">
      <button type="button" aria-label="축소" disabled={zoom<=1} onClick={()=>scale(zoom/2)}>−</button>
      <span>{Math.round(100*zoom)}%</span>
      <button type="button" aria-label="확대" disabled={zoom>=16} onClick={()=>scale(zoom*2)}>＋</button>
      <button type="button" disabled={zoom===1} onClick={()=>scale(1)}>화면 맞춤</button>
      <button type="button" disabled={zoom===1} aria-pressed={pan} onClick={()=>setPan(!pan)}>화면 이동</button>
    </div>
    <div className="see-viewport" style={{aspectRatio:width+"/"+height}} ref={box} tabIndex={0}
      aria-label="확대 화면 · 스페이스바를 누르고 드래그하여 이동"
      onKeyDown={e=>{if(e.code==="Space"){e.preventDefault();space.current=true;}}}
      onPointerDownCapture={e=>{
        const el=e.currentTarget;el.focus({preventScroll:true});
        if(!pan && !space.current && e.button!==1)return;
        e.stopPropagation();el.setPointerCapture(e.pointerId);
        drag.current=[e.clientX+el.scrollLeft,e.clientY+el.scrollTop];
      }}
      onPointerMove={e=>{if(drag.current && e.currentTarget.hasPointerCapture(e.pointerId))
        e.currentTarget.scrollTo(drag.current[0]-e.clientX,drag.current[1]-e.clientY);}}
      onLostPointerCapture={()=>{drag.current=null;}}>
      <div className="see-psd-canvas" style={{width:zoom*100+"%",aspectRatio:width+"/"+height,"--zoom":zoom}}>
        {children}
      </div>
    </div>
  </>;
}

function Pixels({data,width,height,opacity=1}){
  const ref=useRef(null);
  useLayoutEffect(()=>{
    ref.current.getContext("2d").putImageData(new ImageData(data,width,height),0,0);
  },[data,width,height]);
  return <canvas ref={ref} width={width} height={height} style={{opacity,pointerEvents:"none"}}/>;
}

const segment=(a,b)=>"M"+a[0]+" "+a[1]+" C"+a.slice(4).join(" ")+" "+b.slice(2,4).join(" ")+" "+b.slice(0,2).join(" ");
const blank=()=>({paths:[],dx:0,dy:0,feather:1,white:false});
export default function SeeThroughPath({width,height,source,layers,stack,visible,index,onApply,onCancel}){
  const original=stack.restores?.[index];
  const [draft,setDraft]=useState(()=>original??blank());
  const [view,setView]=useState("source"),[opacity,setOpacity]=useState(50);
  const [mode,setMode]=useState(original?"edit":"pen");
  const [selected,select]=useState(null);
  const undo=useRef([]),redo=useRef([]),drag=useRef(null);
  const {paths,dx,dy}=draft;
  const open=paths.at(-1)?.open;
  function record(next){
    undo.current=[...undo.current.slice(-79),draft];redo.current=[];
    setDraft(next);
  }
  function step(from,to){
    if(drag.current)return;
    const state=stepDraft(from.current,to.current,draft);
    if(!state)return;
    select(null);setMode(state.mode);setDraft(state.next);
  }
  function changePath(p,points){
    return {...draft,paths:paths.map((path,i)=>i===p?{...path,points}:path)};
  }
  function close(){
    if(!open || paths.at(-1).points.length<3)return;
    const {points,subtract}=paths.at(-1);
    record({...draft,paths:[...paths.slice(0,-1),{points,subtract}]});
    select(null);setMode("edit");
  }
  function remove(p,i){
    if((paths[p].points.length<=3 && !paths[p].open) || paths[p].points.length===1){
      record({...draft,paths:paths.filter((_,j)=>j!==p)});
    }else record(changePath(p,paths[p].points.filter((_,j)=>i!==j)));
    select(null);
  }
  const offX=view==="source"?0:dx,offY=view==="source"?0:dy;
  function point(e){
    const r=e.currentTarget.getBoundingClientRect();
    return [(e.clientX-r.left)*width/r.width-offX,(e.clientY-r.top)*height/r.height-offY];
  }
  function down(e){
    if(e.button!==0 || drag.current)return;
    const [x,y]=point(e).map(v=>clamp(v,0,1024));
    let {p,i,part}=e.target.dataset;
    p=Number(p);i=Number(i);
    if(part==="node" && open && p===paths.length-1 && i===0 && mode==="pen")return close();
    if(part==="node" && mode==="delete")return remove(p,i);
    if(part==="edge" && mode==="insert"){
      if(paths[p].points.length>=256)return;
      record(changePath(p,insertPoint(paths[p].points,i,x,y)));select([p,i+1]);return;
    }
    let start=draft;
    if(part==="node" && e.altKey)part="out";
    if(!["node","in","out"].includes(part)){
      if(mode!=="pen")return;
      const path=open?paths.at(-1):{points:[],subtract:false,open:true};
      if(path.points.length>=256 || (!open && paths.length>=32))return;
      i=path.points.length;part="new";
      const next={...path,points:[...path.points,[x,y,x,y,x,y]]};
      start={...draft,paths:[...(open?paths.slice(0,-1):paths),next]};
      p=start.paths.length-1;
      setDraft(start);
    }
    select([p,i]);
    e.currentTarget.setPointerCapture(e.pointerId);
    drag.current={p,i,part,x,y,start,before:draft,id:e.pointerId};
  }
  function move(e){
    const d=drag.current;if(!d || d.id!==e.pointerId)return;
    const [x,y]=point(e),{p,i,start}=d;
    const nodes=start.paths[p].points.slice();
    nodes[i]=dragPoint(nodes[i],d,x,y,width,height,e.altKey);
    d.moved=true;
    setDraft({...start,paths:start.paths.map((path,k)=>k===p?{...path,points:nodes}:path)});
  }
  function end(e,cancel){
    const d=drag.current;if(!d || d.id!==e.pointerId)return;
    drag.current=null;
    if(cancel){setDraft(d.before);select(null);return;}
    if(d.moved || d.before!==d.start){undo.current=[...undo.current.slice(-79),d.before];redo.current=[];}
    select([d.p,d.i]);
  }
  const count=list=>list.reduce((n,path)=>n+path.points.length,0);
  const tooMany=count(paths)+(stack.restores??[]).reduce((n,r,i)=>n+(i===index?0:count(r.paths)),0)>1024;
  const valid=!tooMany && !open && paths.some(p=>!p.subtract);
  const patchLayer=useMemo(()=>valid && view!=="source"?restoreLayer(source,width,height,draft,index):null,[valid,source,width,height,draft,index,view]);
  const canApply=valid && (view==="source" || patchLayer);
  const [empty,setEmpty]=useState(false);
  function apply(){
    if(!patchLayer && !restoreLayer(source,width,height,draft,index)){
      setEmpty(true);return;
    }
    onApply(draft);
  }
  useEffect(()=>setEmpty(false),[draft]);
  const preview=useMemo(()=>{
    if(view==="source")return null;
    const items=layers.slice();
    let state={stack,visible};
    if(patchLayer){
      items[stack.order.length-(stack.restores?.length??0)+index]=patchLayer;
      state=updateRestore(stack,visible,index,draft);
    }
    return composePixels(width,height,items,state.visible.flatMap((v,i)=>v?[i]:[]),false,state.stack);
  },[view,patchLayer,layers,stack,visible,width,height,index,draft]);
  const active=selected?.[0]??paths.length-1;
  function keys(e){
    if(e.target.tagName==="INPUT")return;
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="z"){
      e.preventDefault();if(e.shiftKey)step(redo,undo);else step(undo,redo);
    }
    if(e.key==="Delete" && selected)remove(...selected);
  }
  return <div className="see-brush-tools" onKeyDown={keys}>
    <SegmentedControl label="표시" value={view} onChange={setView} options={[
      {value:"source",label:"입력 원본"},{value:"overlay",label:"겹쳐 보기"},{value:"result",label:"합성 결과"}]}/>
    {view==="overlay" && <label>원본 투명도 {opacity}%<input type="range" value={opacity} onChange={e=>setOpacity(+e.target.value)}/></label>}
    {view!=="result" && <SegmentedControl label="패스 도구" value={mode} onChange={setMode} options={[
      {value:"pen",label:"펜"},{value:"edit",label:"점 편집"},{value:"insert",label:"점 추가"},{value:"delete",label:"점 삭제"}]}/>}
    <small>{view==="result"?"입력 원본이나 겹쳐 보기에서 패스를 수정하세요.":"클릭은 직선, 드래그는 곡선입니다. 시작점으로 닫고, 펜을 다시 선택해 영역을 추가하세요. Alt로 핸들 한쪽만 조절합니다."}</small>
    <ZoomCanvas width={width} height={height}>
      {preview && <Pixels data={preview} width={width} height={height}/>}
      {view!=="result" && <Pixels data={source} width={width} height={height} opacity={view==="source"?1:opacity/100}/>}
      {view!=="result" && <svg className="see-path" viewBox={'0 0 '+width+' '+height} aria-label="복원 영역 패스"
        onPointerDown={down} onPointerMove={move} onPointerUp={e=>end(e,false)}
        onPointerCancel={e=>end(e,true)} onLostPointerCapture={e=>end(e,true)}>
        <g transform={'translate('+offX+' '+offY+')'}>
          {paths.map((path,p)=><g key={p} stroke={path.subtract?"#ff8068":"#21e4df"}>
            {!path.open && <path pointerEvents="none" fill={path.subtract?"#ff8068":"#21e4df"} fillOpacity=".16"
              fillRule="evenodd" stroke="none" d={path.points.map((a,i)=>{
                const b=path.points[(i+1)%path.points.length];
                const line=segment(a,b);
                return i?line.slice(line.indexOf("C")):line;
              }).join(" ")+" Z"}/>}
            {path.points.map((a,i)=>{
              const b=path.points[(i+1)%path.points.length];
              if(path.open && i===path.points.length-1)return null;
              return <g key={i} fill="none">
                <path d={segment(a,b)} strokeWidth="2" vectorEffect="non-scaling-stroke"/>
                <path d={segment(a,b)} stroke="transparent" strokeWidth="14" vectorEffect="non-scaling-stroke" data-p={p} data-i={i} data-part="edge"/>
              </g>;
            })}
            {path.points.map((a,i)=><circle key={i} data-p={p} data-i={i} data-part="node" cx={a[0]} cy={a[1]}
              fill={selected?.[0]===p&&selected[1]===i?"#fff":"#092735"} className={i===0?"start":""}/>)}
          </g>)}
          {selected && paths[selected[0]]?.points[selected[1]] && [2,4].map(j=>{
            const [p,i]=selected,a=paths[p].points[i];
            if(a[j]===a[0] && a[j+1]===a[1])return null;
            return <g key={j} stroke="#ffd17d"><line x1={a[0]} y1={a[1]} x2={a[j]} y2={a[j+1]} vectorEffect="non-scaling-stroke"/>
              <circle data-p={p} data-i={i} data-part={j===2?"in":"out"} cx={a[j]} cy={a[j+1]} fill="#563618"/></g>;
          })}
        </g>
      </svg>}
    </ZoomCanvas>
    <div className="choice-buttons">
      <button type="button" disabled={!open || paths.at(-1).points.length<3} onClick={close}>패스 닫기</button>
      <button type="button" disabled={active<0} onClick={()=>record({...draft,paths:paths.map((p,i)=>i===active?{...p,subtract:!p.subtract}:p)})}>
        {paths[active]?.subtract?"영역 포함":"영역 제외"}</button>
      <button type="button" disabled={active<0} onClick={()=>{record({...draft,paths:paths.filter((_,i)=>i!==active)});select(null);}}>패스 제거</button>
      <button type="button" disabled={!undo.current.length} onClick={()=>step(undo,redo)}>실행 취소</button>
      <button type="button" disabled={!redo.current.length} onClick={()=>step(redo,undo)}>다시 실행</button>
    </div>
    <small role="status">{paths.length}개 패스 · {tooMany?"제어점은 전체 1024개까지 가능합니다.":open?"열린 패스를 닫으세요.":empty || (valid && view!=="source" && !patchLayer)?"원본 픽셀이 없는 영역입니다.":valid?"합성 결과에서 경계를 확인하세요.":"복원할 영역을 그리세요."}</small>
    <label>경계 부드러움 {draft.feather}px<input type="range" min="0" max="32" value={draft.feather} onChange={e=>record({...draft,feather:+e.target.value})}/></label>
    <div className="choice-buttons">
      {["dx","dy"].map(k=><label key={k}>{k==="dx"?"가로":"세로"} 이동
        <input type="number" min="-1024" max="1024" value={draft[k]} onChange={e=>record({...draft,[k]:clamp(Math.round(+e.target.value),-1024,1024)})}/></label>)}
      <label><input type="checkbox" checked={draft.white} onChange={e=>record({...draft,white:e.target.checked})}/>흰색 경계 보정</label>
    </div>
    <div className="choice-buttons">
      <button type="button" onClick={onCancel}>취소</button>
      <button type="button" data-variant="primary" disabled={!canApply || empty} onClick={apply}>{original?"복원 변경 적용":"레이어 추가"}</button>
    </div>
  </div>;
}
