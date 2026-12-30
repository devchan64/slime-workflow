import {hermesConversationUrl, managementRequestPaths} from './managementPaths.mjs';
import {managementCommandIds, managementServiceIds} from "./managementIds.mjs";
import PagedChoiceGallery, {ChoiceCard} from "./PagedChoiceGallery.jsx";
import DownloadProgress from "./DownloadProgress.jsx";
import ModelBackupCompare from "./ModelBackupCompare.jsx";
import ModelCatalog from "./ModelCatalog.jsx";
import React, {useEffect, useId, useRef, useState} from "react";
import {managementCommand,untilAborted} from "./managementCommand.js";
import ModelReadiness from "./ModelReadiness.jsx";
import JobIdentifier from "./JobIdentifier.jsx";
import {resolveModelSelection} from "./modelSelection.mjs";
import {buildState, isBuildVerificationFresh} from "./buildVerification.mjs";
import {requestErrorMessage} from "./requestError.mjs";

const buildLabels = {
  [buildState.idle]:"빌드 이력 없음", [buildState.queued]:"GPU 대기 중", [buildState.running]:"빌드 중", [buildState.completed]:"최근 빌드 완료",
  [buildState.failed]:"빌드 실패", [buildState.cancelled]:"취소됨", [buildState.checking]:"GPU 환경 확인 중", [buildState.ready]:"빌드 준비 완료",
  [buildState.rebuildRequired]:"현재 환경에 맞는 빌드 필요", [buildState.unavailable]:"빌드 유효성 확인 실패",
};
function validBuildRecord(record){
  return Boolean(record && typeof record==="object" && Object.hasOwn(buildLabels,record.status) && (record.id==null || typeof record.id==="string") && (record.error==null || typeof record.error==="string"));
}

export function KimodoBuildStatus({record,error,pending}) {
  return <><p role="status">{pending ? "빌드 접수 중" : buildLabels[record?.status] || record?.status || "빌드 상태 확인 중"}</p>
    {record?.id && <div>빌드 작업 ID · <JobIdentifier id={record.id} label="빌드 작업 ID" compact/></div>}
    {record?.status === buildState.failed && record.id && <p>상세 로그 <code>.tmp/test/kimodo-migraphx-build/{record.id}/worker.log</code></p>}
    {(error || record?.error) && <p role="alert">{error || record.error}</p>}</>;
}

function buildRequestReason(record, pending, checking, pollError) {
  if (pending) return "빌드 요청을 접수하고 있습니다.";
  if (checking) return "GPU 환경 확인이 끝날 때까지 기다리세요.";
  if (pollError) return "빌드 상태를 다시 확인한 후 등록할 수 있습니다.";
  if (!record) return "빌드 상태를 확인하고 있습니다.";
  if (record.status === buildState.rebuildRequired) return "";
  if ([buildState.queued,buildState.running].includes(record.status)) return "빌드가 대기 중이거나 진행 중입니다. 완료될 때까지 기다리세요.";
  if (record.status === buildState.checking) return "GPU 환경 확인이 끝날 때까지 기다리세요.";
  if (record.status === buildState.unavailable) return "빌드 유효성을 확인하지 못했습니다. GPU 환경 확인을 다시 시도하세요.";
  if (record.status === buildState.ready) return "현재 빌드가 준비되어 있어 추가 등록이 필요하지 않습니다.";
  return "GPU 환경 확인을 눌러 빌드가 필요한지 확인하세요.";
}

export function KimodoBuildButton({record,pending,checking,pollError,onStart}) {
  const reasonId=useId();
  const reason = buildRequestReason(record, pending, checking, pollError);
  return <><button disabled={Boolean(reason)} aria-describedby={reason ? reasonId : undefined} onClick={onStart}>GPU 대기열에 빌드 등록</button>{reason && <p id={reasonId}>{reason}</p>}</>;
}

