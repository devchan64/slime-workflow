import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import React,{useEffect,useMemo,useRef,useState} from 'react';
import GeneratorSectionCard from './GeneratorSectionCard.jsx';
import {managementCommand} from './managementCommand.js';
import {DecimalStepField} from "./RatioField.jsx";
import {spriteAction} from './spriteSheetIds.mjs';
import GalleryIconButton from "./GalleryIconButton.jsx";
import {focusViews,previewWindow,silhouetteOverlay,labels,alignment,comparisonSide,motionArea,facing,motionScope,endAt,catalog,loadMotionClips,segment,preset,timeline,stage,pair,compare,candidates,exportComparison} from './motionLab.mjs';

const sequences={
  [motionArea.field]: [
    ['걷기', spriteAction.idle, spriteAction.walk, spriteAction.idle],
    ['휴식', spriteAction.idle, spriteAction.rest, spriteAction.idle],
  ],
  [motionArea.battle]: [
    ['공격', spriteAction.ready, spriteAction.attack, spriteAction.ready],
    ['피격', spriteAction.ready, spriteAction.hurt, spriteAction.ready],
  ]
};
function initial(clips){
  const seq=sequences[motionScope(clips[0])].find(([, ...actions])=>actions.every(a=>clips.some(c=>c.action===a)));
  return seq?preset(clips,seq.slice(1)):clips.slice(0,3).map(segment);
}
function NumberField({label,value,onChange,min=-512,max=512,step=.5}){
  const [draft,setDraft]=useState(null);
  const valid=draft===null||(draft!==''&&Number.isFinite(+draft)&&+draft>=min&&+draft<=max&&(step!==1||Number.isInteger(+draft)));
  return <div onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))setDraft(null);}}>
    <DecimalStepField label={label} min={min} max={max} increment={step} inputStep={step===1?'1':'any'}
      value={draft??value} invalid={!valid} onChange={text=>{
        setDraft(text);
        if(text!==''&&+text>=min&&+text<=max&&(step!==1||Number.isInteger(+text)))onChange(+text);
      }}/>
  </div>;
}
function Preview({title,frame,guides,previous,view,baseline}){
  const ref=useRef(null);
  const crop=previewWindow(view);
  useEffect(()=>{
    const ctx=ref.current.getContext('2d'),{width,height,ground}=stage;
    const {x,y}=previewWindow(view);
    const theme=getComputedStyle(ref.current);
    function color(token){
      ctx.fillStyle=theme.getPropertyValue(token).trim();
      ctx.fillRect(0,0,1,1);
      return ctx.getImageData(0,0,1,1).data;
    }
    const display=baseline?silhouetteOverlay(baseline,frame,color('--state-warning'),color('--accent')):frame;
    ctx.putImageData(new ImageData(display.data,width,height),-x,-y);
    if(guides.ghost&&previous&&!baseline){
      const layer=document.createElement('canvas');layer.width=width;layer.height=height;
      layer.getContext('2d').putImageData(new ImageData(previous.data,width,height),0,0);
      ctx.globalAlpha=.28;ctx.drawImage(layer,-x,-y);ctx.globalAlpha=1;
    }
    ctx.fillStyle=theme.getPropertyValue('--accent-light').trim();
    if(guides.ground)ctx.fillRect(0,ground-y,width,1);
    if(guides.height)ctx.fillRect(0,ground-180-y,width,1);
    if(guides.anchor){
      ctx.fillStyle=theme.getPropertyValue('--state-warning').trim();
      ctx.fillRect(width/2-x-7,ground-y,15,2);
      ctx.fillRect(width/2-x,ground-y-7,2,15);
    }
  },[frame,guides,previous,view,baseline]);
  return <div className="motion-preview"><strong>{title}</strong>
    <canvas ref={ref} width={crop.width} height={crop.height} aria-label={title}/>
  </div>;
}

