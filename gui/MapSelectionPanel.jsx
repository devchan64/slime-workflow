import React,{useCallback,useLayoutEffect,useState} from 'react';
import MapBatchEditor from './MapBatchEditor.jsx';
import MapComponents from './MapComponents.jsx';
import {selectCells,cellKey} from './mapBatch.mjs';

const Components = React.memo(MapComponents);

// 좌표를 계속 추가해도 지도 전체와 초안 도구를 다시 렌더링하지 않는다.
export default function MapSelectionPanel({
  view,entries,field,overlay,active,onMode,busy,dirty,source,draft,feedback,
  comparison,onCompare,onRestore,onLoad,onApply,onLocate,onInspect,
}){
  const [selection,setSelection]=useState([]);
  const canSelect=field && !!view.select;
  const togglePosition=useCallback(point=>{
    setSelection(previous=>selectCells(previous,point,false));
    onMode(true);
  },[onMode]);
  const selectResults=useCallback(items=>{
    const points=new Map();
    for(const {position} of items)if(position)points.set(cellKey(position),position);
    setSelection([...points.values()]);
    onMode(true);
  },[onMode]);

  useLayoutEffect(()=>{
    if(!active || !canSelect)return;
    return view.select(overlay.current,selection,(point,extend)=>{
      if(!busy && !comparison)setSelection(previous=>selectCells(previous,point,extend));
    });
  },[view,active,canSelect,overlay,selection,busy,comparison]);

  return <>
    {canSelect && <label className="map-batch-toggle">
      <input type="checkbox" checked={active} disabled={busy || !!comparison}
        onChange={event=>onMode(event.target.checked)}/> 다중 선택 모드
    </label>}
    {comparison && <section className="map-batch">
      <strong role="status">벽면 {comparison.count}칸 비교 중 · {comparison.texture}</strong>
      <p>화면에만 적용했습니다. 편집하려면 원래 벽면으로 돌아가세요.</p>
      <button type="button" onClick={onRestore}>원래 벽면 보기</button>
    </section>}
    {active && <div hidden={!!comparison}>
      <MapBatchEditor wallKeys={view.wallKeys} onCompare={texture=>onCompare(texture,selection)}
        selection={selection} source={source} draft={draft} busy={busy} dirty={dirty}
        feedback={feedback} onLoad={onLoad} onClear={()=>setSelection([])} onApply={onApply}/>
    </div>}
    <Components entries={entries} onToggle={canSelect ? togglePosition : null}
      onSelect={canSelect ? selectResults : null} comparing={!!comparison} busy={busy}
      cellDirty={dirty} onLocate={onLocate} onInspect={field ? onInspect : null}/>
  </>;
}
