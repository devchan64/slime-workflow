import React, {useState} from 'react';
import ActionButton from './ActionButton.jsx';
import {cellLabel, filterComponents} from './mapComponents.mjs';

export default function MapComponents({entries, onLocate, onInspect, cellDirty, busy}) {
  const [group, setGroup] = useState(null);
  const [query, setQuery] = useState('');
  const [key, setKey] = useState('');
  const groups = new Map();
  for (const entry of entries) groups.set(entry.group, (groups.get(entry.group) ?? 0) + 1);
  const matches = filterComponents(entries, group?.id, query);
  const selected = matches.find(entry => entry.key === key) ?? matches[0];
  return <fieldset className="map-components" disabled={busy}>
    <legend>맵 구성물</legend>
    <label>종류<select value={group?.id ?? ""} onChange={event => setGroup([...groups.keys()].find(item => item.id === event.target.value))}>
      <option value="">전체 ({entries.length})</option>
      {group && !groups.has(group) && <option value={group.id}>{group.label} (0)</option>}
      {[...groups].map(([name,count]) => <option key={name.id} value={name.id}>{name.label} ({count})</option>)}
    </select></label>
    <label>구성물 검색<input type="search" value={query} placeholder="이름, ID, 텍스처, 열,행"
      onChange={event => setQuery(event.target.value)}/></label>
    <p role="status">{busy ? '지도 처리 중입니다. 완료 후 선택하세요.' :
      matches.length ? `검색 결과 ${matches.length}개` : '일치하는 구성물이 없습니다. 종류나 검색어를 바꿔 보세요.'}</p>
    {selected && <>
      <label>검색 결과<select size={7} value={selected.key} onChange={event => setKey(event.target.value)}>
        {matches.map(entry => <option key={entry.key} value={entry.key}>{entry.group.label} · {entry.title} · {cellLabel(entry.position)}</option>)}
      </select></label>
      <strong>{selected.title}</strong>
      <p>{[selected.group.label, cellLabel(selected.position), ...selected.details].join(' · ')}</p>
      {selected.position ? <div className="ui-action-row">
        <button type="button" onClick={() => onLocate(selected)}>지도에서 보기</button>
        {onInspect && <ActionButton reasons={[cellDirty && '셀 입력을 먼저 검증하거나 취소하세요.']}
          onClick={() => onInspect(selected)}>{selected.billboardId ? '빌보드 편집 열기' : '해당 셀 조회'}</ActionButton>}
      </div> : <p>연결 대상과 맵 좌표를 확인하세요.</p>}
    </>}
  </fieldset>;
}
