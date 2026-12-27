import { generationStatus } from './generationIds.mjs';
import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import {DecimalStepField} from './RatioField.jsx';
import JobIdentifier from './JobIdentifier.jsx';
import GeneratorSectionCard from './GeneratorSectionCard.jsx';
import guideIndex from '../generators/image/config/building-structures/review-index.json';
import {initialGrid,gridGeometry} from './buildingCandidateGrid.mjs';
import React,{useEffect,useState} from 'react';
import {managementCommand,untilAborted} from './managementCommand.js';
import {validGenerationJobId} from './generationJobId.mjs';
import {requestErrorMessage} from './requestError.mjs';

const EAST_ENTRANCE = "east";

export function SendBuildingReview({id,status}){
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[candidate,setCandidate]=useState(null);
  async function send(){if(busy)return;setBusy(true);setError('');try{const result=await managementCommand(managementServiceIds.minimaxH3Image,managementCommandIds.buildingReviewSend,{id});if(result?.id!==id || !/^[a-f0-9]{64}$/.test(result?.sha256 || ''))throw Error('임시 후보를 확인할 수 없습니다.');setCandidate(result);}catch(problem){setError(requestErrorMessage(problem));}finally{setBusy(false);}}
  const canSend = status === generationStatus.completed;
  return <section className="history-review-action" aria-label="건물 검수로 보내기"><button className="history-action-review" type="button" disabled={busy || !canSend} aria-describedby={!canSend ? 'review-reason-'+id : undefined} onClick={send}>{busy ? '임시 저장 중…' : '검수로 보내기'}</button>{!canSend && <p id={'review-reason-'+id}>완료된 이미지에서 사용할 수 있습니다.</p>}{error && <p role="alert">{error}</p>}{candidate && <p role="status">임시 후보를 저장했습니다. {candidate.expires_at && <>보존 기한 · {new Date(candidate.expires_at*1000).toLocaleString("ko-KR",{timeZone:"Asia/Seoul"})} · </>}<a href={'/management/frame/building-editor/?candidate='+encodeURIComponent(id)+'&sha256='+candidate.sha256+'#building-candidate'} target="_blank" rel="noopener">건물 검수 페이지 열기 (새 탭)</a></p>}</section>;
}
export default function BuildingReviewCandidate(){
  const params=new URLSearchParams(location.search),id=params.get('candidate'),sha=params.get('sha256');
  const [state,setState]=useState(null),[revision,retry]=useState(0);
  useEffect(()=>{if(!id && !sha)return;let active=true,timedOut=false;const controller=new AbortController(),timer=setTimeout(()=>{timedOut=true;controller.abort();},30000);if(!validGenerationJobId(id) || !/^[a-f0-9]{64}$/.test(sha || '')){setState({error:'후보 식별자를 확인하세요.'});clearTimeout(timer);return;}
    setState({loading:true});untilAborted(managementCommand(managementServiceIds.minimaxH3Image,managementCommandIds.buildingReviewRead,{id,sha256:sha},{signal:controller.signal}),controller.signal).then(value=>{if(value?.id!==id || value?.sha256!==sha || typeof value.image_base64!=='string')throw Error('후보 응답을 확인할 수 없습니다.');if(active)setState({image:value.image_base64,expires:value.expires_at});}).catch(problem=>{if(active)setState({error:timedOut ? '후보 조회 시간이 초과됐습니다.' : requestErrorMessage(problem)});}).finally(()=>clearTimeout(timer));return()=>{active=false;clearTimeout(timer);controller.abort();};},[id,sha,revision]);
  useEffect(()=>{if(!state?.expires || !state.image)return;const delay=Math.max(0,state.expires*1000-Date.now());const timer=setTimeout(()=>setState({error:'임시 후보의 7일 보존 기간이 만료됐습니다. 생성 이력에서 다시 검수로 보내세요.'}),Math.min(delay,2147483647));return()=>clearTimeout(timer);},[state?.expires,state?.image]);
  if(!id && !sha)return null;
  const historyUrl='/management/frame/minimax-h3-image-history/?form=building&job='+encodeURIComponent(id)+'#job-result';
  return <section id="building-candidate" aria-label="임시 건물 후보 검수">
    <GeneratorSectionCard title="임시 건물 후보 검수" defaultOpen summary={state?.expires && '보존 기한 · '+new Date(state.expires*1000).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})}>
      {validGenerationJobId(id) && <JobIdentifier id={id} label="생성 작업 ID" action={<a href={historyUrl} target="_blank" rel="noopener">생성 이력 (새 탭)</a>}/>}
      {state?.loading && <p role="status">후보를 불러오는 중입니다.</p>}
      {state?.error && <div role="alert"><p>{state.error}</p><button type="button" onClick={()=>retry(n=>n+1)}>후보 다시 불러오기</button></div>}
      {state?.image && <CandidatePreview key={id+revision} id={id} image={state.image} retry={()=>retry(n=>n+1)}/>}
    </GeneratorSectionCard>
  </section>;
}

