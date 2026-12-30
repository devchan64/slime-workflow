import React,{useEffect,useRef,useState} from 'react';
import {coverage,modelGuide,encodeLayer,layers,readLayer,replaceRange,sourceInfo,withLayer,importSnapshot,maskLimit} from './videoMasks.mjs';

const brush='brush',erase='erase',polygon='polygon';
const compositeMethod='composite';
const guide='guide';
const overlay='overlay',white='white',original='original',candidate='candidate',merged='merged';
const modes=[[overlay,'영역 편집'],[original,'원본'],[guide,'확장 미리보기'],[white,'흰색 채움'],[candidate,'후보'],[merged,'합성']];
const tools=[[brush,'브러시'],[erase,'지우개'],[polygon,'다각형']];
const row={display:'flex',flexWrap:'wrap',alignItems:'center',gap:'0.6rem'};

function canvasFor({width,height}){
  const canvas=document.createElement('canvas');
  canvas.width=width;
  canvas.height=height;
  return canvas.getContext('2d',{willReadFrequently:true});
}

function layerCanvas(value,info,color='#ffffff'){
  const ctx=canvasFor(info);
  const mono=readLayer(value,info);
  const pixels=ctx.createImageData(info.width,info.height);
  const rgb=color.slice(1).match(/../g).map(x=>parseInt(x,16));
  const colorBytes=[...rgb,255];
  for(let i=0;i<mono.length;i++)if(mono[i])pixels.data.set(colorBytes,4*i);
  ctx.putImageData(pixels,0,0);
  return ctx;
}

function useVideoUrl(file){
  const [url,setUrl]=useState('');
  useEffect(()=>{
    const next=file ? URL.createObjectURL(file) : '';
    setUrl(next);
    return ()=>{if(next)URL.revokeObjectURL(next);};
  },[file]);
  return url;
}

function download(edit){
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([JSON.stringify(edit)],{type:'application/json'}));
  link.download='mask-edit.json';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}