function ComparisonStage({frames,previous,guides,index,original}){
  const [view,setView]=useState(focusViews.full);
  const [overlay,setOverlay]=useState(false);
  return <div className="motion-monitor">
    <div className="motion-toolbar ui-action-row">
      <div className="motion-focus" role="group" aria-label="비교 영역">
        {Object.values(focusViews).map(option=><button key={option.label} type="button"
          aria-pressed={view===option} onClick={()=>setView(option)}>{option.label}</button>)}
      </div>
      <button type="button" aria-pressed={overlay} onClick={()=>setOverlay(!overlay)}>윤곽 겹쳐보기</button>
      <small>{view.zoom}×</small>
    </div>
    {overlay?<div className="motion-overlay">
      <Preview frame={frames[1]} baseline={frames[0]} guides={guides} view={view}
        title={'등록본 '+(original+1)+'번 · 실험본 '+(index+1)+'번'}/>
      <div className="motion-key"><span>등록본만</span><span>실험본만</span><span>공통 영역</span></div>
    </div>:<div className="motion-pair">
      {frames.map((frame,i)=><Preview key={i} frame={frame} previous={previous?.[i]} guides={guides} view={view}
        title={(i?'실험본':'등록본')+' · '+((i?index:original)+1)+'번'}/>)}
    </div>}
  </div>;
}

function MetricRow({name,value}){
  return <tr><th scope="row">{name}</th>
    {value?<><td>{value.foot}</td><td>{value.center.toFixed(2)}</td><td>{value.top}</td>
      <td>{value.height}</td><td>{value.shape.toFixed(1)}%</td></>:<td colSpan={5}>측정 불가</td>}
  </tr>;
}

function motionName(clip){
  return labels[clip.action]??clip.action??clip.clipId;
}

function Diagnostics({list,part,left,choose,seek}){
  const result=useMemo(()=>{
    const at=list.findIndex(e=>e.part===part),before=at?at-1:list.length-1;
    const from=pair(list[before],left),to=pair(list[at],left),row=list[at].row;
    const changes=from.map((f,i)=>compare(f,to[i]));
    const loop=row.clip.loop?compare(pair(list[at+row.count-1],left)[1],to[1]):null;
    return {at,changes,loop,options:candidates(from[1],row,left)};
  },[list,part,left]);
  const previous=list[result.at?result.at-1:list.length-1];
  const next=list[result.at];
  const [report,setReport]=useState(null);
  const [checking,setChecking]=useState(false);
  async function verify(){
    const before=result.at?result.at-1:list.length-1;
    setChecking(true);
    try{
      const values=await managementCommand(managementServiceIds.characterAnimation,managementCommandIds.motionCompare,{
        previous:comparisonSide(list[before]),following:comparisonSide(list[result.at]),
      });
      setReport({result,values});
    }catch(e){setReport({result,error:e.message});}
    finally{setChecking(false);}
  }
  const current=report?.result===result?report:null;
  return <section className="ui-control-panel motion-diagnostics" aria-label="전환 진단">
    <div className="ui-action-row">
      <strong>{motionName(previous.row.clip)} {previous.index+1}번 → {motionName(next.row.clip)} {next.index+1}번</strong>
      <button type="button" onClick={()=>seek(result.at)}>전환 첫 셀 보기</button>
      <button type="button" disabled={checking} onClick={verify}>{checking?'양방향 검증 중…':'선택 셀 양방향 검증'}</button>
    </div>
    <div className="motion-metrics">
      <table aria-label="전환 변화량 비교"><thead><tr>
        <th scope="col">비교</th><th scope="col">접지</th><th scope="col">몸통 X</th>
        <th scope="col">상단 Y</th><th scope="col">높이</th><th scope="col">윤곽 차이</th>
      </tr></thead><tbody>
        <MetricRow name="등록본" value={result.changes[0]}/>
        <MetricRow name="실험본" value={result.changes[1]}/>
        {result.loop&&<MetricRow name="반복 경계" value={result.loop}/>}
        {current?.values&&Object.entries(current.values.directions).map(([direction,value])=>
          <MetricRow key={direction} name={direction===facing.left?'왼쪽':'오른쪽'} value={value.experiment}/>)}
      </tbody></table>
    </div>
    {current?.error&&<p role="alert">{current.error}</p>}
    <small>180px 기준 변화량 · 0에 가까울수록 전환 시 이동이 작습니다. 상단에는 무기도 포함됩니다.</small>
    {result.options.length>0&&<div className="ui-action-row">시작 후보
      {result.options.map(o=><button type="button" key={o.start} onClick={()=>choose(o.start)}>{o.start}번 · 차이 {o.shape.toFixed(1)}%</button>)}</div>}

  </section>;
}