function KimodoBuild() {
  const [record, setRecord] = useState(null);
  const [error, setError] = useState("");
  const [pollError,setPollError]=useState(""),[checkedAt,setCheckedAt]=useState(null);
  const [pending, setPending] = useState(false);
  const [verify,setVerify]=useState(false);
  const verifyReasonId=useId();
  const verified=useRef(null),verifyExpiry=useRef(null),submitPending=useRef(false);
  function clearVerified(){clearTimeout(verifyExpiry.current);verifyExpiry.current=null;verified.current=null;}
  useEffect(()=>()=>clearVerified(),[]);
  useEffect(() => {
    if (pending) return;
    let active = true, timer,controller;
    async function poll() {
      controller=new AbortController();let timedOut=false;
      const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
      try {
        const next = await untilAborted(managementCommand(managementServiceIds.kimodo, verify ? "migraphx-build-status" : "migraphx-build-observe",{},{signal:controller.signal}),controller.signal);
        if(!validBuildRecord(next))throw new Error("빌드 상태 응답 형식을 확인할 수 없습니다.");
        if (active) {
          if(verify && next.status!==buildState.checking){
            clearVerified();
            if([buildState.ready,buildState.rebuildRequired,buildState.unavailable].includes(next.status)){
              const result={record:next,id:next.id || null,buildStatus:next.build_status || buildState.idle,checkedAt:Date.now()};
              verified.current=result;
              verifyExpiry.current=setTimeout(()=>{
                if(verified.current!==result)return;
                clearVerified();setRecord(current=>current===result.record ? {status:result.buildStatus,id:result.id,cache_status:"unverified"} : current);
              },30000);
            }
            setVerify(false);
          }
          if(!verify && verified.current && (Date.now()-verified.current.checkedAt>=30000 || verified.current.id!==(next.id || null) || verified.current.buildStatus!==next.status))clearVerified();
          setRecord(!verify && verified.current ? verified.current.record : next);setCheckedAt(new Date());setPollError("");
        }
      } catch (problem) {
        if (active) {setPollError(timedOut ? "빌드 상태 조회 시간이 초과됐습니다." : problem?.message ? requestErrorMessage(problem) : "빌드 상태를 확인할 수 없습니다.");if(verify){clearVerified();setVerify(false);}}
      } finally {
        clearTimeout(timeout);
        if (active) timer = setTimeout(poll, 5000);
      }
    }
    poll();
    return () => {active = false; clearTimeout(timer);controller?.abort();};
  }, [pending,verify]);
  async function start() {
    if(submitPending.current || verify || pending)return;
    const confirmation=verified.current;
    if(!isBuildVerificationFresh(confirmation)){
      if(confirmation)setRecord({status:confirmation.buildStatus,id:confirmation.id,cache_status:"unverified"});
      clearVerified();setError("GPU 환경 확인이 만료됐습니다. 다시 확인한 후 빌드를 등록하세요.");return;
    }
    submitPending.current=true;clearVerified();
    setPending(true);
    setError("");
    setRecord(null);
    try {
      const controller=new AbortController();let timedOut=false;
      const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
      let next;
      try{next=await untilAborted(managementCommand(managementServiceIds.kimodo, managementCommandIds.migraphxBuild,{},{signal:controller.signal}),controller.signal);}
      catch(problem){throw new Error(timedOut ? "응답 시간이 초과됐습니다." : problem?.message ? requestErrorMessage(problem) : "응답을 확인할 수 없습니다.");}
      finally{clearTimeout(timeout);}
      if(!validBuildRecord(next))throw new Error("빌드 접수 응답 형식을 확인할 수 없습니다.");
      setRecord(next);
    } catch (problem) {
      setError("빌드 요청의 접수 결과를 확인하지 못했습니다. 다시 요청하기 전에 빌드 상태를 확인하세요. · "+(problem?.message || "응답을 확인할 수 없습니다."));
    } finally {
      submitPending.current=false;setPending(false);
    }
  }
  const verifyReason=pending ? "빌드 요청 접수 중에는 GPU 환경을 확인할 수 없습니다." : verify ? "GPU 환경을 확인하고 있습니다." : pollError ? "빌드 기록 조회가 복구된 후 확인하세요." : !record ? "먼저 빌드 기록을 확인하고 있습니다." : [buildState.queued,buildState.running].includes(record.status) ? "빌드가 대기 중이거나 진행 중입니다. 완료 후 확인하세요." : "";
  return <section><h2>DWPose MIGraphX 빌드</h2>
    <KimodoBuildStatus record={record || (pollError ? {status:buildState.unavailable} : null)} error={error} pending={pending}/>
    {checkedAt && <p>마지막 조회 성공 · {checkedAt.toLocaleString("ko-KR")}</p>}
    {pollError && <p role="alert">빌드 상태를 조회하지 못했습니다. {record && "위 상태는 마지막 조회 결과입니다. "}잠시 후 다시 확인합니다. · {pollError}</p>}
    <p>자동 조회는 빌드 기록만 확인합니다. GPU 환경 확인을 누르면 검사 작업이 GPU 대기열에 등록될 수 있습니다.</p>
    <button type="button" aria-disabled={Boolean(verifyReason)} aria-describedby={verifyReason ? verifyReasonId : undefined} onClick={()=>{if(verifyReason)return;clearVerified();setError("");setPollError("");setVerify(true);}}>{verify ? "GPU 환경 확인 중…" : "GPU 환경 확인"}</button>
    {verifyReason && <p id={verifyReasonId}>{verifyReason}</p>}
    <KimodoBuildButton record={record} pending={pending} checking={verify} pollError={pollError} onStart={start}/>
  </section>;
}