export default function VideoMaskEditor({file,edit,onChange}){
  const [info,setInfo]=useState(null),[error,setError]=useState('');
  const [index,seek]=useState(0),[end,setEnd]=useState(2),[zoom,setZoom]=useState(0);
  const [layer,setLayer]=useState(Object.keys(layers)[0]),[tool,setTool]=useState(brush),[radius,setRadius]=useState(14);
  const [view,setView]=useState(overlay),[other,setOther]=useState(null),[undo,setUndo]=useState([]);
  const [points,setPoints]=useState([]),[overlap,setOverlap]=useState(0),[loading,setLoading]=useState(false);
  const activeFile=useRef(null);
  const source=useRef(),result=useRef(),canvas=useRef(),stroke=useRef(null);
  const url=useVideoUrl(file),otherUrl=useVideoUrl(other);
  const frame=edit?.layers[index];
  useEffect(()=>{
    let live=true;
    activeFile.current=file;setLoading(false);
    setInfo(null);setUndo([]);seek(0);setOther(null);setView(overlay);setError('');setPoints([]);
    sourceInfo(file).then(meta=>{
      if(!live)return;
      if(edit && edit.source!==meta.source)throw Error('원본 해시가 다릅니다.');
      if(!edit)onChange({source:meta.source,expand:5,feather:0,layers:Array.from({length:meta.frames},()=>({}))});
      setInfo(meta);
    }).catch(e=>{if(live)setError(e.message);});
    return ()=>{live=false;activeFile.current=null;};
  },[file]);
  useEffect(()=>{
    if(info)setEnd(previous=>Math.min(info.frames,Math.max(previous,index+2)));
  },[info,index]);
  function align(video){
    if(video?.readyState)video.currentTime=(index+0.4)/24;
  }
  useEffect(()=>{align(source.current);align(result.current);setPoints([]);stroke.current=null;},[index,layer,tool,view]);
  function draw(active){
    if(!info || !frame || !canvas.current || !source.current || source.current.readyState<2)return;
    const {width,height}=info;
    const ctx=canvas.current.getContext('2d');
    ctx.drawImage(source.current,0,0,width,height);
    const {target,overlaps}=coverage(frame,info);
    setOverlap(overlaps);
    if(view===original)return;
    if(view===overlay){
      ctx.globalAlpha=.58;
      for(const [key,[,color]] of Object.entries(layers)){
        if(key===layer && active)ctx.drawImage(active.canvas,0,0);
        else if(frame[key])ctx.drawImage(layerCanvas(frame[key],info,color).canvas,0,0);
      }
      ctx.globalAlpha=1;
      if(points.length){
        ctx.beginPath();ctx.strokeStyle=layers[layer][1];ctx.lineWidth=3;
        for(const [x,y] of points){ctx.lineTo(x,y);ctx.strokeRect(x-2,y-2,4,4);}
        ctx.stroke();
      }
      return;
    }
    const before=ctx.getImageData(0,0,width,height);
    if(view===guide){
      const mask=modelGuide(frame,info,edit.expand);
      for(let i=0;i<mask.length;i++)if(mask[i]){
        before.data[i*4]=0;before.data[i*4+1]=255;before.data[i*4+2]=0;
      }
      ctx.putImageData(before,0,0);
      return;
    }
    if(view===white){ctx.fillStyle='white';ctx.fillRect(0,0,width,height);}
    else if(result.current?.readyState>=2)ctx.drawImage(result.current,0,0,width,height);
    else return;
    if(view===candidate)return;
    const after=ctx.getImageData(0,0,width,height);
    const pixels=new Uint32Array(after.data.buffer),base=new Uint32Array(before.data.buffer);
    for(let i=0;i<target.length;i++)if(!target[i])pixels[i]=base[i];
    ctx.putImageData(after,0,0);
  }
  useEffect(()=>{draw();},[info,frame,points,view,otherUrl,edit?.expand]);
  function change(next){
    if(activeFile.current!==file)return;
    setUndo(old=>[...old.slice(-11),edit]);
    onChange(next);setError('');
  }
  function update(frames){
    try{change(replaceRange(edit,index,frames));}catch(e){setError(e.message);draw();}
  }
  function commit(ctx){
    update([withLayer(frame,layer,encodeLayer(ctx.getImageData(0,0,info.width,info.height)))]);
    setPoints([]);
  }
  function position(e){
    const box=canvas.current.getBoundingClientRect();
    return [(e.clientX-box.left)*info.width/box.width,(e.clientY-box.top)*info.height/box.height];
  }
  function begin(e){
    if(source.current.seeking || source.current.readyState<2 || view!==overlay || loading || !e.isPrimary || e.button!==0 || e.target.closest('fieldset:disabled'))return;
    const point=position(e);
    if(tool===polygon){setPoints(old=>[...old,point]);return;}
    canvas.current.setPointerCapture(e.pointerId);
    const ctx=layerCanvas(frame[layer],info);
    ctx.lineWidth=radius*2;ctx.lineCap='round';
    ctx.globalCompositeOperation=tool===erase?'destination-out':'source-over';
    ctx.strokeStyle='white';ctx.fillStyle='white';
    ctx.beginPath();ctx.arc(...point,radius,0,Math.PI*2);ctx.fill();
    stroke.current={ctx,point};draw(ctx);
  }
  function move(e){
    if(!stroke.current || !e.isPrimary)return;
    const {ctx,point}=stroke.current;
    ctx.beginPath();ctx.moveTo(...point);stroke.current.point=position(e);
    ctx.lineTo(...stroke.current.point);ctx.stroke();draw(ctx);
  }
  function closePolygon(){
    const ctx=layerCanvas(frame[layer],info);
    ctx.beginPath();
    for(const point of points)ctx.lineTo(...point);
    ctx.fillStyle='white';ctx.fill();commit(ctx);
  }
  async function importPng(files){
    if(!files.length)return;
    setLoading(true);
    try{
      if(files.length+index>info.frames)throw Error('남은 프레임 수를 초과했습니다.');
      const incoming=[];
      for(const file of files.sort((a,b)=>a.name.localeCompare(b.name,undefined,{numeric:true}))){
        if(file.type!=='image/png' || file.size>3000000)throw Error('3MB 이하 PNG를 선택하세요.');
        const header=new DataView(await file.slice(0,24).arrayBuffer());
        if(header.getUint32(16)!==info.width || header.getUint32(20)!==info.height)throw Error('원본 크기 PNG가 필요합니다.');
        const bitmap=await createImageBitmap(file);
        const ctx=canvasFor(info);
        ctx.drawImage(bitmap,0,0);bitmap.close();
        incoming.push(withLayer(edit.layers[index+incoming.length],layer,encodeLayer(ctx.getImageData(0,0,info.width,info.height))));
      }
      update(incoming);
    }catch(e){setError(e.message);}finally{setLoading(false);}
  }
  async function loadMask(snapshot){
    if(!snapshot)return;
    setLoading(true);
    try{
      if(snapshot.size>maskLimit)throw Error('6MiB 이하의 마스크 사본이 필요합니다.');
      change(importSnapshot(JSON.parse(await snapshot.text()),info));
      setView(overlay);
    }catch(e){setError(e.message);}finally{setLoading(false);}
  }
  async function chooseCandidate(candidateFile){
    if(!candidateFile)return;
    try{
      const meta=await sourceInfo(candidateFile);
      if(activeFile.current!==file)return;
      if(meta.frames!==info.frames || meta.width*info.height!==meta.height*info.width)throw Error('길이와 종횡비가 같은 후보를 선택하세요.');
      setOther(candidateFile);setView(merged);setError('');
    }catch(e){setError(e.message);}
  }
  return <section className="generator-input-group video-mask-editor" aria-label="공용 영상 마스크">
    <h2>편집 영역과 원본 보호</h2>
    {error && <p role="alert">{error}</p>}
    {info && frame && <fieldset disabled={loading}>
      <video hidden muted src={url} ref={source} onLoadedMetadata={e=>align(e.target)} onSeeked={()=>draw()} onError={()=>setError('원본을 재생할 수 없습니다.')}/>
      {otherUrl && <video hidden muted src={otherUrl} ref={result} onLoadedMetadata={e=>align(e.target)} onSeeked={()=>draw()}/>}
      <div style={row}>{modes.filter(([key])=>other || ![candidate,merged].includes(key)).map(([key,title])=>
        <button type="button" key={key} aria-pressed={view===key} onClick={()=>setView(key)}>{title}</button>)}
        <label>확대<select value={zoom} onChange={e=>setZoom(+e.target.value)}><option value={0}>전체 맞춤</option>{[1,2,4].map(n=><option key={n} value={n}>{n}×</option>)}</select></label>
      </div>
      <div style={{overflow:'auto',maxHeight:'65vh'}}>
        <canvas ref={canvas} width={info.width} height={info.height} style={{display:'block',margin:'auto',width:zoom ? zoom*100+'%' : '100%',maxWidth:zoom ? 'none' : (56*info.width/info.height)+'vh',height:'auto',touchAction:view===overlay?'none':'auto',cursor:view===overlay?'crosshair':'default'}}
          onPointerDown={begin} onPointerMove={move} onPointerCancel={()=>{stroke.current=null;draw();}}
          onPointerUp={()=>{if(stroke.current){commit(stroke.current.ctx);stroke.current=null;}}}/>
      </div>
      <div style={row}>
        <button type="button" onClick={()=>seek(Math.max(0,index-1))}>이전</button>
        <label>{index+1} / {info.frames} 프레임<input type="range" min="0" max={info.frames-1} value={index} onChange={e=>seek(+e.target.value)}/></label>
        <button type="button" onClick={()=>seek(Math.min(info.frames-1,index+1))}>다음</button>
        <span>보호 우선 · 겹침 {overlap} px · 표시한 프레임 {edit.layers.filter(item=>Object.keys(item).length).length}개</span>
      </div>
      {view===overlay && <>
        <div style={row}>{Object.entries(layers).map(([key,[title,color]])=>
          <button type="button" key={key} style={{borderBottom:'4px solid '+color}} aria-pressed={layer===key} onClick={()=>setLayer(key)}>{title}{frame[key]?' ✓':''}</button>)}</div>
        <div style={row}>{tools.map(([key,title])=><button key={key} type="button" aria-pressed={tool===key} onClick={()=>setTool(key)}>{title}</button>)}
          {tool===polygon ? <>{points.length>=3 && <button type="button" onClick={closePolygon}>면 채우기</button>}<button type="button" onClick={()=>setPoints([])}>점 취소</button></> :
            <label>반경 {radius}px<input type="range" min="1" max="100" value={radius} onChange={e=>setRadius(+e.target.value)}/></label>}
          <button type="button" onClick={()=>update([withLayer(frame,layer,null)])}>현재 레이어 지우기</button>
          {undo.length>0 && <button type="button" onClick={()=>{onChange(undo.at(-1));setUndo(undo.slice(0,-1));setPoints([]);}}>되돌리기</button>}
        </div>
        {index+1<info.frames && <div style={row}>
        <label>끝 프레임<input type="number" min={index+2} max={info.frames} value={end} onChange={e=>setEnd(e.target.value==='' ? '' : +e.target.value)}/></label>
        <button type="button" onClick={()=>{if(end<=index+1 || end>info.frames || !Number.isInteger(end))return setError('현재보다 뒤의 끝 프레임을 선택하세요.');update(edit.layers.slice(index,end).map(item=>withLayer(item,layer,frame[layer])));}}>현재 레이어를 끝까지 복사</button>
        </div>}
        <label>현재부터 흑백 PNG 가져오기 · 파일명 숫자순<input type="file" accept="image/png" multiple onChange={e=>{importPng([...e.target.files]);e.target.value='';}}/></label>
      </>}
      <label>미리보기 확장 {edit.expand}px<input type="range" min="0" max="32" value={edit.expand} onChange={e=>change({...edit,expand:+e.target.value})}/></label>
      <label>안쪽 경계 {edit.feather}px<input type="range" min="0" max="16" value={edit.feather} onChange={e=>change({...edit,feather:+e.target.value})}/></label>
      <label>기존 후보 MP4 비교<input type="file" accept="video/mp4" onChange={e=>chooseCandidate(e.target.files[0])}/></label>
      <p>비교는 경계 흐림 전 미리보기입니다. 보호 영역은 항상 원본으로 남습니다. 최종 PNG 합성은 사용설명서의 CPU 명령을 사용하세요.</p>
      <label>마스크 사본 불러오기<input type="file" accept=".json" onChange={e=>{loadMask(e.target.files[0]);e.target.value='';}}/></label>
      <button type="button" onClick={()=>download({...edit,method:compositeMethod})}>마스크 사본 저장</button>
    </fieldset>}
  </section>;
}
