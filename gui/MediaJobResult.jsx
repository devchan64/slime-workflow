import { fileObservation, generationStatus, mediaKind, mediaResultStatus } from './generationIds.mjs';
import { managementCommandIds, managementServiceIds } from './managementIds.mjs';
import VideoFileSize from "./VideoFileSize.jsx";
import JobStatus from "./JobStatus.jsx";
import React, {useEffect,useId,useRef,useState} from "react";
import {managementCommand,untilAborted} from "./managementCommand.js";
import GenerationProgress from "./GenerationProgress.jsx";
import {ref2vaEncodingObservation} from "./generationProgressModel.mjs";
import {validGenerationEstimate} from "./generationEstimate.mjs";
import {mediaQueuePosition,isMediaResultStatus,mediaResultErrorMessage,mediaResultPendingMessage,validMediaResultDetails} from "./mediaResultValidation.mjs";
import {LiveRefreshControl,useLiveRefresh} from "./LiveRefresh.jsx";
import JobIdentifier from "./JobIdentifier.jsx";
import RecordFolder from "./RecordFolder.jsx";
import {liveJobStatus} from "./liveJobStatus.mjs";
import {imageRetryUrl} from "./imageRetryUrl.mjs";
import VideoFramePlayer from "./VideoFramePlayer.jsx";

const statusCommands={
  [mediaKind.audio]: managementCommandIds.hermesAudioSourceStatus,
  [mediaKind.video]: managementCommandIds.hermesVideoSourceStatus,
  [mediaKind.image]: managementCommandIds.hermesImageSourceStatus,
};

export function MediaResultError({error,stale}) {
  if(!error)return null;
  const missing=["영상 원본 작업 경로 오류","이미지 원본 작업 경로 오류","음악 작업 경로가 없거나 허용되지 않습니다"].some(message=>error.includes(message));
  return <p role="alert">{missing ? "이 생성기에서 해당 작업을 찾지 못했습니다. 작업 ID와 이력을 확인해 주세요." : error.includes("시간이 초과") ? "작업 결과 조회 시간이 초과됐습니다. 다시 조회해 주세요." : error.includes("형식") || error.includes("요청과 일치") || error.includes("서버 응답을 확인할 수 없습니다") ? "작업 결과의 내용을 확인하지 못했습니다. 결과를 다시 조회해 주세요." : "작업 결과를 불러오지 못했습니다. 연결 상태를 확인하고 결과를 새로고침해 주세요."}{stale && " 아래 내용은 마지막으로 조회한 결과입니다."}</p>;
}

export function MediaResultPending({job}){
  const message=mediaResultPendingMessage(job);
  return message ? <p role="status">{message}</p> : null;
}

function AudioTrack({track}) {
  const [failed,setFailed]=useState(false),[revision,retry]=useState(0);
  const audioRef=useRef(null),retryRef=useRef(null),restoreFocus=useRef(false);
  useEffect(()=>{if(restoreFocus.current){restoreFocus.current=false;if(document.activeElement===document.body)(failed ? retryRef : audioRef).current?.focus();}},[failed,revision]);
  return <section className="media-audio-track"><strong>{track.label}</strong>
    {failed ? <div><p role="alert">{track.label} 파일을 불러오지 못했습니다. 파일 상태를 확인하세요.</p><button ref={retryRef} type="button" aria-label={track.label+" 다시 불러오기"} onClick={()=>{restoreFocus.current=document.activeElement===retryRef.current;setFailed(false);retry(value=>value+1);}}>오디오 다시 불러오기</button></div> : <audio ref={audioRef} key={revision} controls preload="metadata" src={imageRetryUrl(track.wav,revision)} aria-label={track.label} onError={event=>{if(event.currentTarget!==audioRef.current)return;restoreFocus.current=document.activeElement===audioRef.current;setFailed(true);}}/>}
    <div className="media-audio-downloads"><a href={track.wav} download>{track.label} WAV 다운로드</a>{track.mp3 && <a href={track.mp3} download>{track.label} MP3 다운로드</a>}</div>
  </section>;
}

export default function MediaJobResult(props) {
  return <MediaJobResultForSelection key={JSON.stringify([props.service,props.id,props.kind || mediaKind.video])} {...props}/>;
}

