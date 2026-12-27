import {generationStatus} from "./generationIds.mjs";
import {receiptState} from "./proposalReceiptStatus.mjs";
import React, {useEffect,useRef,useState} from "react";
import {untilAborted} from "./managementCommand.js";
import {priorityReceiptState, PRIORITY_REQUEST_PREFIX, priorityReceiptNotice, verifyPriorityTarget, matchesPriorityReceipt, priorityActionNames} from "./verifyPriorityTarget.mjs";
import {ReviewLayout,ReviewActions} from "./ReviewLayout.jsx";

const SUBMITTING_STEP = "submitting";
const VERIFIED_EXECUTOR = "verified";

function PriorityTicketSummary({id, ticket}) {
  const identity = ticket.executor_identity === VERIFIED_EXECUTOR ? "확인" : "미확인";
  return <p>{id} · 관측 순번 {ticket.queue_position} / {ticket.queue_count} · 대기 사유 {ticket.wait_reason || "확인 중"} · 실행기 신원 {identity}</p>;
}

export default function QueuePriority({step, call}) {
  const service = step.generator;
  const id = step.source_job_id;
  if (step.state !== SUBMITTING_STEP || step.source_state !== generationStatus.queued || !id) return "—";

  async function verifyTarget() {
    const receipt = await call(priorityActionNames.serviceReceipt, {service, request_id:step.request_id});
    if (receipt.state !== receiptState.accepted || receipt.service !== service ||
        receipt.request_id !== step.request_id || receipt.job_id !== id) {
      throw new Error("접수된 작업이 변경되었습니다. 대기열을 다시 조회하세요.");
    }
  }

  return <JobPriority key={service+"/"+id} service={service} id={id} call={call} verifyTarget={verifyTarget}/>;
}

