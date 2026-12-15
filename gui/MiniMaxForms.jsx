import React,{useCallback,useEffect,useId,useRef,useState} from 'react';
import {managementCommand,untilAborted} from './managementCommand.js';
import ReferenceImageInput from './ReferenceImageInput.jsx';
import SeedInput from './SeedInput.jsx';
import {referencePng} from './videoInputs.js';
import {formStateLabel} from './minimaxFormState.mjs';

const formError=(problem,fallback)=>problem?.name==='AbortError' ? '요청 시간이 초과됐습니다.' : problem instanceof TypeError ? '서버에 연결할 수 없습니다. 연결 상태를 확인하세요.' : (problem?.message || fallback);

function ImageFields({selected,size,setSize,references,setReferences,setReferenceChecking,busy}){
  const referenceOrderId=useId();
  return <><label>이미지 크기<select value={size} onChange={event=>setSize(event.target.value)}><option value="832x480">832×480</option><option value="512x512">512×512</option><option value="1024x1024">1024×1024</option><option value="1216x1216">1216×1216</option><option value="1536x1536">1536×1536</option>{!['832x480','512x512','1024x1024','1216x1216','1536x1536'].includes(selected.request.width+'x'+selected.request.height) && <option value={selected.request.width+'x'+selected.request.height}>{selected.request.width}×{selected.request.height} · 저장된 설정</option>}</select></label>
    <p>참조 PNG (최대 2장)</p>{[0,1].map(index=><ReferenceImageInput key={index} label={'참조 이미지 '+(index+1)} source={references[index]} accept="image/png" maxBytes={3000000} disabled={busy || (index===1 && !references[0])} describedBy={index===1 && !references[0] ? referenceOrderId : undefined} onCheckingChange={value=>setReferenceChecking(previous=>{const next=[...previous];next[index]=value;return next;})} onChange={value=>setReferences(previous=>{const next=[...previous];next[index]=value;if(index===0 && !value)next[1]=null;return next;})}/>)}
    {!references[0] && <p id={referenceOrderId}>두 번째 참조를 추가하려면 먼저 첫 번째 참조를 선택하세요.</p>}
  </>;
}

function imageBase64(file){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=()=>reject(new Error('참조 이미지를 읽을 수 없습니다.'));reader.readAsDataURL(file);});}

function VideoFields({selected,file,setFile,setChecking,busy,size,setSize}){
  return <><label>영상 크기<select value={size} onChange={event=>setSize(event.target.value)}><option value="1024x1024">1024 × 1024 · 정식 지원</option><option value="1024x768">1024 × 768 · 정식 지원</option><option value="1344x768">1344×768 · 가로</option><option value="1280x1024">1280×1024 · 정식 지원</option><option value="1280x1280">1280 × 1280 · 정식 지원</option><option value="1920x1088">1920×1088 · 실험</option><option value="512x768">512 × 768 · 정식 지원</option><option value="768x1024">768 × 1024 · 실험</option><option value="768x1344">768×1344 · 세로</option><option value="768x768">768×768 · 정사각형 · 정식 지원</option>{!['1024x1024','1024x768','1344x768','1280x1024','1280x1280','1920x1088','768x1344','768x1024','512x768','768x768'].includes(size) && <option value={size}>{size.replace('x','×')} · 기존 설정</option>}</select></label><ReferenceImageInput label="첫 프레임 이미지 변경" source={file} onCheckingChange={setChecking} onChange={setFile} disabled={busy}/><p>저장된 참조 이미지: {selected.request.images?.length ? '첨부됨' : '첨부 필요'}{file && ' · 새 이미지 선택됨'}</p></>;
}

const editors={"minimax-h3-image":ImageFields,"minimax-h3-i2v":VideoFields};

