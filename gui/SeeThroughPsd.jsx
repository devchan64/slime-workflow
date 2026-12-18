import React, {useEffect, useMemo, useRef, useState} from "react";
import {currentMerge,mergeIndices,originalStack,moveLayer} from "./seeThroughMerge.mjs";
import SegmentedControl from "./SegmentedControl.jsx";
import GalleryIconButton from "./GalleryIconButton.jsx";
import SeeThroughPath,{ZoomCanvas} from "./SeeThroughPath.jsx";
import {decodeLayers,expandLayers,renderPng,toBase64} from "./seeThroughPng.mjs";
import {updateRestore} from "./seeThroughPath.mjs";
import SeeThroughBrush from "./SeeThroughBrush.jsx";
import GalleryCard,{GalleryLayout} from "./GalleryCard.jsx";
import CardGallery from "./CardGallery.jsx";
import "./seeThroughPsd.css";

const title="캐릭터 PSD";

async function loadPair(output,signal) {
  const [color,depth]=await Promise.all(["layers","depth"].map(async mode=>{
    const response=await fetch(output+mode+".json",{signal,cache:"no-store"});
    if(!response.ok)throw new Error();
    return response.json();
  }));
  const layers=decodeLayers(color,depth);
  const source=color.merge?.stack?.restores?.length ? await loadSource(output,signal) : null;
  return {...color,layers,source};
}

async function loadSource(output,signal){
  const response=await fetch(output+"original.rgba",{signal,cache:"no-store"});
  if(!response.ok)throw new Error();
  const rgba=new Uint8ClampedArray(await response.arrayBuffer());
  if(rgba.length!==1024*1024*4)throw new Error();
  return rgba;
}

function downloadPng(url,name){
  const link=window.document.createElement("a");
  link.href=url;
  link.download=name+".png";
  window.document.body.appendChild(link);
  link.click();
  link.remove();
}

function MergeCard({item,url,busy,title,active,changed,onRestore,onRemove}){
  return <div style={{gridColumn:"1 / -1"}}>
    <h4>저장 결과</h4>
    <p>{changed?"편집 내용이 변경되었습니다. 다시 저장하면 보정이 반영됩니다.":"다시 저장하면 이 결과가 교체됩니다."}</p>
    <GalleryLayout>
      <GalleryCard aria-label={item.label} preview={<>
        {url && <img width="110" src={url} alt=""/>}
        <span className="gallery-card-caption"><strong>{item.label}</strong><small>{item.description}</small></span>
      </>} action={<div className="choice-buttons">
        <button type="button" aria-pressed={active} onClick={onRestore}>조합 불러오기</button>
        <GalleryIconButton icon="open" label={title+" 저장 결과 새 창에서 열기"} disabled={!url}
          onClick={()=>window.open(url,"_blank","noopener,noreferrer")}/>
        <GalleryIconButton icon="download" label={title+" 저장 결과 PNG 저장"} disabled={!url}
          onClick={()=>downloadPng(url,title+"-"+item.id)}/>
        <button type="button" disabled={busy} onClick={onRemove}>제거</button>
      </div>}/>
    </GalleryLayout>
  </div>;
}

