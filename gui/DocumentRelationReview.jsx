import React, {useState} from "react";
import {managementCommand} from "./managementCommand.js";
import {requestErrorMessage} from "./requestError.mjs";

const labels = {queued:"추출 대기",failed:"추출 실패",no_relation:"관계 없음",pending:"승인 대기",approved:"승인",rejected:"기각",recheck:"재검토 필요"};

export default function DocumentRelationReview(){
  const [page,setPage]=useState(null), [offset,setOffset]=useState(0);
  const [error,setError]=useState(""), [busy,setBusy]=useState(false);
  async function run(nextOffset,action,id){
    setBusy(true);
    setError("");
    try {
      if(action) await managementCommand("hermes-agent","hermes-relation-"+action,{id});
      const result=await managementCommand("hermes-agent","hermes-relation-list",{offset:nextOffset});
      setPage(result);
      setOffset(nextOffset);
    } catch(problem){setError(requestErrorMessage(problem));}
    finally{setBusy(false);}
  }
  return <section aria-label="세계관 규칙 관계 검토"><h2>세계관 규칙 관계 검토</h2>
    <button disabled={busy} onClick={()=>run(0)}>검토 목록 조회</button>
    {error && <p role="alert">{error}</p>}
    {page?.items.length===0 && <p>검토 기록이 없습니다.</p>}
    {page?.items.map(row=><article key={row.id}>
      <h3>{row.path} · {row.line}행</h3>
      <p>{labels[row.status]} · {row.model}</p>
      <p>원문 판본 <code>{row.revision}</code></p>
      <blockquote>{row.source}</blockquote>
      {row.suggestion && <p>{row.suggestion.rule} · {row.suggestion.rule_path} · <q>{row.suggestion.citation}</q></p>}
      {row.history.map((event,index)=><p key={index}>{event.recorded_at} UTC · {labels[event.status]}</p>)}
      {row.error && <p>{row.error}</p>}
      {row.status==="pending" && <><button disabled={busy} onClick={()=>run(offset,"approve",row.id)}>승인</button>
        <button disabled={busy} onClick={()=>run(offset,"reject",row.id)}>기각</button></>}
      {(["queued","failed"].includes(row.status) || row.can_retry) && <button disabled={busy} onClick={()=>run(offset,"retry",row.id)}>관계 추출 재시도</button>}
    </article>)}
    {offset>0 && <button disabled={busy} onClick={()=>run(Math.max(0,offset-20))}>이전</button>}
    {page?.next_offset!=null && <button disabled={busy} onClick={()=>run(page.next_offset)}>다음</button>}
  </section>;
}
