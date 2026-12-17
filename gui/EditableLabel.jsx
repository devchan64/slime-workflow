import React,{useRef,useState} from "react";
import GalleryIconButton from "./GalleryIconButton.jsx";

export default function EditableLabel({value,custom,disabled,onSave}){
  const trigger=useRef(null);
  const [draft,setDraft]=useState(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  function close(){
    setDraft(null);
    setError("");
    requestAnimationFrame(()=>trigger.current?.querySelector("button")?.focus());
  }
  async function save(text){
    if(busy || disabled)return;
    setBusy(true);
    setError("");
    try{
      await onSave(text);
      close();
    }catch(problem){
      setError(problem.message || "라벨을 저장하지 못했습니다.");
    }finally{setBusy(false);}
  }
  if(draft===null)return <span ref={trigger} className="editable-label">
    <strong>{value}</strong>
    <GalleryIconButton icon="edit" label={value+" 라벨 변경"} disabled={disabled} onClick={()=>setDraft(value)}/>
  </span>;
  return <span className="editable-label" aria-busy={busy}>
    <input autoFocus aria-label="새 라벨" value={draft} maxLength={120} disabled={busy || disabled}
      onChange={e=>setDraft(e.target.value)} onKeyDown={e=>{
        if(e.nativeEvent.isComposing)return;
        if(e.key==="Escape"){e.preventDefault();close();}
        if(e.key==="Enter"){e.preventDefault();if(draft.trim())save(draft.trim());}
      }}/>
    <button type="button" disabled={busy || disabled || !draft.trim()} onClick={()=>save(draft.trim())}>{busy?"저장 중":"저장"}</button>
    <button type="button" disabled={busy} onClick={close}>취소</button>
    {custom && <button type="button" disabled={busy || disabled} onClick={()=>save("")}>기본값 복원</button>}
    {error && <small role="alert">{error}</small>}
  </span>;
}