function CandidatePreview({id,image,retry}){
  const [size,setSize]=useState(null),[failed,setFailed]=useState(false);
  const [guide,setGuide]=useState(undefined),[lookupError,setLookupError]=useState(false);
  const [draft,setDraft]=useState(null),[overlay,setOverlay]=useState(true);
  useEffect(()=>{
    const controller=new AbortController();
    const timer=setTimeout(()=>controller.abort(),10000);
    let active=true;
    untilAborted(managementCommand(managementServiceIds.minimaxH3Image,managementCommandIds.status,{id},{signal:controller.signal}),controller.signal)
      .then(record=>{
        if(record?.id!==id)throw Error();
        const hash=record.request?.reference_snapshots?.find(item=>item.order===1)?.sha256;
        if(active)setGuide(Object.hasOwn(guideIndex,hash)?guideIndex[hash]:null);
      })
      .catch(()=>{if(active){setGuide(null);setLookupError(true);}})
      .finally(()=>clearTimeout(timer));
    return ()=>{active=false;clearTimeout(timer);controller.abort();};
  },[id]);
  if(failed)return <div role="alert">후보 이미지를 표시할 수 없습니다. <button type="button" onClick={retry}>다시 불러오기</button></div>;
  const ready=size && guide!==undefined;
  const defaults=ready && initialGrid(guide,size.width,size.height);
  const values=draft || defaults;
  const fields=ready ? [
    ['columns','점유 열',1,8,'칸'],['rows','점유 행',1,8,'칸'],
    ['x','중심 X',0,size.width,'px'],['y','중심 Y',0,size.height,'px'],['span','격자 너비',1,size.width,'px']
  ] : [];
  const invalid=fields.filter(([key,,min,max])=>values[key]==='' || !Number.isInteger(+values[key]) || +values[key]<min || +values[key]>max);
  const adjusted=fields.some(([key])=>+values[key]!==defaults[key]);
  const grid=ready && !invalid.length && gridGeometry(Object.fromEntries(fields.map(([key])=>[key,+values[key]])));
  const roof={gable:'박공',hip:'우진각',shed:'외쪽'}[guide?.roof];
  return <div className="candidate-review">
    <div className="candidate-review-bar">
      <strong role="status">{guide===undefined ? '참조 가이드 확인 중…' : guide
        ? '가이드 '+guide.id.slice(-2)+' · '+guide.width+'×'+guide.depth+' · '+roof+' '+guide.floors+'층 · '+(guide.entrance===EAST_ENTRANCE?'동쪽':'남쪽')+' 입구'
        : lookupError ? '참조 조회 실패 · 수동 격자' : '일치하는 가이드 없음 · 수동 격자'}</strong>
      <label><input type="checkbox" checked={overlay} onChange={e=>setOverlay(e.target.checked)}/> 격자 표시</label>
      {lookupError && <button type="button" onClick={retry}>참조 다시 조회</button>}
    </div>
    <div className="candidate-review-layout">
      <figure>
        <div className="building-candidate-stage">
          <img src={'data:image/png;base64,'+image} alt="검수할 임시 건물 이미지" onError={()=>setFailed(true)}
            onLoad={({currentTarget:img})=>setSize({width:img.naturalWidth,height:img.naturalHeight})}/>
          {overlay && grid && <svg viewBox={'0 0 '+size.width+' '+size.height} role="img" aria-label="점유 범위 격자">
            <polygon points={grid.outline.join(' ')} className="candidate-base"/>
            {grid.lines.map((line,i)=><polyline key={i} points={line.join(' ')}/>)}
            <polyline points={grid.outline.slice(1).join(' ')} className="candidate-contact"/>
            {grid.outline.slice(1).map(([cx,cy],i)=><circle key={i} cx={cx} cy={cy} r={size.width*.008}/>)}
            {guide && !adjusted && <polygon className="candidate-door" points={guide.door.join(' ')} transform={'scale('+size.width/1024+' '+size.height/1024+')'}/>}
          </svg>}
        </div>
        <figcaption>{size && size.width+' × '+size.height+' px · '}{overlay && grid ? '원 세 개는 왼쪽·앞쪽·오른쪽 접지점입니다.' : '원본 이미지'}
          {overlay && grid && guide && !adjusted && ' 점선은 입구입니다.'}</figcaption>
      </figure>
      {ready && overlay && <div className="candidate-grid-panel">
        <div className="candidate-review-bar"><strong>{adjusted?'수동 조정':guide?'가이드 기준':'기본 격자'}</strong>
          <button type="button" onClick={()=>setDraft(null)}>{guide?'가이드로 초기화':'격자 초기화'}</button>
        </div>
        <div className="candidate-fields">
          {fields.map(([key,label,min,max,unit])=><DecimalStepField key={key} label={label} value={values[key]}
            min={min} max={max} increment={1} inputStep={1} unit={unit} invalid={invalid.some(([k])=>k===key)}
            onChange={value=>setDraft({...values,[key]:value})}/>)}
        </div>
        {invalid.length>0 && <p role="alert">{invalid[0][1]}에 {invalid[0][2]}~{invalid[0][3]} 사이의 정수를 입력하세요.</p>}
        <small>격자 조정은 이 화면에만 적용됩니다. 원본 이미지와 등록된 에셋은 변경되지 않습니다.</small>
      </div>}
    </div>
  </div>;
}
