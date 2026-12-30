import React, {useState} from 'react';
import ActionButton from './ActionButton.jsx';
import {cellLabel, filterComponents} from './mapComponents.mjs';

const pageSize=100;

export default function MapComponents({entries, onSelect, onToggle, onLocate, onInspect, cellDirty, busy, comparing}) {
  const [group, setGroup] = useState(null);
  const [query, setQuery] = useState('');
  const [key, setKey] = useState('');
  const groups = React.useMemo(()=>{
    const counts=new Map();
    for(const entry of entries)counts.set(entry.group,(counts.get(entry.group) ?? 0)+1);
    return counts;
  },[entries]);
  const matches = React.useMemo(()=>filterComponents(entries,group?.id,query),[entries,group,query]);
  const selected = matches.find(entry => entry.key === key) ?? matches[0];
  const [limit,setLimit]=useState(pageSize);
  const visible=matches.slice(0,limit);
  if(selected && !visible.includes(selected))visible.push(selected);
  return <fieldset className="map-components" disabled={busy || comparing}>
    <legend>맵 구성물</legend>
    <label>종류<select value={group?.id ?? ""} onChange={event => {setGroup([...groups.keys()].find(item => item.id === event.target.value));setLimit(pageSize);}}>
      <option value="">전체 ({entries.length})</option>
      {group && !groups.has(group) && <option value={group.id}>{group.label} (0)</option>}
      {[...groups].map(([name,count]) => <option key={name.id} value={name.id}>{name.label} ({count})</option>)}
    </select></label>
    <label>구성물 검색<input type="search" value={query} placeholder="이름, ID, 텍스처, 열,행"
      onChange={event => {setQuery(event.target.value);setLimit(pageSize);}}/></label>
    <p role="status">{comparing ? '원래 벽면 보기로 돌아가면 목록을 선택할 수 있습니다.' : busy ? '지도 처리 중입니다. 완료 후 선택하세요.' :
      matches.length ? `검색 결과 ${matches.length}개` : '일치하는 구성물이 없습니다. 종류나 검색어를 바꿔 보세요.'}</p>
    {selected && <>
      <label><span className="generator-visually-hidden">검색 결과</span><select size={7} value={selected.key} onChange={event => setKey(event.target.value)}>
        {visible.map(entry => <option key={entry.key} value={entry.key}>{entry.group.label} · {entry.title} · {cellLabel(entry.position)}</option>)}
      </select></label>
      {limit<matches.length && <button type="button" onClick={()=>setLimit(limit+pageSize)}>다음 {Math.min(pageSize,matches.length-limit)}개 더 보기</button>}
      {onSelect && matches.some(entry=>entry.position) && <button type="button" onClick={()=>onSelect(matches)}>검색 결과 전체 위치 선택 ({matches.length}건)</button>}
      <div className="map-component-summary">
        <strong>{selected.title}</strong>
        <p>{[selected.group.label, cellLabel(selected.position), ...selected.details].join(' · ')}</p>
      </div>
      {selected.position ? <div className="ui-action-row">
        <button type="button" onClick={() => onLocate(selected)}>지도에서 보기</button>
        {onToggle && <button type="button" onClick={()=>onToggle(selected.position)}>이 칸 선택·해제</button>}
        {onInspect && <ActionButton reasons={[cellDirty && '셀 입력을 먼저 검증하거나 취소하세요.']}
          onClick={() => onInspect(selected)}>{selected.billboardId ? '빌보드 편집 열기' : '해당 셀 조회'}</ActionButton>}
      </div> : <p>연결 대상과 맵 좌표를 확인하세요.</p>}
    </>}
  </fieldset>;
}
