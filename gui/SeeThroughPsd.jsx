import React, {useEffect, useRef, useState} from "react";
import {mergeIndices,pairLayers,composePixels} from "./seeThroughMerge.mjs";
import SegmentedControl from "./SegmentedControl.jsx";
import GalleryIconButton from "./GalleryIconButton.jsx";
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

function LayerStack({document, title, depthView}) {
  const {layers, width, height} = document;
  const [visible, setVisible] = useState(()=>layers.map(()=>true));
  const selection = mergeIndices(visible,"selected");
  const [results,setResults] = useState([]);
  const [busy,setBusy] = useState(false);
  const [status,setStatus] = useState("");
  const [preview,setPreview] = useState(null);
  const previewUrl = preview?.visible===visible ? preview.url : null;
  const fullCanvas = useRef(null);
  async function renderLayers(indices,signal) {
    await Promise.resolve();
    if(signal?.aborted)return;
    const full = indices.length===layers.length;
    if(full && fullCanvas.current)return fullCanvas.current;
    const canvas = window.document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const pixels=composePixels(width,height,layers,indices,depthView);
    canvas.getContext("2d").putImageData(new ImageData(pixels,width,height),0,0);
    if(full)fullCanvas.current=canvas;
    return canvas;
  }
  useEffect(()=>{
    if(!selection.length)return;
    const controller = new AbortController();
    let url;
    renderLayers(selection,controller.signal).then(canvas=>canvas?.toBlob(blob=>{
      if(controller.signal.aborted)return;
      if(blob)url=URL.createObjectURL(blob);
      setPreview({visible,url});
    },"image/png")).catch(()=>{
      if(!controller.signal.aborted)setPreview({visible,url:null});
    });
    return ()=>{
      controller.abort();
      if(url)URL.revokeObjectURL(url);
    };
  },[visible]);
  function savePreview() {
    const link = window.document.createElement("a");
    link.href = previewUrl;
    link.download = title+"-"+selection.map(i=>i+1).join("-")+".png";
    link.click();
  }
  // PSD 전환 시 LayerStack이 새로 마운트된다. 이후 선택 변경에는 재실행하지 않는다.
  useEffect(()=>{
    if(layers.length<2)return;
    const controller=new AbortController();
    merge(mergeIndices(visible,"all"),controller.signal);
    return ()=>controller.abort();
  },[]);
  async function merge(indices,signal) {
    setBusy(true);
    setStatus("병합 중입니다.");
    try {
      const canvas = await renderLayers(indices,signal);
      if(!canvas)return;
      const id = indices.map(i=>i+1).join("-");
      const topFirst = [...indices].reverse();
      const label = indices.length===layers.length ? "전체 병합" : "선택 병합 "+topFirst.map(i=>i+1).join("+");
      const result = {id,label,indices,description:topFirst.map(layerLabel).join(" / "),src:canvas.toDataURL("image/png")};
      setResults(previous=>[result,...previous.filter(item=>item.id!==id)]);
      setStatus(indices.length+"개 레이어를 한 장으로 병합했습니다.");
    } catch {
      if(signal?.aborted)return;
      setStatus("병합하지 못했습니다. 레이어 이미지를 확인하고 다시 시도하세요.");
    } finally {
      if(!signal?.aborted)setBusy(false);
    }
  }
  const layerLabel = i => (i+1)+" · "+layers[i].name;
  // 카드는 맨 위 레이어부터 보여주고 합성 순서와 표시 상태는 PSD 원본 인덱스로 유지한다.
  const cards = layers.map((layer,index)=>({
    id:String(index), index, label:layerLabel(index), description:layer.width+" × "+layer.height,
    src:"data:image/png;base64,"+(depthView ? layer.depthPng : layer.png)
  })).reverse();
  return <div className="see-psd">
    <div>
      <div className="see-psd-canvas" style={{aspectRatio:width+"/"+height}} role="img" aria-label={title+" 레이어 합성"}>
        {previewUrl && <img src={previewUrl} alt=""/>}
      </div>
      <div className="choice-buttons">
        <GalleryIconButton icon="open" label={title+" 미리보기 새 탭에서 열기"} disabled={!previewUrl}
          onClick={()=>window.open(previewUrl,"_blank","noopener,noreferrer")}/>
        <GalleryIconButton icon="download" label={title+" 미리보기 PNG 저장"} disabled={!previewUrl}
          onClick={savePreview}/>
      </div>
      {preview?.visible===visible && !previewUrl && <p role="alert">미리보기 PNG를 만들지 못했습니다.</p>}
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
          onClick={()=>merge(selection)}>선택 병합 ({selection.length})</button>
        <button type="button" disabled={busy || layers.length<2}
          onClick={()=>merge(mergeIndices(visible,"all"))}>전체 병합 ({layers.length})</button>
      </div>
      <p role="status">{status}</p>
      <p>최상단 {layers.length}번부터 최하단 1번 순으로 표시합니다. 겹친 부분은 픽셀별 깊이로 합성하며, 깊이가 같으면 높은 번호가 위에 옵니다.</p>
      <CardGallery label={title+" 레이어"} items={cards} imageUrl={item=>item.src}
        placeholder="레이어 번호 또는 이름" pageSize={8} pageSizeOptions={[8,16,32]}
        matches={(item,query)=>/^\d+$/.test(query.trim()) ? item.index+1===Number(query) : item.label.toLowerCase().includes(query.trim().toLowerCase())}
        renderAction={({index,label})=><div className="choice-buttons">
          <label><input type="checkbox" checked={visible[index]} aria-label={label+" 선택"}
            onChange={()=>setVisible(prev=>prev.map((v,j)=>j===index ? !v : v))}/> 선택</label>
          <button type="button" aria-label={label+"만 보기"}
            onClick={()=>setVisible(layers.map((_,j)=>j===index))}>단독 보기</button>
        </div>}/>
    </div>
    {results.length>0 && <div style={{gridColumn:"1 / -1"}}>
      <h4>병합 결과</h4>
      <p>PSD를 전환하거나 페이지를 떠나기 전에 필요한 PNG를 저장하세요.</p>
      <CardGallery label={title+" 병합 결과"} items={results} imageUrl={item=>item.src}
        placeholder="병합 이름 또는 레이어" matches={(item,q)=>(item.label+" "+item.description).toLowerCase().includes(q.trim().toLowerCase())}
        renderAction={item=><div className="choice-buttons">
          <button type="button" aria-pressed={item.indices.length===selection.length && item.indices.every(i=>visible[i])}
            onClick={()=>setVisible(layers.map((_,i)=>item.indices.includes(i)))}>조합 불러오기</button>
          <a href={item.src} download={title+"-"+item.id+".png"}>PNG 저장</a>
          <button type="button" onClick={()=>{setResults(prev=>prev.filter(r=>r.id!==item.id));setStatus("");}}>제거</button>
        </div>}/>
    </div>}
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
  return data ? <LayerStack key={mode} document={data} title={names[mode]} depthView={mode==="depth"}/> : <p role="status">캐릭터와 깊이 PSD를 읽는 중입니다.</p>;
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