export function MotionExperiment({clips,active,actor}){
  const [selected,setSelected]=useState(motionArea.field);
  const groups=useMemo(()=>{
    const result={[motionArea.field]:[], [motionArea.battle]:[]};
    for(const clip of clips)result[motionScope(clip)].push(clip);
    return result;
  },[clips]);
  const scope=groups[selected].length?selected:motionScope(clips[0]);
  return <>
    <label>사용 위치<select value={scope} onChange={e=>setSelected(e.target.value)}>
      <option value={motionArea.field} disabled={!groups[motionArea.field].length}>야외필드</option>
      <option value={motionArea.battle} disabled={!groups[motionArea.battle].length}>전투액션</option>
    </select></label>
    <small>사용 위치를 바꾸면 순서와 임시 보정이 초기화됩니다.</small>
    <MotionSequence key={actor.key+scope} clips={groups[scope]} active={active} actor={actor}/>
  </>;
}

function MotionSequence({clips,active,actor}){
  const [rows,setRows]=useState(()=>initial(clips)),[cursor,setCursor]=useState(0);
  const [playing,play]=useState(false),[speed,setSpeed]=useState(1);
  const [left,setLeft]=useState(()=>Boolean(rows[0].clip.direction?.endsWith(facing.left)));
  const [guides,setGuides]=useState({ground:true,height:true,anchor:true,ghost:false});
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const job=useRef(null);
  const {list,time}=useMemo(()=>timeline(rows),[rows]);
  const entry=list[cursor],{part,index,row}=entry;
  const frames=useMemo(()=>pair(entry,left),[entry,left]);
  const previous=useMemo(()=>guides.ghost?pair(list[(cursor+list.length-1)%list.length],left):null,[guides.ghost,list,cursor,left]);
  useEffect(()=>()=>job.current?.abort(),[]);
  useEffect(()=>{if(!active){play(false);job.current?.abort();}},[active]);
  useEffect(()=>{
    if(!playing||!active)return;
    let id;
    const start=performance.now()-list[cursor].time/speed;
    function tick(now){
      const ms=Math.max(0,(now-start)*speed)%time;
      setCursor(list.findIndex(e=>e.time+e.duration>ms));
      id=requestAnimationFrame(tick);
    }
    id=requestAnimationFrame(tick);
    return ()=>cancelAnimationFrame(id);
  },[playing,active,speed,list,time]);
  function seek(i){play(false);setCursor((i+list.length)%list.length);}
  function reset(next,target=0){play(false);setRows(next);setCursor(timeline(next).list.findIndex(e=>e.part===target));setError('');}
  function change(i,patch,keep=false){
    play(false);
    setRows(rows.map((r,j)=>i===j?{...r,...patch}:r));
    if(!keep)setCursor(list.findIndex(e=>e.part===i));
  }
  function startAt(i,start){
    const r=rows[i];
    change(i,{start,count:r.clip.loop?r.count:Math.min(r.count,r.clip.cells.length-start+1)});
  }
  function move(i,delta){
    const next=rows.slice();next.splice(i+delta,0,...next.splice(i,1));reset(next,i+delta);
  }
  async function download(){
    play(false);setBusy(true);setError('');
    const controller=new AbortController();job.current=controller;
    try{
      const bytes=await exportComparison(list,left,controller.signal);
      controller.signal.throwIfAborted();
      const url=URL.createObjectURL(new Blob([bytes],{type:'image/gif'}));
      const link=document.createElement('a');link.href=url;link.download=actor.key.split('/')[1]+'-motion.gif';
      link.click();setTimeout(()=>URL.revokeObjectURL(url),30000);
    }catch(e){if(!controller.signal.aborted)setError(e.message);}
    finally{setBusy(false);}
  }
  const offset=row.offsets[index]||{};
  const cut=endAt(rows,entry,entry.position);
  const ref=alignment(row);
  const n=row.clip.cells.length;
  return <>
    <fieldset disabled={busy} className="motion-workbench">
      <div className="motion-stage">
      <div className="ui-action-row motion-presets"><strong>재생 조합</strong>
        {sequences[motionScope(clips[0])].map(([name,...actions])=>{
          const missing=actions.find(a=>!clips.some(c=>c.action===a));
          return <button type="button" key={name} disabled={!!missing}
            onClick={()=>reset(preset(clips,actions))}>{name}{missing&&' · '+labels[missing]+' 필요'}</button>;
        })}
      </div>
      <div className="motion-parts ui-action-row" role="group" aria-label="모션 순서">
        {rows.map((section,i)=><button type="button" key={i} aria-pressed={part===i}
          onClick={()=>seek(list.findIndex(e=>e.part===i))}>
          <span>{i+1} · {motionName(section.clip)}</span> <small>{section.count*section.repeat}셀</small>
          <span aria-hidden="true" className="motion-progress" style={{width:(part>i?100:part<i?0:100*(entry.position+1)/(section.count*section.repeat))+'%'}}/>
        </button>)}
      </div>
      <ComparisonStage frames={frames} previous={previous} guides={guides} index={index} original={entry.original}/>
      <div className="ui-action-row motion-controls">
        <GalleryIconButton icon="previous" label="이전 셀" onClick={()=>seek(cursor-1)}/>
        <button type="button" className="motion-play" onClick={()=>play(!playing)}>{playing?'일시정지':'재생'}</button>
        <GalleryIconButton icon="next" label="다음 셀" onClick={()=>seek(cursor+1)}/>
        <button type="button" onClick={()=>seek(0)}>처음으로</button>
        <label>속도<select value={speed} onChange={e=>setSpeed(+e.target.value)}>{[.25,.5,1,2].map(v=><option key={v} value={v}>{v}배</option>)}</select></label>
        <label>방향<select value={left?facing.left:facing.right} onChange={e=>{play(false);setLeft(e.target.value===facing.left);}}><option value={facing.right}>오른쪽</option><option value={facing.left}>왼쪽</option></select></label>
      </div>
      <label className="motion-scrub"><span><strong>{part+1}구간 · {motionName(row.clip)}</strong>
        <span>{cursor+1}/{list.length}셀 · {(entry.time/1000).toFixed(2)} / {(time/1000).toFixed(2)}초</span></span>
        <input style={{width:'100%'}} type="range" min="0" max={list.length-1} value={cursor} onChange={e=>seek(+e.target.value)}/></label>
      <div className="ui-action-row motion-guides">{Object.entries({ground:'접지선',height:'기준 높이',anchor:'앵커',ghost:'이전 셀 잔상'}).map(([k,v])=>
        <label key={k}><input type="checkbox" checked={guides[k]} onChange={()=>setGuides({...guides,[k]:!guides[k]})}/>{v}</label>)}</div>
      {frames.some(f=>!f.area||f.clipped)&&<p role="status">화면을 벗어난 부분이 있습니다. 앵커를 줄이거나 기준 신체 높이를 높여 주세요.</p>}
      <Diagnostics list={list} part={part} left={left} choose={start=>startAt(part,start)} seek={seek}/>
      </div>
      <div className="motion-inspector ui-control-panel">
        <div className="ui-action-row">
          <h3>{part+1}구간 · {motionName(row.clip)}</h3>
          <button type="button" onClick={()=>change(part,{height:row.clip.height,x:0,y:0,offsets:{}})}>이 구간 보정 초기화</button>
        </div>
        {ref?<div className="motion-anchor">
          <span>기준 셀<strong>{ref.cell}번</strong></span>
          <span>발 앵커<strong>{ref.anchorX}, {ref.anchorY}</strong></span>
          <span>정수리 Y{ref.inferred?' (추정)':''}<strong>{ref.headY}</strong></span>
          <span>신체 높이<strong>{ref.height}px</strong></span>
        </div>:<p>이 클립에 기준 셀이 없습니다.</p>}
        <div key={part} className="motion-fields">
          {['x','y'].map(k=><NumberField key={k} label={'앵커 Δ'+k.toUpperCase()} value={row[k]} onChange={v=>change(part,{[k]:v})}/>)}
          {ref&&ref.anchorY>=1&&<NumberField label="기준 정수리 Y" min={Math.max(0,ref.anchorY-8192)}
            max={Math.min(row.clip.cells[ref.cell-1].rect.height,ref.anchorY-1)} value={ref.headY}
            onChange={headY=>change(part,{height:ref.anchorY-headY})}/>}
          <NumberField label="기준 신체 높이" min={1} max={8192} value={row.height} onChange={height=>change(part,{height})}/>
        </div>
        <small>발 앵커 Y − 정수리 Y = 신체 높이 · 앵커만 바꾸면 배율은 유지됩니다.</small>
        <details>
          <summary>{index+1}번 셀만 추가 보정</summary>
          <div className="motion-fields">{['x','y'].map(k=><NumberField key={part+"-"+index+k} label={'셀 앵커 Δ'+k.toUpperCase()} value={offset[k]||0}
            onChange={v=>change(part,{offsets:{...row.offsets,[index]:{...offset,[k]:v}}},true)}/>)}</div>
        </details>
        <details>
          <summary>모션과 재생 범위 · {row.start}번부터 {row.count}셀 × {row.repeat}회</summary>
          <div className="ui-control-panel">
            <label>모션<select value={clips.indexOf(row.clip)} onChange={e=>change(part,segment(clips[+e.target.value]))}>
              {clips.map((c,j)=><option key={j} value={j}>{c.name} · {c.path.split('/').slice(-2).join('/')}</option>)}
            </select></label>
            <div className="motion-fields" key={part}>
              <NumberField label="시작 셀" min={1} max={n} step={1} value={row.start} onChange={v=>startAt(part,v)}/>
              <NumberField label="재생 셀 수" min={1} max={row.clip.loop?n:n-row.start+1} step={1} value={row.count} onChange={count=>change(part,{count})}/>
              {row.clip.loop&&<NumberField label="반복" min={1} max={8} step={1} value={row.repeat} onChange={repeat=>change(part,{repeat})}/>}
            </div>
            <div className="ui-action-row">
              {part>0&&<button type="button" onClick={()=>move(part,-1)}>앞으로 이동</button>}
              {part<rows.length-1&&<button type="button" onClick={()=>move(part,1)}>뒤로 이동</button>}
              {rows.length>1&&<button type="button" onClick={()=>reset(rows.filter((_,j)=>j!==part))}>구간 삭제</button>}
              {cut.length<=12?<button type="button" onClick={()=>{play(false);setRows(cut);}}>현재 셀에서 구간 종료</button>:<small>구간을 줄인 뒤 반복을 분리하세요.</small>}
            </div>
          </div>
        </details>
        <div className="ui-action-row">
          {rows.length<12?<button type="button" onClick={()=>reset([...rows,segment(clips[0])],rows.length)}>모션 추가</button>:<small>최대 12구간입니다. 기존 구간을 삭제하세요.</small>}
          <button type="button" onClick={()=>reset(initial(clips))}>순서와 보정 초기화</button>
        </div>
      <button type="button" onClick={download} disabled={list.length>360}>비교 GIF 내보내기</button>
        <small>{list.length>360?'재생 범위를 360셀 이하로 줄이세요.':'원래 속도로 안내선 없이 저장합니다. 원본은 유지됩니다.'}</small>
      </div>
    </fieldset>
    {busy&&<button type="button" onClick={()=>job.current?.abort()}>GIF 생성 취소</button>}
    {error&&<p role="alert">{error}</p>}
  </>;
}