export default function ModelPage() {
  const [backupSelection, setBackupSelection] = useState(null);
  const session=new URLSearchParams(location.search).get("session");
  const [models, setModels] = useState([]);
  const [service, select] = useState("");
  const [modelQuery,setModelQuery] = useState("");
  const selectedRef=useRef(""),missingRef=useRef(""),searchRef=useRef(null);
  const [error, setError] = useState("");
  const [missingModel,setMissingModel]=useState("");
  const [checkedAt,setCheckedAt]=useState(null);
  const missingModelId=useId(),loadingId=useId();
  const [loading,setLoading]=useState(true),[revision,setRevision]=useState(0);
  useEffect(()=>{document.title="모델 상태와 파일";},[]);
  useEffect(() => {
    let active=true,timedOut=false;
    const controller=new AbortController();
    const timeout=setTimeout(()=>{timedOut=true;controller.abort();},30000);
    async function load() {
      setLoading(true);setError("");
      try {
        const responseItems=await untilAborted((async()=>{const response=await fetch(managementRequestPaths.modelServices,{signal:controller.signal});if(!response.ok)throw new Error("모델 목록을 조회할 수 없습니다.");return response.json();})(),controller.signal);
        if(!Array.isArray(responseItems) || responseItems.some(item=>!item || typeof item.id!=="string" || !item.id.trim() || typeof item.label!=="string" || !item.label.trim()) || new Set(responseItems.map(item=>item.id)).size!==responseItems.length)throw new Error("모델 목록 형식을 확인할 수 없습니다.");
        if(!active)return;
        const items=responseItems;
        setModels(items);setCheckedAt(new Date());
        const requested = new URLSearchParams(location.search).get("model");
        const choice=resolveModelSelection(items,selectedRef.current || missingRef.current,requested);
        selectedRef.current=choice.selected;missingRef.current=choice.missing;select(choice.selected);setMissingModel(choice.missing);
      } catch (problem) {if(active)setError(timedOut ? "모델 목록 조회 시간이 초과됐습니다. 다시 시도하세요." : problem?.message ? requestErrorMessage(problem) : "모델 목록을 조회할 수 없습니다. 다시 조회하세요.");}
      finally {clearTimeout(timeout);if(active)setLoading(false);}
    }
    load();
    return ()=>{active=false;clearTimeout(timeout);controller.abort();};
  }, [revision]);
  const searchTerms=modelQuery.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  const matchingModels=models.filter(model=>searchTerms.every(term=>`${model.label} ${model.id}`.toLocaleLowerCase().includes(term)));
  const selectedModel=models.find(model=>model.id===service);
  function chooseModel(value){
    selectedRef.current=value;missingRef.current="";select(value);setMissingModel("");
    const url=new URL(location.href);url.searchParams.set("model",value);history.replaceState(history.state,"",url);
  }
  return <article className="model-management-page">
    <a href={hermesConversationUrl(session)}>헤르메스 대화로 돌아가기</a>
    <h1>모델 상태와 파일</h1>
    <button type="button" aria-disabled={loading} aria-describedby={loading ? loadingId : undefined} onClick={()=>{if(!loading)setRevision(value=>value+1);}}>{loading ? "모델 목록 조회 중…" : error ? "모델 목록 다시 조회" : "모델 목록 새로고침"}</button>
    {checkedAt && <p>마지막 목록 조회 성공 · {checkedAt.toLocaleString("ko-KR")}</p>}
    {loading && <p id={loadingId} role="status">모델 목록을 조회하고 있습니다.{models.length>0 && " 아래는 마지막 조회 결과입니다."}</p>}
    {error && <p role="alert">{error}{models.length>0 && " · 이전 목록을 유지합니다."}</p>}
    {!loading && !error && !models.length && <p role="status">등록된 모델이 없습니다.</p>}
    {missingModel && <p id={missingModelId} role="status">요청한 모델 ‘{missingModel}’을 목록에서 찾지 못했습니다. 모델을 선택해 주세요.</p>}
    {models.length>0 && <section className="model-finder" aria-labelledby="model-list-heading"><h2 id="model-list-heading">모델 찾기</h2>
      <p>목록에서 모델을 선택하면 아래에 준비 상태와 다운로드 기록이 표시됩니다. 이름이나 서비스 ID로 검색할 수도 있습니다.</p>
      <label>모델 검색 <input ref={searchRef} type="search" value={modelQuery} onChange={event=>setModelQuery(event.target.value)} placeholder="예: 이미지, 번역, MiniMax"/></label>
      {modelQuery && <button type="button" onClick={()=>{setModelQuery("");searchRef.current?.focus();}}>검색 지우기</button>}
      {selectedModel && <p>선택한 모델 · <strong>{selectedModel.label}</strong> <small>({selectedModel.id})</small></p>}
      <PagedChoiceGallery key={modelQuery} label="모델 목록" count={<>{modelQuery.trim() ? `검색 결과 ${matchingModels.length}개 / 전체 ${models.length}개` : `등록 모델 ${models.length}개`}{service && searchTerms.length>0 && !matchingModels.some(model=>model.id===service) ? " · 현재 선택은 유지됩니다." : ""}</>} describedBy={missingModel ? missingModelId : undefined}>
        {matchingModels.map(model=><ChoiceCard key={model.id} title={model.label} description={model.id}
          selected={service===model.id} onClick={()=>chooseModel(model.id)}/>)}
      </PagedChoiceGallery>
      {modelQuery.trim() && matchingModels.length===0 && <p>일치하는 모델이 없습니다. 다른 이름이나 서비스 ID로 검색하세요.</p>}
    </section>}
    {service === managementServiceIds.hermesModel && <p>아래는 모델 파일과 실행 구성의 준비 상태입니다. 세션별 GPU 로딩 여부는 대화 입력창의 Qwen 3.8 상태에서 확인하세요.</p>}
    {service === managementServiceIds.promptTranslation && <p><a href="https://huggingface.co/google/translategemma-4b-it">Gemma 접근 조건</a>에 동의하고 Hugging Face에 로그인하세요.</p>}
    {service === managementServiceIds.minimaxH3Ref2vaLicenses && <p>공식 설정과 Turbo LoRA의 등록된 문서만 준비합니다. 제3자 변환 가중치의 출처는 별도 확인이 필요합니다.</p>}
    {service === managementServiceIds.minimaxH3ImageLicenses && <p>공식 이미지 모델과 해시가 일치하는 양자화 배포본, 공유 인코더의 등록된 문서를 준비합니다. 최초 다운로드 경로는 별도 확인이 필요합니다.</p>}
    {service === managementServiceIds.minimaxH3I2vLicenses && <p>영상 본체, 공유 인코더와 VAE, Turbo LoRA의 등록된 문서를 준비합니다. 그 밖의 파일 출처는 별도 확인이 필요합니다.</p>}
    {service === managementServiceIds.animationGpt && <p>제3자 FP16 변환본, FLAN-T5 Base 및 제작자 방식 가중치를 준비합니다. 모델 파일은 합계 약 2.8 GiB이며, 제작자 가중치는 Samba 백업으로 복원합니다. <a href="https://huggingface.co/Kijai/AnimationGPT_pruned">FP16 출처와 라이선스</a> · Python 실행 환경은 별도입니다. <a href="/management/frame/animationgpt-generator/">AnimationGPT 모션 생성기</a>에서 무기 좌표가 없는 22관절 동작을 만듭니다.</p>}
    {service && <ModelReadiness key={service} service={service} manage/>}
    {service === managementServiceIds.minimaxH3Image ? <p>이 모델은 워크플로 화면에서 다운로드할 수 없으며 다운로드 기록이 없습니다. 위 파일 상태를 확인하세요.</p> : service && <DownloadProgress key={"progress-" + service} service={service}/>}
    <ModelCatalog onCompare={(name, jobId) => setBackupSelection({name, jobId, focusAtStart:document.activeElement, request: Symbol()})}/>
    <ModelBackupCompare requestedSelection={backupSelection}/>
    {service === managementServiceIds.kimodo && <KimodoBuild/>}
  </article>;
}