function LayerStack({document, output}) {
  const {width,height}=document;
  const [source,setSource]=useState(document.source);
  const [stack,setStack]=useState(()=>document.merge?.stack ?? document.stack ?? originalStack(document.layers));
  const layers=useMemo(()=>expandLayers(document,source,stack.restores),[document,source,stack.restores]);
  const [visible,setVisible]=useState(()=>document.merge?.scope==="selected" ? document.merge.visible : layers.map(()=>true));
  const [saved,setSaved]=useState(()=>document.merge ? {visible,stack} : null);
  const [followMove,setFollowMove]=useState(null);
  const actions=useRef(null);
  const [brush,setBrush]=useState(false);
  const [editing,setEditing]=useState(null);
  const patterns=stack.patterns??[];
  const restores=stack.restores??[];
  async function startRestore(index){
    if(!source){
      setBusy(true);
      try{setSource(await loadSource(output));}
      catch{setStatus("입력 원본을 읽지 못했습니다. 입력 파일을 확인하세요.");return;}
      finally{setBusy(false);}
    }
    setBrush(false);
    setEditing(index);
  }
  function changeRestore(index,patch){
    const next=updateRestore(stack,visible,index,patch);
    setVisible(next.visible);setStack(next.stack);setTarget(0);
    setEditing(null);
    setStatus("복원 레이어가 변경되었습니다. 저장하면 이력에 반영됩니다.");
  }
  const [target,setTarget]=useState(0);
  const [direction,setDirection]=useState("front");
  const [diameter,setDiameter]=useState(60);
  const serial=useRef(stack.strokes?.at(-1)?.serial ?? 0);
  const strokes=stack.strokes ?? [];
  const brushValue=direction==="erase" ? 0 : (target+1)*(direction==="front" ? 1 : -1);
  const canPaint=direction==="erase" || visible[target];
  const stackId = (stack.manual.length ? "manual-"+stack.order.join("-")+"-m"+stack.manual.join("-") : "depth")+(strokes.length ? "-brush-"+strokes.at(-1).serial : "");
  const selection = mergeIndices(visible,"selected");
  const [resultImage,setResultImage]=useState(null);
  const result=saved && resultImage?.snapshot===saved ? resultImage : null;
  const merged=currentMerge(result,visible,stack);
  const resultUrl=result?.url;
  const [busy,setBusy] = useState(false);
  const [status,setStatus] = useState("");
  const [preview,setPreview] = useState(null);
  const previewUrl = merged ? resultUrl : preview?.visible===visible && preview.stack===stack ? preview.url : null;
  const fullPng = useRef(null);
  async function renderLayers(indices,signal,order=stack) {
    await Promise.resolve();
    if(signal?.aborted)return;
    const items=order.restores===stack.restores?layers:expandLayers(document,source,order.restores);
    const full = indices.length===items.length;
    if(full && fullPng.current?.stack===order)return fullPng.current.bytes;
    const bytes=renderPng(width,height,items,indices,order);
    if(full)fullPng.current={stack:order,bytes};
    return bytes;
  }
  useEffect(()=>{
    if(!selection.length)return;
    const controller = new AbortController();
    let url;
    renderLayers(selection,controller.signal).then(bytes=>{
      if(!bytes || controller.signal.aborted)return;
      url=URL.createObjectURL(new Blob([bytes],{type:"image/png"}));
      setPreview({visible,stack,url});
    }).catch(()=>{
      if(!controller.signal.aborted)setPreview({visible,stack,url:null});
    });
    return ()=>{
      controller.abort();
      if(url)URL.revokeObjectURL(url);
    };
  },[visible,stack]);
  function savePreview() {
    downloadPng(previewUrl,merged ? title+"-"+merged.id : title+"-"+stackId+"-"+selection.map(i=>i+1).join("-"));
  }

  async function persistMerge(payload){
    const response=await fetch(output+"merge/"+document.attempt,{
      method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)
    });
    if(!response.ok || !(await response.json()).saved)throw new Error();
    window.dispatchEvent(new CustomEvent("see-through-merge",{detail:output}));
  }
  async function removeMerge(){
    setBusy(true);
    try{
      await persistMerge({remove:true});
      setSaved(null);
      setStatus("저장 결과를 제거했습니다.");
    }catch{
      setStatus("저장 결과를 제거하지 못했습니다.");
    }finally{setBusy(false);}
  }
  const layerLabel = i => (i+1)+" · "+(document.layers[i]?.name??("원본 복원 "+(i-document.layers.length+1)));
  useEffect(()=>{
    if(!saved)return;
    const controller=new AbortController();
    const indices=mergeIndices(saved.visible,"selected");
    let url;
    renderLayers(indices,controller.signal,saved.stack).then(bytes=>{
      if(!bytes || controller.signal.aborted)return;
      url=URL.createObjectURL(new Blob([bytes],{type:"image/png"}));
      setResultImage({...saved,snapshot:saved,url,indices,
        id:"saved-"+indices.map(i=>i+1).join("-"),
        label:indices.length+"개 레이어",
        description:saved.stack.order.filter(i=>saved.visible[i]).map(layerLabel).join(" / ")});
    }).catch(()=>{if(!controller.signal.aborted)setStatus("저장 결과를 표시하지 못했습니다.");});
    return ()=>{
      controller.abort();
      if(url)URL.revokeObjectURL(url);
    };
  },[saved]);
  async function saveSelection(){
    if(busy || editing!==null || !selection.length)return;
    setBusy(true);
    setStatus("저장 중입니다.");
    try{
      const bytes=await renderLayers(selection);
      await persistMerge({scope:"selected",visible,stack,png:toBase64(bytes)});
      setSaved({visible,stack});
      setStatus(selection.length+"개 레이어를 이력에 저장했습니다.");
    }catch{
      setStatus("저장하지 못했습니다. 다시 시도하세요.");
    }finally{setBusy(false);}
  }
  function move(index,delta){
    const next=moveLayer(stack,index,delta);
    setStack(next);
    setFollowMove({id:String(index),focus(){
      const group=actions.current;
      const button=group?.querySelector(delta<0 ? '[data-move="up"]' : '[data-move="down"]');
      (button?.disabled ? group.querySelector('[data-move]:not(:disabled)') : button)?.focus();
    }});
    setStatus(layerLabel(index)+" 레이어를 위에서 "+(next.order.indexOf(index)+1)+"번째로 옮겼습니다.");
  }
  function paint({points,radius,value}){
    const stroke={points,radius,value,serial:++serial.current};
    setStack(prev=>({...prev,strokes:[...(prev.strokes??[]),stroke]}));
    setStatus(value===0 ? "칠한 영역의 순서를 복원했습니다." :
      layerLabel(Math.abs(value)-1)+" 레이어를 칠한 곳에서만 "+(value>0?"맨 앞으로":"맨 뒤로")+" 옮겼습니다.");
  }
  function trimBrush(count){
    setStack({...stack,strokes:strokes.slice(0,count)});
    setStatus(count ? "마지막 획을 취소했습니다." : "영역 보정을 초기화했습니다.");
  }
  const cards = stack.order.map((index,pos)=>{
    const layer=layers[index];
    return {id:String(index), index,pos,label:layerLabel(index),
      description:"위에서 "+(pos+1)+"번째"+(stack.manual.includes(index)?" · 수동":"")+" · "+layer.width+" × "+layer.height,
      src:"data:image/png;base64,"+layer.png};
  });
  return <div className="see-psd">
    <div>
      <SegmentedControl label="편집 모드" value={editing!==null?"restore":brush?"order":"view"}
        options={[{value:"view",label:"보기",disabled:editing!==null},{value:"order",label:"순서 브러시",disabled:editing!==null},
          {value:"restore",label:"원본 복원",disabled:busy || restores.length>=16 || layers.length>=64}]}
        onChange={mode=>{if(mode==="restore")startRestore(restores.length);else setBrush(mode==="order");}}/>
      {editing!==null ? <SeeThroughPath width={width} height={height} source={source} stack={stack} layers={layers} visible={visible}
        index={editing} onCancel={()=>setEditing(null)} onApply={patch=>changeRestore(editing,patch)}/> : <>
      <ZoomCanvas width={width} height={height}>
        {previewUrl && <img src={previewUrl} alt={title+" 미리보기"}/>}
        {brush && canPaint && selection.length>0 && <SeeThroughBrush width={width} height={height}
          radius={diameter/2} value={brushValue} onStroke={paint}/>}
      </ZoomCanvas>
      <div className="choice-buttons">
        <GalleryIconButton icon="open" label={title+" 미리보기 새 탭에서 열기"} disabled={!previewUrl}
          onClick={()=>window.open(previewUrl,"_blank","noopener,noreferrer")}/>
        <GalleryIconButton icon="download" label={title+" 미리보기 PNG 저장"} disabled={!previewUrl}
          onClick={savePreview}/>

        {strokes.length>0 && <span>영역 보정 {strokes.length}획</span>}
      </div>
      {brush && <div className="see-brush-tools">
        <label>대상 레이어
          <select value={target} disabled={direction==="erase"} onChange={e=>setTarget(Number(e.target.value))}>
            {stack.order.map(i=><option key={i} value={i}>{layerLabel(i)}{visible[i]?"":" (숨김)"}</option>)}
          </select>
        </label>
        <SegmentedControl label="칠한 영역의 순서" value={direction} onChange={setDirection}
          options={[{value:"front",label:"맨 앞으로"},{value:"back",label:"맨 뒤로"},{value:"erase",label:"지우개"}]}/>
        <label>브러시 지름 {diameter}px
          <input type="range" min="2" max="200" value={diameter} onChange={e=>setDiameter(Number(e.target.value))}/>
        </label>
        <div className="choice-buttons">
          <button type="button" disabled={!strokes.length} onClick={()=>trimBrush(strokes.length-1)}>한 획 취소</button>
          <button type="button" disabled={!strokes.length} onClick={()=>trimBrush(0)}>영역 초기화</button>
        </div>
        <small>{!selection.length ? "레이어를 선택하세요." : !canPaint ? "숨긴 대상 레이어를 먼저 선택하세요." :
          "미리보기 위를 칠하고 놓으면 적용됩니다. 겹친 곳은 마지막 획이 우선하며 지우개는 기존 순서를 복원합니다. 저장을 누르면 이력을 다시 열어도 유지됩니다."}</small>
      </div>}
      {!merged && preview?.visible===visible && preview.stack===stack && !previewUrl && <p role="alert">미리보기 PNG를 만들지 못했습니다.</p>}
      {patterns.length>0 && <small>기존 패턴 보정 {patterns.length}개 유지 중</small>}
      </>}
    </div>
    <div>
      <p aria-live="polite">{width} × {height} · {layers.length}개 중 {selection.length}개 선택</p>
      <div className="choice-buttons">
        <button type="button" onClick={()=>setVisible(layers.map(()=>true))}>모든 레이어 선택</button>
        <button type="button" disabled={!selection.length} onClick={()=>setVisible(layers.map(()=>false))}>선택 해제</button>
        <button type="button" data-variant="primary" disabled={busy || editing!==null || !selection.length} onClick={saveSelection}>저장</button>
      </div>
      <small>{editing!==null ? "원본 복원을 적용하거나 취소한 뒤 저장하세요." : selection.length ? "선택한 레이어와 현재 순서, 브러시 보정을 이력에 저장합니다." : "저장하려면 레이어를 하나 이상 선택하세요."}</small>
      <p role="status">{status}</p>
      <p>원본 번호는 PSD 기준이며 복원 레이어는 그 뒤에 번호가 붙습니다. 화살표로 전체 목록에서 한 칸씩 옮기세요. 이동한 레이어가 보이는 영역은 위쪽 카드가 앞에 오고 나머지는 픽셀별 깊이를 따릅니다.</p>
      {(stack.manual.length>0 || strokes.length>0) && <div className="choice-buttons">
        <button type="button" onClick={()=>{setStack({...originalStack(layers),patterns,restores});setStatus("원래 순서와 자동 깊이를 복원했습니다.");}}>원래 순서 복원</button>
      </div>}
      <CardGallery label={title+" 레이어"} items={cards} followMove={followMove} imageUrl={item=>item.src}
        placeholder="레이어 번호 또는 이름" pageSize={8} pageSizeOptions={[8,16,32]}
        matches={(item,query)=>/^\d+$/.test(query.trim()) ? item.index+1===Number(query) : item.label.toLowerCase().includes(query.trim().toLowerCase())}
        renderAction={({index,label,pos})=><div className="choice-buttons" ref={followMove?.id===String(index) ? actions : null}>
          <label><input type="checkbox" checked={visible[index]} aria-label={label+" 선택"}
            onChange={()=>setVisible(prev=>prev.map((v,j)=>j===index ? !v : v))}/> 선택</label>
          <GalleryIconButton icon="up" data-move="up" label={label+" 위로 이동"+(pos===0?" · 이미 최상단입니다":"")}
            disabled={pos===0} onClick={()=>move(index,-1)}/>
          <GalleryIconButton icon="down" data-move="down" label={label+" 아래로 이동"+(pos===layers.length-1?" · 이미 최하단입니다":"")}
            disabled={pos===layers.length-1} onClick={()=>move(index,1)}/>
          {layers[index].restored && <>
            <button type="button" disabled={busy || editing!==null} onClick={()=>startRestore(index-document.layers.length)}>패스 편집</button>
            <button type="button" disabled={busy || editing!==null} onClick={()=>changeRestore(index-document.layers.length,null)}>복원 삭제</button>
          </>}
          <button type="button" aria-label={label+"만 보기"}
            onClick={()=>setVisible(layers.map((_,j)=>j===index))}>단독 보기</button>
        </div>}/>
    </div>
    {result && editing===null && <MergeCard item={result} url={resultUrl} busy={busy} title={title}
      changed={result.stack!==stack}
      active={result.stack===stack && result.indices.length===selection.length && result.indices.every(i=>visible[i])}
      onRestore={()=>{setStack(result.stack);setVisible(result.visible);setTarget(0);setStatus("저장한 조합을 불러왔습니다.");}}
      onRemove={removeMerge}/>}
  </div>;
}

