import React, {useEffect, useRef, useState} from "react";
import {mergeIndices,pairLayers,composePixels,originalStack,moveLayer} from "./seeThroughMerge.mjs";
import SegmentedControl from "./SegmentedControl.jsx";
import GalleryIconButton from "./GalleryIconButton.jsx";
import SeeThroughBrush from "./SeeThroughBrush.jsx";
import GalleryCard,{GalleryLayout} from "./GalleryCard.jsx";
import CardGallery from "./CardGallery.jsx";
import "./seeThroughPsd.css";

const names = {layers:"캐릭터 PSD", depth:"깊이 PSD"};

async function decodePixels(png,width,height) {
  const image=new Image();
  image.src="data:image/png;base64,"+png;
  await image.decode();
  if(image.naturalWidth!==width || image.naturalHeight!==height)throw new Error("레이어 크기 불일치");
  const canvas=document.createElement("canvas");
  canvas.width=width;
  canvas.height=height;
  const ctx=canvas.getContext("2d");
  ctx.drawImage(image,0,0);
  return ctx.getImageData(0,0,width,height).data;
}

async function loadPair(output,signal) {
  const [color,depth]=await Promise.all(["layers","depth"].map(async mode=>{
    const response=await fetch(output+mode+".json",{signal,cache:"no-store"});
    if(!response.ok)throw new Error();
    return response.json();
  }));
  const layers=await Promise.all(pairLayers(color,depth).map(async layer=>{
    const {width,height,png,depthPng}=layer;
    const [rgba,z]=await Promise.all([decodePixels(png,width,height),decodePixels(depthPng,width,height)]);
    return {...layer,rgba,depth:z};
  }));
  return {...color,layers};
}

function downloadPng(url,name){
  const link=window.document.createElement("a");
  link.href=url;
  link.download=name+".png";
  window.document.body.appendChild(link);
  link.click();
  link.remove();
}

function MergeCard({item,title,active,changed,onRestore,onRemove}){
  const [url,setUrl]=useState(null);
  useEffect(()=>{
    const src=URL.createObjectURL(item.blob);
    setUrl(src);
    return ()=>URL.revokeObjectURL(src);
  },[item]);
  return <div style={{gridColumn:"1 / -1"}}>
    <h4>병합 결과</h4>
    <p>{changed?"순서가 변경되었습니다. 다시 병합하면 보정이 반영됩니다.":"다시 병합하면 이 결과가 교체됩니다."}</p>
    <GalleryLayout>
      <GalleryCard aria-label={item.label} preview={<>
        {url && <img width="110" src={url} alt=""/>}
        <span className="gallery-card-caption"><strong>{item.label}</strong><small>{item.description}</small></span>
      </>} action={<div className="choice-buttons">
        <button type="button" aria-pressed={active} onClick={onRestore}>조합 불러오기</button>
        <GalleryIconButton icon="open" label={title+" 병합 결과 새 창에서 열기"} disabled={!url}
          onClick={()=>window.open(url,"_blank","noopener,noreferrer")}/>
        <GalleryIconButton icon="download" label={title+" 병합 결과 PNG 저장"} disabled={!url}
          onClick={()=>downloadPng(url,title+"-"+item.id)}/>
        <button type="button" onClick={onRemove}>제거</button>
      </div>}/>
    </GalleryLayout>
  </div>;
}