function MediaJobResultForSelection({service,id,kind=mediaKind.video,children,folderLink=false,onReuse,hideProgress=false,onStatusChange,inGenerator=false,historyOrder=false,tilePreview=false}) {
  const loadingId=useId();
  const [job,setJob]=useState(null);
  const [error,setError]=useState("");
  const [checkedAt,setCheckedAt]=useState(null);
  const [attemptedAt,setAttemptedAt]=useState(null);
  const [revision,refresh]=useState(0),[mediaRevision,retryMedia]=useState(0),[loading,setLoading]=useState(true);
  const [imageError,setImageError]=useState(false);
  const [videoError,setVideoError]=useState(false);
  const videoRef=useRef(null),videoRetryRef=useRef(null),restoreVideoFocus=useRef(false);
  useEffect(()=>{if(restoreVideoFocus.current){restoreVideoFocus.current=false;if(document.activeElement===document.body)(videoError ? videoRetryRef : videoRef).current?.focus();}},[videoError,mediaRevision]);
  const imageRef=useRef(null),imageRetryRef=useRef(null),restoreImageFocus=useRef(false);
  useEffect(()=>{if(restoreImageFocus.current){restoreImageFocus.current=false;if(document.activeElement===document.body)(imageError ? imageRetryRef : imageRef).current?.focus();}},[imageError,mediaRevision]);
  useEffect(()=>setImageError(false),[service,id,kind,mediaRevision,job?.image]);
  useEffect(()=>setVideoError(false),[service,id,kind,mediaRevision,job?.video]);
  useEffect(()=>{onStatusChange?.({id,status:job?.status || null,error});},[id,job?.status,error,onStatusChange]);
  const refreshRef=useRef(null),restoreRefreshFocus=useRef(false);
  useEffect(()=>{if(!loading && restoreRefreshFocus.current){restoreRefreshFocus.current=false;if(document.activeElement===document.body)refreshRef.current?.focus();}},[loading]);
  const musicProgress = service === managementServiceIds.musicMinimax;
  const supportsProgress = kind === mediaKind.video || musicProgress;
  const frequentUpdates = (musicProgress && job?.status === generationStatus.running) ||
    (service === managementServiceIds.minimaxH3I2v && job?.status === generationStatus.queued);
  const live = useLiveRefresh(() => {
    if (!loading) refresh(value => value + 1);
  }, liveJobStatus(job), frequentUpdates ? 5000 : undefined);
  useEffect(()=>{
    let active=true,deadline;const controller=new AbortController();
    if(document.activeElement===refreshRef.current)restoreRefreshFocus.current=true;
    setLoading(true);
    deadline=setTimeout(()=>{controller.abort();if(active){setError("작업 결과 조회 시간이 초과됐습니다.");setAttemptedAt(new Date());setLoading(false);}},25000);
    async function read() {
      try {
        const response=await untilAborted(managementCommand(managementServiceIds.hermesAgent,statusCommands[kind],kind===mediaKind.character ? {job_id:id} : {service,job_id:id},{signal:controller.signal}),controller.signal);
        if(!active || controller.signal.aborted)return;
        if(response.service!==service || response.job_id!==id || !response.job || typeof response.job!=="object" || Array.isArray(response.job) || typeof response.job.status!=="string" || !response.job.status.trim() || !isMediaResultStatus(response.job.result_status))throw new Error("작업 결과가 요청과 일치하지 않습니다.");
        if(!validMediaResultDetails(response.job,kind,service))throw new Error("작업 결과 형식을 확인할 수 없습니다.");
        if(kind===mediaKind.character && response.job.image!=null){
          const prefix="/character-animation/files/"+id+"/";
          if(!response.job.image.startsWith(prefix) || !/^(down_left|down_right|up_left|up_right)\/frame-[0-9]{4}\/result\.png$/.test(response.job.image.slice(prefix.length)))throw new Error("프레임 경로를 확인할 수 없습니다.");
        }
        let estimate=validGenerationEstimate(response.job.estimate) ? response.job.estimate : null;
        if (!musicProgress || response.job.status !== generationStatus.running) setJob({...response.job,estimate});
        setCheckedAt(new Date());setError("");
        let metrics, queuePosition=null, referenceEncoding=null, ramWait=null, numericRecovery=null, prepared=false;
        if(kind===mediaKind.audio || service===managementServiceIds.minimaxH3Ref2va || service===managementServiceIds.minimaxH3I2v){
          const optionalController=new AbortController();let optionalDeadline;
          const abortOptional=()=>optionalController.abort();
          controller.signal.addEventListener("abort",abortOptional,{once:true});
          try {
            const detail=await Promise.race([managementCommand(service,managementCommandIds.status,{id},{signal:optionalController.signal}),new Promise(resolve=>{optionalDeadline=setTimeout(()=>{resolve(null);optionalController.abort();},5000);})]);
            if (musicProgress && detail?.id === id && detail.status === generationStatus.running &&
                detail.status === response.job.status && detail.metrics?.generation_id === id &&
                detail.metrics.status === generationStatus.running) metrics = detail.metrics;
            queuePosition=mediaQueuePosition(detail,id,response.job.status);
            prepared=kind===mediaKind.audio && detail?.id===id && detail.status===generationStatus.completed && response.job.status===generationStatus.completed && detail.result?.prepared===true;
            if(service===managementServiceIds.minimaxH3I2v && detail?.id===id && detail.status===response.job.status && typeof detail.numericRecovery==="string")numericRecovery=detail.numericRecovery;
            if(service===managementServiceIds.minimaxH3I2v && detail?.status===generationStatus.queued)ramWait=detail.ram_wait;
            if(service===managementServiceIds.minimaxH3Ref2va && detail?.status===response.job.status)referenceEncoding=ref2vaEncodingObservation(detail);
            if(detail && detail.id===id && detail.status===response.job.status && validGenerationEstimate(detail.estimate)) estimate=detail.estimate;
          } catch { /* Keep the observed result even if the optional estimate is unavailable. */ }
          finally{clearTimeout(optionalDeadline);controller.signal.removeEventListener("abort",abortOptional);}
        }
        if(!active || controller.signal.aborted)return;
        setJob({...response.job,metrics:metrics ?? response.job.metrics,estimate,queuePosition,referenceEncoding,ramWait,numericRecovery,prepared});

      }catch(problem){if(active && !controller.signal.aborted)setError(mediaResultErrorMessage(problem,"작업 결과를 확인할 수 없습니다."));}
      finally{clearTimeout(deadline);if(active && !controller.signal.aborted){setAttemptedAt(new Date());setLoading(false);}}
    }
    read();
    return ()=>{active=false;clearTimeout(deadline);controller.abort();};
  },[service,id,kind,revision]);
  function renderResultImage(alt,className){
    return imageError ? <div><p role="alert">결과 이미지를 불러오지 못했습니다. 파일 상태를 확인하세요.</p><button ref={imageRetryRef} type="button" onClick={()=>{restoreImageFocus.current=document.activeElement===imageRetryRef.current;setImageError(false);retryMedia(value=>value+1);}}>이미지 다시 불러오기</button></div> : <img ref={imageRef} tabIndex={-1} className={`${className} recoverable-image`} key={mediaRevision} src={imageRetryUrl(job.image,mediaRevision)} alt={alt} onError={event=>{if(event.currentTarget!==imageRef.current)return;restoreImageFocus.current=document.activeElement===imageRef.current;setImageError(true);}}/>;
  }
  return <section ref={!job || hideProgress ? live.ref : undefined} className="media-result-card" aria-label="작업 결과">{!historyOrder && <div className="media-result-heading"><div><strong>작업 결과</strong></div>{job && <JobStatus state={job.status}/>}</div>}
    {(!job || hideProgress) && <LiveRefreshControl live={live} label="결과 자동 갱신" inactiveReason="작업 종료로 중지"/>}
    {!historyOrder && checkedAt && <p className="media-result-checked">마지막 조회 성공 · <time dateTime={checkedAt.toISOString()}>{checkedAt.toLocaleString("ko-KR",{timeZone:"Asia/Seoul",hour12:false})}</time></p>}
    <JobIdentifier id={id} action={<button ref={refreshRef} type="button" disabled={loading} aria-describedby={loading ? loadingId : undefined} onClick={()=>{restoreRefreshFocus.current=true;refresh(value=>value+1);}}>{loading?"조회 중…":"결과 새로고침"}</button>}/>
    {historyOrder && <><div className="media-result-heading"><div><strong>작업 결과</strong></div>{job && <JobStatus state={job.status}/>}</div>{checkedAt && <p className="media-result-checked">마지막 조회 성공 · <time dateTime={checkedAt.toISOString()}>{checkedAt.toLocaleString("ko-KR",{timeZone:"Asia/Seoul",hour12:false})}</time></p>}</>}
    {!historyOrder && <RecordFolder key={service+"/"+id} service={service} id={id}/>}
    <MediaResultError error={error} stale={Boolean(job)}/>
    {error && attemptedAt && <p className="media-result-checked">조회 실패 시각 · <time dateTime={attemptedAt.toISOString()}>{attemptedAt.toLocaleString("ko-KR",{timeZone:"Asia/Seoul",hour12:false})}</time></p>}
    {loading && <p id={loadingId} role="status">{job ? "작업 결과를 다시 조회하고 있습니다." : "작업 결과를 조회하고 있습니다."}</p>}
    {job ? <>
      {service===managementServiceIds.minimaxH3I2v && job.numericRecovery && <section className="ui-control-panel" aria-label="MiniMax 수치 진단">
        <strong>실행 진단 및 복구</strong>
        <p role={job.status===generationStatus.failed ? "alert" : "status"}>{job.numericRecovery}</p>
      </section>}
      {job.status===generationStatus.queued && job.queuePosition && !error &&
        <p className="media-queue-status" role="status"><strong>GPU 대기열 · {job.queuePosition}번째</strong> 앞선 작업이 끝나고 메모리가 확보되면 자동으로 시작합니다.</p>}
      <p className="media-result-note" role="status">{inGenerator && kind===mediaKind.audio && typeof job.note==="string" ? job.note.replace(/^완료 결과와 상세 로그·분리 음원은 해당 생성기 이력에서 확인하세요\.\s*/,"") : job.note}</p>
      {!hideProgress && ([generationStatus.queued,generationStatus.running].includes(job.status) ? <GenerationProgress jobId={id} service={service} job={job} live={live} supportsProgress={supportsProgress} showQueryTime={false} referenceTime={checkedAt}/> : <details><summary>진행 정보 보기</summary><GenerationProgress jobId={id} service={service} job={job} supportsProgress={supportsProgress} showQueryTime={false} referenceTime={checkedAt}/></details>)}
      {kind===mediaKind.audio && job.result_status===mediaResultStatus.available && job.file_observation!==fileObservation.unavailable && <div className="media-audio-tracks">
        {(job.tracks?.length ? job.tracks : [{label:"생성 오디오",wav:job.audio}]).map(track=><AudioTrack key={track.wav+":"+mediaRevision} track={track}/>)}
      </div>}
      {kind===mediaKind.image && job.result_status===mediaResultStatus.available && <section>
        {renderResultImage(service+" 생성 결과","media-result-image")}
        {tilePreview && !imageError && <figure>
          <figcaption>3×3 반복 미리보기</figcaption>
          <div className="generation-tile-preview" role="img" aria-label="타일을 가로와 세로로 세 번 반복한 모습">
            {Array.from({length:9},(_,index)=><img key={index} alt="" src={imageRetryUrl(job.image,mediaRevision)}/>)}
          </div>
        </figure>}
        <a className="media-result-link" href={job.image} download>결과 PNG 다운로드</a>
      </section>}
      {kind===mediaKind.video && job.result_status===mediaResultStatus.available && <>
        {service===managementServiceIds.dwpose ? renderResultImage("DWPose 추출 결과","media-result-image") :
          <>
            {videoError ? <div><p role="alert">결과 영상을 불러오지 못했습니다. 파일 상태를 확인하세요.</p><button ref={videoRetryRef} type="button" onClick={()=>{restoreVideoFocus.current=document.activeElement===videoRetryRef.current;setVideoError(false);retryMedia(value=>value+1);}}>영상 다시 불러오기</button></div> : <VideoFramePlayer key={mediaRevision} videoRef={videoRef} src={imageRetryUrl(job.video,mediaRevision)} poster={job.image} frames={job.frame_count} fps={job.frame_rate} onError={event=>{if(event.currentTarget!==videoRef.current)return;restoreVideoFocus.current=document.activeElement===videoRef.current;setVideoError(true);}}/>}
            <VideoFileSize url={job.video}/>
            <a className="media-result-link" href={job.video} target="_blank" rel="noopener noreferrer">MP4 열기</a>
          </>}
        {!folderLink && (typeof job.download==="string" && job.download ? <a className="media-result-link" href={job.download} download>{service===managementServiceIds.dwpose?"포즈 PNG·좌표 YAML 다운로드":"PNG 프레임 ZIP 다운로드"}</a> : <p role="status">{service===managementServiceIds.dwpose?"포즈 파일 다운로드 경로":"프레임 ZIP 다운로드 경로"}를 확인할 수 없습니다. 기록 폴더를 확인하세요.</p>)}
      </>}
      {job.prepared ? <p role="status">모델 준비 완료 · 모델을 불러와 확인했습니다. 이 작업은 음원을 생성하지 않습니다.</p> : (job.result_status===mediaResultStatus.unavailable || job.file_observation===fileObservation.unavailable) && <p>완료 기록의 결과 파일을 확인할 수 없습니다.</p>}
      <MediaResultPending job={job}/>
      {job.result_status===mediaResultStatus.partial && job.file_observation!==fileObservation.unavailable && <p role="status">완료 기록의 결과 파일 일부만 확인되었습니다. 기록 폴더에서 결과를 확인하세요.</p>}
    </> : !error && !loading && <p role="status">결과를 확인할 수 없습니다.</p>}
    {historyOrder && <RecordFolder key={service+"/"+id} service={service} id={id}/>}
    {children?.(job,()=>refresh(value=>value+1),{stale:Boolean(error)})}
    {onReuse && job && <div className="media-result-actions"><button type="button" onClick={onReuse}>입력 다시 사용</button></div>}
  </section>;
}