function DocumentPreview({output}) {
  const [data,setData]=useState(null);
  const [error,setError]=useState(false);
  const [revision,retry]=useState(0);
  useEffect(()=>{
    const controller=new AbortController();
    loadPair(output,controller.signal).then(value=>{
      if(!controller.signal.aborted)setData(value);
    }).catch(()=>{if(!controller.signal.aborted)setError(true);});
    return ()=>controller.abort();
  },[output,revision]);
  if(error)return <p role="alert">캐릭터와 깊이 PSD를 함께 읽을 수 없습니다. 두 파일과 레이어 구성을 확인하세요. <button type="button" onClick={()=>{setError(false);retry(n=>n+1);}}>다시 시도</button></p>;
  return data ? <LayerStack output={output} document={data}/> : <p role="status">캐릭터와 깊이 PSD를 읽는 중입니다.</p>;
}

export default function SeeThroughPsd({output}) {
  const [background,setBackground]=useState("checker");
  const [custom,setCustom]=useState("#808080");
  const color=background==="checker" ? undefined : background==="custom" ? custom : background;
  return <section aria-label="PSD 미리보기" style={{"--see-preview-bg":color}}>
    <div className="see-background">
      <SegmentedControl label="미리보기 배경" value={background} onChange={setBackground}
        options={[
          {value:"checker",label:"체크무늬"},
          {value:"#ffffff",label:"흰색"},
          {value:"custom",label:custom==="#808080" ? "회색" : "사용자색"},
          {value:"#000000",label:"검은색"}
        ]}/>
      <label>직접 선택 <input type="color" value={custom}
        onChange={event=>{setCustom(event.target.value);setBackground("custom");}}/></label>
      {custom!=="#808080" && <button type="button" onClick={()=>{setCustom("#808080");setBackground("custom");}}>회색 복원</button>}
    </div>
    <DocumentPreview key={output} output={output}/>
  </section>;
}
