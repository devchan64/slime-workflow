import React,{useEffect,useRef,useState} from "react";
import ClipboardCopyButton from "./ClipboardCopyButton.jsx";
import {writeClipboardText} from "./clipboardWrite.mjs";

const copyState = Object.freeze({copied:'copied', fallback:'fallback'});

export default function CopyTextButton({value,label,buttonLabel}){
  const [state,setState]=useState(""),current=useRef(value),fallback=useRef(null),closeButton=useRef(null),button=useRef(null),request=useRef(0),timer=useRef(null);
  current.current=value;
  useEffect(()=>{
    const restore=document.activeElement===fallback.current || document.activeElement===closeButton.current;
    request.current++;setState("");clearTimeout(timer.current);
    if(restore)requestAnimationFrame(()=>{if(document.activeElement===document.body)button.current?.focus();});
  },[value]);
  useEffect(()=>()=>{request.current++;clearTimeout(timer.current);},[]);
  function focusFallback(){if(fallback.current && (document.activeElement===document.body || document.activeElement===button.current)){fallback.current.focus();fallback.current.select();}}
  useEffect(()=>{if(state===copyState.fallback)focusFallback();},[state]);
  async function copy(){
    const sequence=++request.current;
    clearTimeout(timer.current);
    const isCurrent = () => current.current === value && request.current === sequence;
    try {
      await writeClipboardText(value);
      if (!isCurrent()) return;
      setState(copyState.copied);
      timer.current = setTimeout(() => setState(""), 3000);
    } catch {
      if (!isCurrent()) return;
      setState(copyState.fallback);
      focusFallback();
    }
  }
  function closeFallback(event){
    const restore=document.activeElement===event.currentTarget;
    request.current++;clearTimeout(timer.current);setState("");
    if(restore)requestAnimationFrame(()=>{if(document.activeElement===document.body)button.current?.focus();});
  }
  return <span className="message-copy"><ClipboardCopyButton ref={button} label={label} title={buttonLabel} onClick={copy}/><span role="status">{state===copyState.copied ? "복사했습니다." : state===copyState.fallback ? "클립보드 복사 여부를 확인하지 못했습니다. 아래 내용에서 복사 단축키를 사용하세요." : ""}</span>{state===copyState.fallback && <><button ref={closeButton} type="button" onClick={closeFallback}>선택 닫기</button><textarea ref={fallback} readOnly aria-label={label+"용 선택 내용"} value={value} onFocus={event=>event.currentTarget.select()}/></>}</span>;
}
