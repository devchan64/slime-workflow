import React,{useEffect,useId,useRef,useState} from 'react';
import GalleryIconButton from './GalleryIconButton.jsx';
import {managementCommand} from './managementCommand.js';

const QUEUE_CANCEL_TIMEOUT_MS=30000;

function PendingItem({item,index,session,refresh,focusConversation}){
  const key=`hermes-queue-edit:${session}:${item.request_id}`;
  const [draft,setDraft]=useState(()=>{try{return JSON.parse(sessionStorage.getItem(key)) || null;}catch{return null;}});
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const [cancelTarget,setCancelTarget]=useState(null),[cancelled,setCancelled]=useState(false);
  const cancelReviewId=useId();
  const cancelTriggerRef=useRef(null),keepRequestRef=useRef(null),cancelReviewRef=useRef(null);
  const mutationInFlightRef=useRef(false),cancelControllerRef=useRef(null);
  const owned=Boolean(draft?.token && item.edit_token===draft.token);
  const canCancelRequest=item.state==='queued' && !item.edit_token && Number.isInteger(item.revision) && item.revision>0;
  const cancelTargetIsCurrent=canCancelRequest && cancelTarget?.request_id===item.request_id && cancelTarget.revision===item.revision;
  useEffect(()=>{if(cancelTarget)keepRequestRef.current?.focus();},[cancelTarget]);
  useEffect(()=>()=>cancelControllerRef.current?.abort(),[]);
  function remember(value){setDraft(value);if(value)sessionStorage.setItem(key,JSON.stringify(value));else sessionStorage.removeItem(key);}
  async function send(action){
    if(mutationInFlightRef.current)return;
    mutationInFlightRef.current=true;setBusy(true);setError('');
    try{
      let current=draft;
      if(action==='begin' && !current){current={token:crypto.randomUUID().replaceAll('-',''),text:item.prompt};remember(current);}
      if(!current?.token)throw new Error('편집 소유권을 확인할 수 없습니다.');
      await managementCommand('hermes-agent','hermes-chat-queue-edit',{session_id:session,request_id:item.request_id,revision:item.revision,action,token:current.token,...(action==='save'?{prompt:current.text}:{})});
      if(action!=='begin')remember(null);
      refresh();
    }catch(problem){setError((problem.message || '편집 상태를 확인할 수 없습니다.')+' · 상태를 다시 확인하세요.');refresh();}
    finally{mutationInFlightRef.current=false;setBusy(false);}
  }
  function dismissCancelReview(){
    setCancelTarget(null);
    if(cancelTriggerRef.current)cancelTriggerRef.current.focus();
    else focusConversation();
  }
  async function cancelQueuedRequest(){
    if(mutationInFlightRef.current || !cancelTargetIsCurrent || cancelled)return;
    mutationInFlightRef.current=true;setBusy(true);setError('');
    const cancelController=new AbortController();
    cancelControllerRef.current=cancelController;
    const cancelTimeout=setTimeout(()=>cancelController.abort(),QUEUE_CANCEL_TIMEOUT_MS);
    try{
      const cancelReceipt=await managementCommand('hermes-agent','hermes-chat-queue-update',{session_id:session,...cancelTarget,cancel:true},{signal:cancelController.signal});
      cancelController.signal.throwIfAborted();
      if(cancelReceipt?.request_id!==cancelTarget.request_id || cancelReceipt.revision!==cancelTarget.revision+1 || cancelReceipt.state!=='cancelled')throw new Error('취소 응답 불일치');
      if(cancelReviewRef.current?.contains(document.activeElement) || document.activeElement===document.body)focusConversation();
      setCancelled(true);
    }catch{
      if(cancelReviewRef.current)setError('대기 지시의 취소 결과를 확인하지 못했습니다. 새로 조회한 상태를 확인하세요.');
    }finally{
      clearTimeout(cancelTimeout);cancelControllerRef.current=null;mutationInFlightRef.current=false;
      if(cancelReviewRef.current){setBusy(false);refresh();}
    }
  }
  if(cancelled)return null;
  return <article className="message user conversation-pending-message">
    <b>나 · {item.edit_token?'수정 중 · 전송 보류':item.state==='dispatching'?'실행 준비 중':`대기 중 · ${index+1}번째`}</b>
    {owned ? <><textarea aria-label="대기 지시 수정" value={draft.text} onChange={event=>remember({...draft,text:event.target.value})}/><div className="chat-queue-actions"><button type="button" disabled={busy || !draft.text.trim() || draft.text.length>12000} onClick={()=>send('save')}>수정 저장 후 대기</button><button type="button" disabled={busy} onClick={()=>send('cancel')}>수정 취소</button></div></> : <>
      <p>{item.prompt}</p>
      {item.state==='queued' && !item.edit_token && <div className="chat-queue-actions">
        <button type="button" disabled={busy || Boolean(cancelTarget)} title={cancelTarget?'취소 확인을 먼저 마쳐 주세요.':undefined} onClick={()=>send('begin')}>대기 지시 수정</button>
        {canCancelRequest && <GalleryIconButton ref={cancelTriggerRef} icon="clear" label="대기 지시 취소" aria-expanded={Boolean(cancelTarget)} aria-controls={cancelTarget ? cancelReviewId : undefined} disabled={busy} onClick={()=>{
          if(cancelTarget){dismissCancelReview();return;}
          setError('');setCancelTarget({request_id:item.request_id,revision:item.revision});
        }}/>}
      </div>}
      {item.edit_token && <small>다른 화면에서 수정 중입니다.</small>}
    </>}
    {cancelTarget && <div ref={cancelReviewRef} id={cancelReviewId} role="group" aria-label="대기 지시 취소 확인" onKeyDown={event=>{if(event.key==='Escape' && !busy){event.preventDefault();dismissCancelReview();}}}>
      <p>{cancelTargetIsCurrent?'이 대기 지시를 취소할까요? 실행 중인 작업에는 영향이 없습니다.':'지시가 변경됐거나 실행 준비 중입니다. 이 확인에서는 취소할 수 없습니다.'}</p>
      <div className="chat-queue-actions">
        <button ref={keepRequestRef} type="button" disabled={busy} onClick={dismissCancelReview}>유지</button>
        <button type="button" disabled={busy || !cancelTargetIsCurrent} onClick={cancelQueuedRequest}>{busy?'취소 확인 중…':'대기 취소 확정'}</button>
      </div>
    </div>}
    {error && <p role="alert">{error}</p>}
  </article>;
}
export function ConversationPending({items,session,refresh,focusConversation}) {
  const pending=Array.isArray(items) ? items.filter(item=>item && ['queued','dispatching'].includes(item.state) && typeof item.prompt==='string') : [];
  if(!pending.length)return null;
  return <section aria-label="대화 대기 요청" className="conversation-pending">
    {pending.map((item,index)=><PendingItem key={item.request_id} {...{item,index,session,refresh,focusConversation}}/>)}
  </section>;
}
