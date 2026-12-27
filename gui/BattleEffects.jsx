import React from 'react';

const MOVE = 'move';
const SUPPORT = 'support';
const AREA = 'area';
const CLASSIC = 'classic';
const designs = [[CLASSIC,'기존'],['spectral','r3 · 채택']];
const modes=[[MOVE,'이동'],['attack','일반 공격'],['physical','물리 스킬'],['magic','마법 공격'],[SUPPORT,'회복·지원'],[AREA,'광역 공격']];

function selectionHint({placing, mode, design}) {
  if (placing) return '배치할 빈 칸을 누르세요.';
  if (mode === MOVE) return '이동할 칸을 누르면 경로와 도착 후 사거리가 표시됩니다.';
  if (mode === AREA && design !== CLASSIC) return '보라색 범위에서 피해 중심을 선택하세요.';
  return '전장이나 아래 목록에서 대상을 선택하세요.';
}

export default function BattleEffects({preview,selected,configure,select,ready}){
  const {settings:s,choices,current,message}=preview;
  const units=choices.map(({id,name})=>[id,name]);
  const option=(label,id,items,numeric=false)=><label className="battlefield-select">{label}
    <select value={s[id]} onChange={e=>configure({[id]:numeric?Number(e.target.value):e.target.value})}>
      {items.map(([value,name])=><option key={value} value={value}>{name}</option>)}
    </select></label>;
  const number=(id,label,min,max)=><label>{label}
    <input type="number" value={s[id]} min={min} max={max} onChange={e=>configure({[id]:Math.max(min,Math.min(max,Math.round(Number(e.target.value))))})}/></label>;
  return <fieldset className="fx-preview" disabled={!ready}>
    <legend>이펙트 비교</legend>
    <div className="fx-grid">
      {designs.map(([id,name])=><button type="button" key={id} aria-pressed={s.design===id} onClick={()=>configure({design:id})}>{name}</button>)}
    </div>
    <div className="fx-grid">
      {option('행동자','actor',[['player','플레이어'],...units.slice(1)])}
      {option('행동','mode',modes)}
    </div>
    <div className="fx-numbers">
      {s.mode===MOVE && number('steps','이동력',1,20)}
      {number('min','최소 사거리',s.mode===SUPPORT?0:1,s.max)}
      {number('max','최대 사거리',Math.max(1,s.min),30)}
    </div>
    <p className="fx-note">검수용 거리입니다. 실제 전투 판정과 다를 수 있습니다.</p>
    <p>{selectionHint(s)}</p>
    <div className="fx-grid">
      {!s.placing && s.mode!==MOVE && choices.filter(u=>u.enabled).map(({id,name})=><button type="button" key={id} aria-pressed={selected===id} onClick={()=>select(id)}>{name}</button>)}
      <button type="button" disabled={!current} onClick={()=>select(null)}>선택 해제</button>
    </div>
    <p role="status" className="fx-status">{message}</p>
    <details><summary>배치와 체급</summary>
      <div className="fx-grid">
        {option('배치','layout',[['spread','분산'],['packed','밀집']])}
        {option('거인 체급','size',[['large','대형'],['huge','초대형']])}
      </div>
      {option('수동 배치','placing',[['','대상 지정 안 함'],...units])}
    </details>
    <details><summary>표시와 재생</summary>
      <fieldset disabled={s.design===CLASSIC}>
        <legend>통합 시안</legend>
        <div className="fx-grid">{[['range','범위'],['rings','선택 링'],['marker','머리 마커'],['glow','명암 변화']].map(([id,name])=>
          <label key={id}><input type="checkbox" checked={s[id]} onChange={e=>configure({[id]:e.target.checked})}/>{name}</label>)}</div>
        {option('이펙트 재생 속도','speed',[[0,'정지'],[0.5,'0.5배'],[1,'기본 속도'],[2,'2배']],true)}
      </fieldset>
    </details>
  </fieldset>;
}
