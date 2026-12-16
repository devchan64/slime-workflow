import React,{useState} from "react";
import {managementCommand} from "./managementCommand.js";

const requestPaletteCommand = payload => managementCommand("map-assets","palette-editor",payload);
const paletteVersionLabel = record => record.id+" · v"+record.version;
const layerLabels = {billboard:"빌보드",terrain:"지형",ground:"지면",cliff:"절벽",decal:"지면 장식"};

export default function MapPaletteEditor({disabled}){
  const [catalog,setCatalog]=useState(null), [selected,setSelected]=useState("");
  const [usage,setUsage]=useState({}), [path,setPath]=useState(""), [target,setTarget]=useState("");
  const [changes,setChanges]=useState({}), [preview,setPreview]=useState(null);
  const [busy,setBusy]=useState(false), [error,setError]=useState(""), [notice,setNotice]=useState("");
  const records=catalog?.palettes??[];
  const source=records.find(item=>paletteVersionLabel(item)===selected);
  const versions=records.filter(item=>item.id===source?.id);
  const latest=Math.max(0,...versions.map(item=>item.version));
  const nextVersion=latest+1;
  const payload={id:source?.id,version:source?.version,generation:catalog?.generation,path,targetVersion:Number(target)};
  async function runCommand(callback){
    setBusy(true);setError("");setNotice("");
    try{await callback();}catch(problem){setError(problem.message);setPreview(null);}finally{setBusy(false);}
  }
  function clearSelection(){
    setSelected("");setUsage({});setPath("");setTarget("");setPreview(null);setChanges({});
  }
  async function loadCatalog(){
    clearSelection();setCatalog(await requestPaletteCommand({action:"list"}));
  }
  async function selectVersion(label){
    clearSelection();
    const item=records.find(record=>paletteVersionLabel(record)===label);
    if(!item)return;
    const result=await requestPaletteCommand({action:"usage",id:item.id,version:item.version,generation:catalog.generation});
    setUsage(result.usage);setSelected(label);
  }
  async function registerVersion(){
    const entries={...source.entries};
    for(const [key,value] of Object.entries(changes))entries[key]={...entries[key],textureKey:value.trim()};
    await requestPaletteCommand({action:"register",generation:catalog.generation,palette:{...source,version:nextVersion,entries}});
    setNotice("v"+nextVersion+" 등록 완료. 기존 맵은 이전 버전을 유지합니다.");
    await loadCatalog();
  }
  async function applyVersion(){
    await requestPaletteCommand({...payload,action:"apply",token:preview.token});
    setNotice(path+"에 v"+target+" 적용 완료. 열려 있는 지도는 다시 불러오세요.");
    await loadCatalog();
  }
  return <details><summary>타일·빌보드 팔레트 관리</summary>
    {disabled && <p>지도 편집을 마친 뒤 팔레트를 변경할 수 있습니다.</p>}
    <fieldset disabled={busy||disabled}><legend>공유 팔레트</legend>
      <button type="button" onClick={()=>runCommand(loadCatalog)}>목록 불러오기</button>
      {catalog && <label>기준 버전<select value={selected} onChange={event=>runCommand(()=>selectVersion(event.target.value))}>
        <option value="">팔레트 선택</option>{records.map(item=><option key={paletteVersionLabel(item)} value={paletteVersionLabel(item)}>
          {item.kind==="tile"?"타일":"빌보드"} · {paletteVersionLabel(item)}</option>)}</select></label>}
      {source && <>
        <p>항목 {Object.keys(source.entries).length}개 · 참조 맵 {Object.keys(usage).length}개</p>
        <details><summary>항목 확인 및 새 버전 등록</summary>
          <p>최신 버전에서 등록된 외형 키를 교체할 수 있습니다. 지형 판정은 유지됩니다.</p>
          <div style={{maxHeight:"22rem",overflow:"auto"}}>{Object.entries(source.entries).map(([name,item])=>
            <label key={name}>{layerLabels[item.layer??"billboard"]} · {name}
              <input value={changes[name]??item.textureKey??item.terrainId} readOnly={!item.textureKey||source.version!==latest}
                onChange={event=>{const next={...changes};if(event.target.value===item.textureKey)delete next[name];else next[name]=event.target.value;setChanges(next);setPreview(null);}}/>
            </label>)}</div>
          <button type="button" disabled={!Object.keys(changes).length||Object.values(changes).some(value=>!value.trim())}
            onClick={()=>runCommand(registerVersion)}>변경 {Object.keys(changes).length}건을 v{nextVersion}으로 등록</button>
        </details>
        <label>적용할 맵<select value={path} onChange={event=>{setPath(event.target.value);setPreview(null);}}>
          <option value="">맵 선택</option>{Object.keys(usage).sort().map(name=><option key={name}>{name}</option>)}</select></label>
        {path && <details><summary>선택한 맵의 항목별 사용량</summary><ul>{Object.entries(usage[path]).map(([key,count])=><li key={key}>{key} · {count}곳</li>)}</ul></details>}
        <label>적용 버전<select value={target} onChange={event=>{setTarget(event.target.value);setPreview(null);}}>
          <option value="">다른 버전 선택</option>{versions.filter(item=>item!==source).map(item=><option key={item.version} value={item.version}>v{item.version}</option>)}</select></label>
        <button type="button" disabled={!target||!path} onClick={()=>runCommand(async()=>setPreview(await requestPaletteCommand({...payload,action:"preview"})))}>변경 내용 확인</button>
        {preview && <><p>외형 변경 {preview.changes.length}건 · 이 맵만 v{target}으로 전환합니다.</p>
          <ol style={{maxHeight:"16rem",overflow:"auto"}}>{preview.changes.map((item,index)=><li key={index}>{item.id} {item.position?"("+item.position.column+", "+item.position.row+")":"맵 전체"} {item.before} → {item.after}</li>)}</ol>
          <button type="button" onClick={()=>runCommand(applyVersion)}>선택한 맵에 적용</button></>}
      </>}
    </fieldset><p role="status">{busy?"처리 중…":notice}</p>{error && <p role="alert">{error}</p>}
  </details>;
}