export function JobPriority({service,id,call,verifyTarget,inline=false,disabled=false,onInteractionChange}) {
  const [review, setReview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [uncertain,setUncertain]=useState(null);
  const previewRequest=useRef(null),interactionPending=useRef(false);
  const mounted=useRef(true);
  const triggerRef=useRef(null),reviewRef=useRef(null),noticeRef=useRef(null),restoreFocus=useRef(false);
  useEffect(()=>{mounted.current=true;return ()=>{mounted.current=false;previewRequest.current?.abort();};},[]);
  useEffect(()=>{onInteractionChange?.(busy || Boolean(review));return ()=>onInteractionChange?.(false);},[busy,review,onInteractionChange]);
  useEffect(()=>{if(!busy && restoreFocus.current){restoreFocus.current=false;if(document.activeElement===document.body || document.activeElement===triggerRef.current)(review ? reviewRef : uncertain ? noticeRef : triggerRef).current?.focus();}},[busy,review,uncertain]);
  function startPreview(){if(interactionPending.current || uncertain)return;restoreFocus.current=document.activeElement===triggerRef.current;run(preview);}
  function cancelReview(){if(interactionPending.current)return;restoreFocus.current=Boolean(reviewRef.current?.contains(document.activeElement));setReview(null);}
  function startSubmit(){if(interactionPending.current)return;restoreFocus.current=Boolean(reviewRef.current?.contains(document.activeElement));run(submit);}
  function startReceiptCheck(event){if(interactionPending.current)return;restoreFocus.current=document.activeElement===event.currentTarget;run(checkReceipt);}
  async function preview() {
    const controller=new AbortController();previewRequest.current=controller;let timedOut=false;
    const timer=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    try {
    await untilAborted(Promise.resolve().then(()=>verifyTarget?.()),controller.signal);
    const ticket = await untilAborted(call(priorityActionNames.preview, {service,id}),controller.signal);
    if (ticket.service !== service || ticket.job_id !== id || !/^[a-f0-9]{64}$/.test(ticket.ticket_revision) ||
        !Number.isInteger(ticket.queue_position) || !Number.isInteger(ticket.queue_count) ||
        ticket.queue_position < 1 || ticket.queue_position > ticket.queue_count) {
      throw new Error("대기 티켓을 확인할 수 없습니다.");
    }
    const bytes = new TextEncoder().encode([service,id,ticket.ticket_revision].join("\0"));
    const digest = new Uint8Array(await untilAborted(crypto.subtle.digest("SHA-256",bytes),controller.signal));
    const request_id = PRIORITY_REQUEST_PREFIX + Array.from(digest, n => n.toString(16).padStart(2,"0")).join("");
    const payload = {service,id,request_id,ticket_revision:ticket.ticket_revision};
    const receipt = await untilAborted(call(priorityActionNames.receipt,{request_id}),controller.signal);
    if (receipt.state !== priorityReceiptState.notFound) {
      if (!matchesPriorityReceipt(receipt,service,id,payload))
        throw new Error("기존 접수 기록이 검토 대상과 일치하지 않습니다.");
      setUncertain(payload);
      setNotice((receipt.state===priorityReceiptState.completed ? "기존 순서 변경 접수 완료" : "기존 접수 결과 확인 중 · 재접수하지 마세요")+" · "+request_id);
      return;
    }
    setReview({ticket, payload});
    } catch(error){if(timedOut)throw new Error("우선 실행 검토 조회 시간이 초과됐습니다. 다시 확인하세요.");throw error;}
    finally{clearTimeout(timer);if(previewRequest.current===controller)previewRequest.current=null;}
  }

  async function submit() {
    const {payload} = review;
    const controller=new AbortController();previewRequest.current=controller;
    try {
      await verifyPriorityTarget(verifyTarget,controller);
    } catch(error){if(previewRequest.current===controller)previewRequest.current=null;throw error;}
    setReview(null);
    const timer=setTimeout(()=>controller.abort(),30000);
    try {
      const receipt = await untilAborted(call(priorityActionNames.submit,payload),controller.signal);
      if (receipt?.state !== priorityReceiptState.completed || !matchesPriorityReceipt(receipt,service,id,payload)) {
        throw new Error();
      }
      const message = await priorityReceiptNotice(payload, () => call(priorityActionNames.preview, {service,id}), controller.signal);
      if(mounted.current)setNotice(message);
    } catch {
      if(mounted.current){setUncertain(payload);setNotice("접수 결과를 확인할 수 없습니다. 접수 기록과 대기열을 확인하세요 · " + payload.request_id);}
    } finally {clearTimeout(timer);if(previewRequest.current===controller)previewRequest.current=null;}
  }

  async function checkReceipt(){
    const controller=new AbortController();previewRequest.current=controller;
    const timer=setTimeout(()=>controller.abort(),30000);
    try{
      const receipt=await untilAborted(call(priorityActionNames.receipt,{request_id:uncertain.request_id}),controller.signal);
      if(receipt?.state===priorityReceiptState.notFound)setNotice("아직 접수 기록이 없습니다. 재접수하지 말고 기록과 대기열을 다시 확인하세요 · "+uncertain.request_id);
      else if(!matchesPriorityReceipt(receipt,service,id,uncertain)) throw new Error("접수 기록이 검토 대상과 일치하지 않습니다.");
      else if(receipt.state === priorityReceiptState.completed) {
        const message = await priorityReceiptNotice(uncertain, () => call(priorityActionNames.preview, {service,id}), controller.signal);
        if(mounted.current){setNotice(message);setUncertain(null);}
      } else setNotice("접수 결과 확인 중 · 재접수하지 마세요 · "+uncertain.request_id);
    }catch(error){if(mounted.current)setNotice("접수 기록을 확인하지 못했습니다. 다시 조회하세요 · "+uncertain.request_id);}
    finally{clearTimeout(timer);if(previewRequest.current===controller)previewRequest.current=null;}
  }

  async function run(action) {
    if(interactionPending.current)return;
    interactionPending.current=true;
    setBusy(true);
    setNotice("");
    try { await action(); }
    catch (error) { if(mounted.current)setNotice(error.message); }
    finally { interactionPending.current=false;if(mounted.current)setBusy(false); }
  }

  if(inline) return <>
    <button ref={triggerRef} className="history-action-priority" type="button" disabled={disabled || busy || uncertain || Boolean(review)} onClick={startPreview}>우선 실행 검토</button>
    {review && <ReviewLayout ref={reviewRef} label="우선 실행 검토" className="history-action-detail"><PriorityTicketSummary id={id} ticket={review.ticket}/>
      <ReviewActions><button type="button" disabled={disabled || busy} onClick={startSubmit}>대기열 맨 앞으로 이동</button>
      <button type="button" disabled={disabled || busy} onClick={cancelReview}>취소</button></ReviewActions></ReviewLayout>}
    {(busy || notice) && <p ref={noticeRef} tabIndex={-1} className="history-action-detail queue-priority-notice" role="status">{busy ? "우선 실행 요청을 확인하고 있습니다." : notice}</p>}
    {uncertain && <div className="history-action-detail"><button type="button" disabled={busy} onClick={startReceiptCheck}>접수 기록 다시 확인</button></div>}
  </>;

  return <>{review ? <ReviewLayout ref={reviewRef} label="우선 실행 검토">
    <PriorityTicketSummary id={id} ticket={review.ticket}/>
    <ReviewActions><button type="button" disabled={busy} onClick={startSubmit}>대기열 맨 앞으로 이동</button>
    <button type="button" disabled={busy} onClick={cancelReview}>취소</button></ReviewActions>
  </ReviewLayout> : <button ref={triggerRef} type="button" disabled={busy || uncertain} onClick={startPreview}>우선 실행 검토</button>}
    <p ref={noticeRef} tabIndex={-1} className="queue-priority-notice" role="status">{busy ? "우선 실행 요청을 확인하고 있습니다." : notice}</p>
    {uncertain && <button type="button" disabled={busy} onClick={startReceiptCheck}>접수 기록 다시 확인</button>}
  </>;
}
