import React,{useId} from "react";

export default function HistoryServiceSelect({service,options,urlForService}){
  const errorId=useId();
  return <>
    {!service && <p id={errorId} role="alert">지원하지 않는 생성기입니다. 이력을 조회할 생성기를 선택하세요.</p>}
    <label>생성기 <select value={service} aria-describedby={service ? undefined : errorId}
      onChange={event=>location.assign(urlForService(event.target.value))}>
      {!service && <option value="" disabled>생성기 선택</option>}
      {options.map(([id,label])=><option key={id} value={id}>{label}</option>)}
    </select></label>
  </>;
}
