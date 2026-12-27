import {databaseStatus, mapSourceStatus, mapSaveState} from './contentStatusIds.mjs';
import MapDatabaseReceipt from "./MapDatabaseReceipt.jsx";
import React,{useEffect,useId,useRef,useState} from "react";
import {startContentStatusRequest} from "./contentStatusRequest.mjs";
import ResultTable from "./ResultTable.jsx";

const labelGroup = Object.freeze({mode: 'mode', source: 'source', save: 'save'});
const mapModeLabels=new Map([["files","파일"],["database","DB"]]);
const sourceLabels=new Map([[mapSourceStatus.matched,"일치"],[mapSourceStatus.mismatch,"불일치"]]);
const saveLabels=new Map([[mapSaveState.clear,"중단 기록 없음"],[mapSaveState.busy,"진행 중"],[mapSaveState.pending,"중단 기록 확인 필요"]]);
const contentLabelGroups=new Map([[labelGroup.mode,mapModeLabels],[labelGroup.source,sourceLabels],[labelGroup.save,saveLabels]]);
export function contentStatusLabel(kind,value){
  return contentLabelGroups.get(kind)?.get(value) || "확인 불가";
}

export default function ContentDatabaseStatus(){
  const loadingId=useId();
  const [record,setRecord]=useState(null),[error,setError]=useState(""),[revision,refresh]=useState(0);
  const [loading,setLoading]=useState(true),[receivedAt,setReceivedAt]=useState(null);
  const refreshRef=useRef(null),restoreFocus=useRef(false);
  useEffect(() => {
    if (loading || !restoreFocus.current) return;
    restoreFocus.current = false;
    if (document.activeElement === document.body) refreshRef.current?.focus();
  }, [loading]);

  useEffect(() => {
    setLoading(true);
    setError("");
    // 재조회에 실패하면 마지막으로 확인한 상태와 수신 시각을 함께 유지한다.
    return startContentStatusRequest({
      onStatusReceived(contentStatusRecord) {
        setRecord(contentStatusRecord);
        setReceivedAt(new Date());
      },
      onRequestFailed: setError,
      onRequestFinished: () => setLoading(false),
    });
  }, [revision]);

  const available=record?.status===databaseStatus.available,sources=record?.map_sources,save=record?.map_save;
  const observedTime=record?.queried_at ? Date.parse(record.queried_at) : NaN;
  const observedAt=Number.isFinite(observedTime) ? new Date(observedTime).toLocaleString("ko-KR") : "확인 불가";
  const showObservedTime=!Number.isFinite(observedTime) || !receivedAt || Math.abs(receivedAt.getTime()-observedTime)>30000;
  const rows=record?[
    ["콘텐츠 DB",available?"연결됨":"확인 불가"],
    ...(available?[
      ["DB 저장 세대",record.generation],["원장 반영 세대",record.ledger_generation],
      ["반영 대기",record.pending?"예":"아니요"],
      ["최근 반영",record.latest?record.latest.state+(record.latest.lease_expired?" · 임대 만료":""):"기록 없음"]
    ]:[]),
    ["헤르메스 맵 모드",contentStatusLabel(labelGroup.mode,record.local_map_mode)],
    ["원본·등록부·백엔드 잠금",contentStatusLabel(labelGroup.source,sources?.status)],
    ...(Number.isInteger(sources?.checked_files)?[["검사 파일",sources.checked_files],["불일치 파일",sources.mismatched_files]]:[]),
    ["야외 맵 저장",contentStatusLabel(labelGroup.save,save?.state)]
  ]:[];
  return <section>
    <button ref={refreshRef} disabled={loading} aria-describedby={loading ? loadingId : undefined} onClick={()=>{restoreFocus.current=true;setLoading(true);refresh(n=>n+1);}}>{loading?"조회 중…":"콘텐츠 DB 상태 새로고침"}</button>
    {error && <p role="alert">{error}{record && " 이전 조회 결과를 유지합니다."}</p>}
    {loading && <p id={loadingId} role="status">{record ? "새 상태 조회 중 · 아래는 이전 결과입니다." : "콘텐츠 DB 상태 조회 중…"}</p>}
    {record?<><p>화면 수신 시각 · {receivedAt?.toLocaleString("ko-KR")}</p><ResultTable table={{title:"콘텐츠 DB와 원장",summary:showObservedTime ? "서버 관측 시각 · "+observedAt : undefined,columns:["항목","조회 결과"],rows}}/>
      <p>{record.note}</p>
      {save?.state===mapSaveState.pending && Array.isArray(save.file_details) && <ResultTable table={{
        title:"맵 저장 중단 파일",summary:"현재 파일과 백업 상태",columns:["경로","현재","백업"],
        rows:save.file_details.map(file=>[file.path,file.current,file.backup])}}/>}
    </>:null}
    <MapDatabaseReceipt/>
  </section>;
}
