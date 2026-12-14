import React from "react";

const labels=new Map([
  ["queued","대기 중"], ["running","실행 중"], ["completed","완료"],
  ["failed","실패"], ["cancelled","중지됨"], ["canceled","중지됨"],
  ["paused","중단됨"], ["unknown","확인 필요"]
]);

export default function JobStatus({state,quality}) {
  if(state==="completed" && quality?.state==="배경 잔존"){
    return <strong className="job-status" data-state={state} data-quality="error" title="병합본 배경 알파 잔존">완료(오류)</strong>;
  }
  if(state==="completed" && quality?.state==="분리 실패" && !quality.manual){
    return <strong className="job-status" data-state={state} data-quality="error" title="전경 분리 실패 · 입력 이미지 표시">완료(오류)</strong>;
  }
  const label=labels.get(state) ?? (typeof state==="string" && state ? "확인 필요 · "+state : "확인 필요");
  return <strong className="job-status" data-state={state}>{label}</strong>;
}