function MotionPicker({active}){
  const [actors,setActors]=useState([]),[key,select]=useState(''),[kind,setKind]=useState('동료');
  const [loaded,setLoaded]=useState(null),[error,setError]=useState('');
  const [completed,setCompleted]=useState(0);
  const actor=actors.find(a=>a.key===key);
  useEffect(()=>{
    const controller=new AbortController();
    managementCommand(managementServiceIds.characterAnimation,managementCommandIds.sheetSearch,{source:'assets',query:''},{signal:controller.signal})
      .then(({items})=>{
        if(controller.signal.aborted)return;
        const groups=catalog(items);
        if(!groups.length)throw Error('등록된 모션이 없습니다.');
        setActors(groups);
        if(!groups.some(a=>a.kind==='동료'))setKind(groups[0].kind);
      }).catch(e=>{if(!controller.signal.aborted)setError(e.message);});
    return ()=>controller.abort();
  },[]);
  useEffect(()=>{
    if(!actor)return;
    const controller=new AbortController(),{signal}=controller;
    setCompleted(0);
    const readSheet=item=>managementCommand(managementServiceIds.characterAnimation,
      managementCommandIds.sheetImage,{source:'assets',path:item.path},
      {signal,shouldStart:()=>!signal.aborted});
    loadMotionClips(actor.items,readSheet,signal,setCompleted)
      .then(result=>{if(!signal.aborted)setLoaded({actor,...result});})
      .catch(e=>{if(!signal.aborted)setError(e.message);});
    return ()=>controller.abort();
  },[actor]);
  if(error)return <p role="alert">{error}</p>;
  if(!actors.length)return <p role="status">등록 모션 목록을 불러오는 중…</p>;
  return <>
    <div className="ui-action-row">
      <label>대상 유형<select value={kind} onChange={e=>{setKind(e.target.value);select('');setLoaded(null);}}>
        {[...new Set(actors.map(a=>a.kind))].map(k=><option key={k}>{k}</option>)}</select></label>
      <label>캐릭터<select value={key} onChange={e=>{select(e.target.value);setLoaded(null);}}>
        <option value="">캐릭터 선택</option>
        {actors.filter(a=>a.kind===kind).map(a=><option value={a.key} key={a.key}>{a.name}</option>)}</select></label>
    </div>
    {actor&&loaded?.actor!==actor&&<p role="status">{actor.name} 모션 시트를 불러오는 중 · {completed}/{actor.items.length}</p>}
    {actor&&loaded?.actor===actor&&<>
      {loaded.warnings.map((w,i)=><p key={i} role="alert">{w}</p>)}
      {loaded.clips.length>0?<MotionExperiment clips={loaded.clips} actor={actor} active={active}/>:<p>재생 가능한 모션이 없습니다.</p>}
    </>}
  </>;
}

export default function MotionLab({publishedSheet}){
  const [open,setOpen]=useState(false),[generation,setGeneration]=useState(0);
  return <GeneratorSectionCard className="motion-lab" title="캐릭터 모션 연결 실험" summary="등록본 비교 · 전환 진단 · GIF" open={open}
    onOpenChange={value=>{setOpen(value);if(value&&!generation)setGeneration(1);}}>
    <div className="motion-intro ui-action-row">
      <small>캐릭터 변경과 새로고침은 실험값만 초기화합니다.</small>
      <GalleryIconButton icon="refresh" label="목록 새로고침" onClick={()=>setGeneration(g=>g+1)}/>
    </div>
    {generation>0&&<MotionPicker key={generation+':'+(publishedSheet?.id??"")} active={open}/>}
  </GeneratorSectionCard>;
}