function LayerStack({document, title, depthView, output}) {
  const {layers, width, height} = document;
  const [visible, setVisible] = useState(()=>layers.map(()=>true));
  const [stack,setStack] = useState(()=>document.stack ?? originalStack(layers));
  const [saved,setSaved]=useState(stack);
  const [saving,setSaving]=useState(false);
  const [saveError,setSaveError]=useState("");
  const [followMove,setFollowMove]=useState(null);
  const actions=useRef(null);
  const [brush,setBrush]=useState(false);
  const [target,setTarget]=useState(0);
  const [direction,setDirection]=useState("front");
  const [diameter,setDiameter]=useState(36);
  const serial=useRef(document.stack?.strokes?.at(-1)?.serial ?? 0);
  const strokes=stack.strokes ?? [];
  const brushValue=direction==="erase" ? 0 : (target+1)*(direction==="front" ? 1 : -1);
  const canPaint=direction==="erase" || visible[target];
  const stackId = (stack.manual.length ? "manual-"+stack.order.join("-")+"-m"+stack.manual.join("-") : "depth")+(strokes.length ? "-brush-"+strokes.at(-1).serial : "");
  const selection = mergeIndices(visible,"selected");
  const [result,setResult] = useState(null);
  const mergeRevision=useRef(0);
  const [busy,setBusy] = useState(false);
  const [status,setStatus] = useState("");
  const [preview,setPreview] = useState(null);
  const previewUrl = preview?.depthView===depthView && preview.visible===visible && preview.stack===stack ? preview.url : null;
  const fullCanvas = useRef(null);
  async function renderLayers(indices,signal) {
    await Promise.resolve();
    if(signal?.aborted)return;
    const full = indices.length===layers.length;
    if(full && fullCanvas.current?.stack===stack && fullCanvas.current.depthView===depthView)return fullCanvas.current.canvas;
    const canvas = window.document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const pixels=composePixels(width,height,layers,indices,depthView,stack);
    canvas.getContext("2d").putImageData(new ImageData(pixels,width,height),0,0);
    if(full)fullCanvas.current={stack,canvas,depthView};
    return canvas;
  }
  useEffect(()=>{
    if(!selection.length)return;
    const controller = new AbortController();
    let url;
    renderLayers(selection,controller.signal).then(canvas=>canvas?.toBlob(blob=>{
      if(controller.signal.aborted)return;
      if(blob)url=URL.createObjectURL(blob);
      setPreview({visible,stack,depthView,url});
    },"image/png")).catch(()=>{
      if(!controller.signal.aborted)setPreview({visible,stack,depthView,url:null});
    });
    return ()=>{
      controller.abort();
      if(url)URL.revokeObjectURL(url);
    };
  },[visible,stack,depthView]);
  async function saveOrder(){
    setSaving(true);
    setSaveError("");
    try{
      const response=await fetch(output+"order/"+document.attempt,{
        method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(stack)
      });
      if(!response.ok || !(await response.json()).saved)throw new Error();
      setSaved(stack);
    }catch{
      setSaveError("순서를 저장하지 못했습니다. 편집 내용은 화면에 남아 있습니다. 다시 시도하세요.");
    }finally{
      setSaving(false);
    }
  }
  function savePreview() {
    downloadPng(previewUrl,title+"-"+stackId+"-"+selection.map(i=>i+1).join("-"));
  }
  // 보기 진입 시 한 번만 전체 병합하고 이후에는 사용자가 누른 병합만 반영한다.
  useEffect(()=>{
    if(layers.length<2)return;
    setResult(null);
    merge("all");
    return ()=>{mergeRevision.current++;};
  },[depthView]);
  async function merge(scope) {
    const revision=++mergeRevision.current;
    const indices=mergeIndices(visible,scope);
    setBusy(true);
    setStatus("병합 중입니다.");
    try {
      const canvas=await renderLayers(indices);
      const blob=await new Promise(resolve=>canvas.toBlob(resolve,"image/png"));
      if(!blob)throw new Error();
      if(revision!==mergeRevision.current)return;
      const id=scope+"-"+stackId+"-"+indices.map(i=>i+1).join("-");
      const topFirst=stack.order.filter(i=>indices.includes(i));
      const label=scope==="all" ? "전체 병합" : "선택 병합 "+topFirst.map(i=>i+1).join("+");
      const mode=strokes.length ? "영역 보정 "+strokes.length+"획" : stack.manual.length ? "수동 순서" : "자동 깊이";
      setResult({id,revision,stack,stackId,indices,depthView,blob,label:label+" · "+mode,
        description:topFirst.map(layerLabel).join(" / ")});
      setStatus(indices.length+"개 레이어를 한 장으로 병합했습니다.");
    } catch {
      if(revision===mergeRevision.current)setStatus("병합하지 못했습니다. 레이어 이미지를 확인하고 다시 시도하세요.");
    } finally {
      if(revision===mergeRevision.current)setBusy(false);
    }
  }
  const layerLabel = i => (i+1)+" · "+layers[i].name;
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
      src:"data:image/png;base64,"+(depthView ? layer.depthPng : layer.png)};
  });
  return <div className="see-psd">
    <div>
      <div className="see-psd-canvas" style={{aspectRatio:width+"/"+height}} role="group" aria-label={title+" 레이어 합성"}>
        {selection.length>0 && preview?.depthView===depthView && preview.visible===visible && preview.url && <img src={preview.url} alt={title+" 미리보기"}/>}
        {brush && canPaint && selection.length>0 && <SeeThroughBrush width={width} height={height}
          radius={diameter/2} value={brushValue} onStroke={paint}/>}
      </div>
      <div className="choice-buttons">
        <GalleryIconButton icon="open" label={title+" 미리보기 새 탭에서 열기"} disabled={!previewUrl}
          onClick={()=>window.open(previewUrl,"_blank","noopener,noreferrer")}/>
        <GalleryIconButton icon="download" label={title+" 미리보기 PNG 저장"} disabled={!previewUrl}
          onClick={savePreview}/>
        <button type="button" aria-pressed={brush} onClick={()=>setBrush(!brush)}>순서 브러시</button>
        <button type="button" disabled={saving || saved===stack} onClick={saveOrder}>순서 저장</button>
        <span role="status">{saving?"저장 중…":saved!==stack?"저장하지 않은 변경":document.stack || saved.manual.length || saved.strokes?.length?"순서 저장됨":"기본 순서"}</span>
        {strokes.length>0 && <span>영역 보정 {strokes.length}획</span>}
      </div>
      {saveError && <p role="alert">{saveError}</p>}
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
          "미리보기 위를 칠하고 놓으면 적용됩니다. 겹친 곳은 마지막 획이 우선하며 지우개는 기존 순서를 복원합니다. 순서 저장을 누르면 이력을 다시 열어도 유지됩니다."}</small>
      </div>}
      {preview?.depthView===depthView && preview.visible===visible && preview.stack===stack && !previewUrl && <p role="alert">미리보기 PNG를 만들지 못했습니다.</p>}
    </div>
    <div>
      <p aria-live="polite">{width} × {height} · {layers.length}개 중 {selection.length}개 선택</p>
      <div className="choice-buttons">
        <button type="button" onClick={()=>setVisible(layers.map(()=>true))}>모든 레이어 선택</button>
        <button type="button" disabled={!selection.length} onClick={()=>setVisible(layers.map(()=>false))}>선택 해제</button>
      </div>
      <p>선택 병합은 표시된 레이어 두 개 이상을 합칩니다. 전체 병합은 숨긴 레이어도 포함하며 현재 선택을 유지합니다.</p>
      <div className="choice-buttons">
        <button type="button" disabled={busy || selection.length<2}
          onClick={()=>merge("selected")}>선택 병합 ({selection.length})</button>
        <button type="button" disabled={busy || layers.length<2}
          onClick={()=>merge("all")}>전체 병합 ({layers.length})</button>
      </div>
      <p role="status">{status}</p>
      <p>번호는 원본 PSD 기준입니다. 화살표로 전체 목록에서 한 칸씩 옮기세요. 이동한 레이어가 보이는 영역은 위쪽 카드가 앞에 오고 나머지는 픽셀별 깊이를 따릅니다.</p>
      {(stack.manual.length>0 || strokes.length>0) && <div className="choice-buttons">
        <button type="button" onClick={()=>{setStack(originalStack(layers));setStatus("원래 순서와 자동 깊이를 복원했습니다.");}}>원래 순서 복원</button>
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
          <button type="button" aria-label={label+"만 보기"}
            onClick={()=>setVisible(layers.map((_,j)=>j===index))}>단독 보기</button>
        </div>}/>
    </div>
    {result?.depthView===depthView && <MergeCard key={result.revision} item={result} title={title}
      changed={result.stackId!==stackId}
      active={result.stackId===stackId && result.indices.length===selection.length && result.indices.every(i=>visible[i])}
      onRestore={()=>{setStack(result.stack);setVisible(layers.map((_,i)=>result.indices.includes(i)));}}
      onRemove={()=>{setResult(null);setStatus("");}}/>}
  </div>;
}

function DocumentPreview({output,mode}) {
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
  return data ? <LayerStack output={output} document={data} title={names[mode]} depthView={mode==="depth"}/> : <p role="status">캐릭터와 깊이 PSD를 읽는 중입니다.</p>;
}

export default function SeeThroughPsd({output, initial="layers"}) {
  const [mode,setMode]=useState(initial==="depth" ? "depth" : "layers");
  const [background,setBackground]=useState("checker");
  const [custom,setCustom]=useState("#808080");
  const color=background==="checker" ? undefined : background==="custom" ? custom : background;
  return <section aria-label="PSD 미리보기" style={{"--see-preview-bg":color}}>
    <div className="choice-buttons">
      {Object.entries(names).map(([key,title])=><button key={key} type="button" aria-pressed={mode===key}
        data-variant={mode===key?"primary":undefined} onClick={()=>setMode(key)}>{title} 보기</button>)}
    </div>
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
    <DocumentPreview key={output} output={output} mode={mode}/>
  </section>;
}
