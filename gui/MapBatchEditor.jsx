import React,{useMemo,useState} from 'react';
import {batchTool,planBatch,cellKey} from './mapBatch.mjs';
import ActionButton from './ActionButton.jsx';

const changePageSize=50;
const tools = new Map([
  [batchTool.height,'높이 지정'],[batchTool.offset,'높이 증감'],
  [batchTool.floor,'바닥 타일 교체'],[batchTool.wall,'벽면 타일 교체'],
  [batchTool.place,'빌보드 배치'],[batchTool.replace,'빌보드 교체'],
]);

export default function MapBatchEditor({wallKeys,onCompare,selection,source,draft,onLoad,onApply,onClear,busy,dirty,feedback}){
  const [limit,setLimit]=useState(changePageSize);
  const [compareTile,setCompareTile]=useState('');
  const [tool,setTool]=useState(batchTool.height);
  const [value,setValue]=useState('1');
  const [from,setFrom]=useState('');
  const numeric=tool===batchTool.height || tool===batchTool.offset;
  const plan=useMemo(()=>{
    if(!draft)return null;
    try{return planBatch(source,draft,selection,{tool,value,from});}
    catch(error){return {error:error.message};}
  },[source,draft,selection,tool,value,from]);
  const options=useMemo(()=>{
    if(!source || numeric)return [];
    if(tool===batchTool.floor)return Object.entries(source.codes).map(([code,name])=>[code,code+' · '+name]);
    const keys=tool===batchTool.wall ? source.wall_tiles : source.textures;
    return (keys ?? []).map(key=>[key,key]);
  },[source,tool,numeric]);
  const choices=options.map(([key,name])=><option key={key} value={key}>{name}</option>);
  const last=selection.at(-1);
  const reason=dirty && '셀 입력을 먼저 검증하거나 취소하세요.';
  return <fieldset className="map-batch" disabled={busy}>
    <legend>다중 선택 · 일괄 편집</legend>
    <p>클릭으로 선택·해제합니다. Shift를 누르고 클릭하면 마지막 칸부터 사각형으로 추가합니다.</p>
    <div className="ui-action-row">
      <strong aria-live="polite">{selection.length}칸 선택 {last && '· 마지막 열 '+last.column+' / 행 '+last.row}</strong>
      {last && <button type="button" onClick={onClear}>선택 해제</button>}
    </div>
    {busy && <p role="status">지도 처리 중입니다. 완료 후 편집하세요.</p>}
    {!draft && last && wallKeys?.length>0 && <>
      <label>벽면 외형 비교<select value={compareTile} onChange={event=>setCompareTile(event.target.value)}>
        <option value="">비교할 벽면 선택</option>
        {wallKeys.map(key=><option key={key} value={key}>{key}</option>)}
      </select></label>
      {compareTile && <button type="button" onClick={()=>onCompare(compareTile)}>벽면 일괄 교체 미리보기</button>}
      <p>화면에서만 비교합니다. 저장할 변경은 아래에서 편집을 시작하세요.</p>
    </>}
    {!draft ? <ActionButton reasons={[reason,!last && '지도 또는 구성물 목록에서 먼저 선택하세요.']}
      onClick={()=>onLoad(last)}>선택 영역 편집 시작</ActionButton> : <>
      <label>작업<select value={tool} onChange={event=>{
        const next=event.target.value;
        setTool(next);setFrom('');setValue(next===batchTool.height || next===batchTool.offset ? '1' : '');
      }}>{[...tools].map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>
      {numeric ? <label>{tool===batchTool.height?'목표 높이 (0~20)':'증감량 (−20~20)'}
        <input type="number" min={tool===batchTool.height?0:-20} max={20} step={1} value={value} onChange={event=>setValue(event.target.value)}/>
      </label> : <>
        {tool!==batchTool.place && <label>교체 전<select value={from} onChange={event=>setFrom(event.target.value)}>
          <option value="">선택한 칸의 모든 종류</option>{choices}</select></label>}
        <label>{tool===batchTool.place?'배치할 에셋':'교체 후'}<select value={value} onChange={event=>setValue(event.target.value)}>
          <option value="">선택하세요</option>{choices}</select></label>
      </>}
      {tool===batchTool.floor && <p>기존 이동 금지와 별도 바닥 외형은 유지됩니다.</p>}
      {tool===batchTool.replace && <p>선택한 칸에 중심이 있는 빌보드만 교체합니다. 배치 ID는 유지됩니다.</p>}
      {plan.changes?.length>0 && <details><summary>변경 예정 {plan.changes.length}건</summary>
        <ol>{plan.changes.slice(0,limit).map((change,index)=><li key={index}>{change}</li>)}</ol>
        {plan.changes.length>limit && <button type="button" onClick={()=>setLimit(limit+changePageSize)}>변경 내역 더 보기</button>}
      </details>}
      <ActionButton reasons={[reason,plan.error,plan.changes?.length===0 && '바뀌는 대상이 없습니다. 선택 범위나 값을 확인하세요.']}
        onClick={event=>onApply(plan.next,event)}>일괄 검증 및 미리보기 {plan.changes?.length>0 && '('+plan.changes.length+'건)'}</ActionButton>
      <p>검증 후 셀 검수에서 한 단계 되돌리거나 저장할 수 있습니다.</p>
    </>}
    {feedback && <p role="status">{feedback}</p>}
  </fieldset>;
}