export default function MiniMaxForms({session,initialFormId=''}) {
  const busyId=useId(),checkingId=useId();
  const [selected,setSelected]=useState(null),[prompt,setPrompt]=useState('');
  const [seed,setSeed]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false);
  const [size,setSize]=useState('1024x1024'),[file,setFile]=useState(null),[checking,setChecking]=useState(false);
  const [references,setReferences]=useState([null,null]),[referenceChecking,setReferenceChecking]=useState([false,false]);
  const active=useRef(true), controller=useRef(null), operation=useRef(false);
  const call=useCallback(async(command,payload)=>{
    const current=new AbortController();controller.current=current;
    const timeout=setTimeout(()=>current.abort(),30000);
    try{return await untilAborted(managementCommand('hermes-agent',command,payload,{signal:current.signal}),current.signal);}
    finally{clearTimeout(timeout);if(controller.current===current)controller.current=null;}
  },[]);
  useEffect(()=>{active.current=true;return()=>{active.current=false;controller.current?.abort();};},[]);
  async function open(form_id){
    if(operation.current)return;operation.current=true;setBusy(true);setError('');setNotice('');
    try{const result=await call('hermes-minimax-form-read',{session_id:session,form_id});if(result?.session_id!==session || result?.form_id!==form_id || !Number.isInteger(result?.revision) || !result?.request || typeof result.request.prompt!=='string')throw Error('선택한 폼의 입력을 확인할 수 없습니다.');if(active.current){setSelected(result);setPrompt(result.request.prompt);setSeed(String(result.request.seed ?? ''));setSize(result.request.width+'x'+result.request.height);setFile(null);setReferences([0,1].map(i=>result.request.images?.[i] ? 'data:image/png;base64,'+result.request.images[i] : null));}}
    catch(problem){if(active.current)setError(formError(problem,'폼을 불러오지 못했습니다. 다시 조회하세요.'));}
    finally{operation.current=false;if(active.current)setBusy(false);}
  }
  useEffect(()=>{if(initialFormId && /^[a-f0-9]{32}$/.test(initialFormId))open(initialFormId);},[initialFormId]);
  async function save(event){
    event.preventDefault();if(operation.current || !selected || selected.state!=='editing')return;
    const number=Number(seed), max=selected.service==='minimax-h3-i2v'?2147483647:4294967295;
    if(checking || referenceChecking.some(Boolean) || seed==='' || !prompt.trim() || !Number.isInteger(number) || number<0 || number>max){setError('프롬프트, 이미지 확인 상태와 시드를 확인하세요.');return;}
    operation.current=true;setBusy(true);setError('');setNotice('');
    try{
      const request={...selected.request,prompt:prompt.trim(),seed:number};
      if(request.prompt!==selected.request.prompt)delete request.expected_prompt_sha256;
      if(selected.service==='minimax-h3-image'){
        const allowed=['832x480','512x512','1024x1024','1216x1216','1536x1536',selected.request.width+'x'+selected.request.height];
        if(!allowed.includes(size))throw Error('이미지 크기를 다시 확인하세요.');
        [request.width,request.height]=size.split('x').map(Number);
        request.images=await Promise.all(references.filter(Boolean).map(value=>typeof value==='string' ? value.split(',')[1] : imageBase64(value)));
        if(!active.current)return;
      }
      if(selected.service==='minimax-h3-i2v'){
        if(!['1024x1024','1024x768','1344x768','1280x1024','1280x1280','1920x1088','768x1344','768x1024','512x768','768x768'].includes(size))throw Error('지원되는 영상 크기를 선택하세요.');
        const [width,height]=size.split('x').map(Number);
        if(!file && selected.request.images?.length && (width!==selected.request.width || height!==selected.request.height))throw Error('영상 크기를 변경하려면 첫 프레임 이미지를 다시 선택하세요.');
        request.width=width;request.height=height;
        if(file){request.images=[await referencePng(file,width,height)];if(!active.current)return;}
      }
      const result=await call('hermes-minimax-form-save',{session_id:session,form_id:selected.form_id,revision:selected.revision,request});
      if(result?.session_id!==session || result?.form_id!==selected.form_id || result?.revision!==selected.revision+1 || !result?.request)throw Error('저장 결과가 선택한 폼과 일치하지 않습니다.');
      if(active.current){setSelected(result);setPrompt(result.request.prompt);setSeed(String(result.request.seed ?? ''));setSize(result.request.width+'x'+result.request.height);setFile(null);setReferences([0,1].map(i=>result.request.images?.[i] ? 'data:image/png;base64,'+result.request.images[i] : null));setNotice('폼을 저장했습니다.');}
    }
    catch(problem){if(active.current)setError(formError(problem,'저장 결과를 확인할 수 없습니다.')+' 최신 폼을 다시 불러와 확인하세요.');}
    finally{operation.current=false;if(active.current)setBusy(false);}
  }
  const seedMax=selected?.service==='minimax-h3-i2v'?2147483647:4294967295;
  const invalidSeed=seed.trim()==='' || !Number.isInteger(Number(seed)) || Number(seed)<0 || Number(seed)>seedMax;
  const dirty=selected && (prompt!==selected.request.prompt || seed!==String(selected.request.seed ?? '') ||
    (size!==selected.request.width+'x'+selected.request.height) || (selected.service==='minimax-h3-image' && references.some((value,i)=>value!== (selected.request.images?.[i] ? 'data:image/png;base64,'+selected.request.images[i] : null))) || !!file);
  const Fields=selected && Object.hasOwn(editors,selected.service) && editors[selected.service];
  return <section className="minimax-review" aria-label="저장된 접수폼">
    <p>폼 ID · <code>{initialFormId}</code></p>
    {busy && !selected && <p role="status">접수폼 조회 중…</p>}
    {error && <div role="alert">{error} <button type="button" disabled={busy} onClick={()=>open(initialFormId)}>다시 조회</button></div>}
    {notice && <p role="status">{notice}</p>}
    {selected && !Fields && <p role="alert">지원되지 않는 생성기입니다. {selected.service}</p>}
    {Fields && <><h3>MiniMax {selected.service==='minimax-h3-image'?'이미지':'영상'} 접수폼 · v{selected.revision}</h3>
      <p>{formStateLabel(selected.state,selected.receipt_state)}{selected.job_id && <> · 작업 <code>{selected.job_id}</code></>}</p>
      {selected.state!=='editing' ? <dl className="minimax-snapshot">
        <dt>프롬프트</dt><dd>{selected.request.prompt}</dd>
        <dt>크기</dt><dd>{selected.request.width}×{selected.request.height}</dd>
        <dt>시드</dt><dd>{selected.request.seed ?? '미지정'}</dd>
        <dt>스텝</dt><dd>{selected.request.steps}</dd>
        {selected.service==='minimax-h3-image' && <><dt>샘플러</dt><dd>{selected.request.sampler==='lcm' ? 'LCM · 실험' : selected.request.sampler==='euler' ? 'Euler' : '작업 이력에서 확인'}</dd></>}
        {selected.service==='minimax-h3-i2v' && <><dt>프레임</dt><dd>{selected.request.frames}</dd></>}<dt>참조 이미지</dt><dd>{selected.request.images?.length || 0}장</dd>
      </dl> : <form onSubmit={save}>
      {dirty && <p role="status">저장하지 않은 수정 내용이 있습니다. 대화로 접수하기 전에 폼 수정 저장을 눌러 주세요.</p>}
      <fieldset disabled={busy || selected.state!=='editing'} aria-describedby={busy ? busyId : undefined}><label>프롬프트<textarea required maxLength={8000} value={prompt} onChange={event=>setPrompt(event.target.value)}/></label>
      <SeedInput value={seed} max={seedMax} error={invalidSeed ? `0~${seedMax}의 정수를 입력하세요.` : ""} onChange={setSeed}/>
      <Fields {...{selected,size,setSize,file,setFile,setChecking,busy,references,setReferences,setReferenceChecking}}/>
      <p>설정: {selected.request.steps}스텝{selected.service==='minimax-h3-image' && ' · 샘플러 LCM · 기본 · 실험'}{selected.request.frames && ' · '+selected.request.frames+'프레임'}{selected.service==='minimax-h3-i2v' && ' · '+size.replace('x','×')}</p>
      <button type="submit" disabled={checking || referenceChecking.some(Boolean)} aria-describedby={checking || referenceChecking.some(Boolean) ? checkingId : undefined}>{checking || referenceChecking.some(Boolean)?'이미지 확인 중':'폼 수정 저장'}</button></fieldset>
      {busy && <p id={busyId} role="status">접수폼 요청을 처리하고 있습니다. 완료 후 수정할 수 있습니다.</p>}
      {(checking || referenceChecking.some(Boolean)) && <p id={checkingId} role="status">이미지 확인이 끝난 뒤 폼을 저장할 수 있습니다.</p>}
      </form>}</>}
  </section>;
}
