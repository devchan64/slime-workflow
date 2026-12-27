import { generationStatus, observationStatus } from './generationIds.mjs';
import React from "react";

const labels=new Map([
  [generationStatus.queued,"대기 중"], [generationStatus.running,"실행 중"], [generationStatus.completed,"완료"],
  [generationStatus.failed,"실패"], [generationStatus.cancelled,"중지됨"], [generationStatus.canceled,"중지됨"],
  [generationStatus.paused,"중단됨"], [observationStatus.unknown,"확인 필요"]
]);

export default function JobStatus({state}) {
  const label=labels.get(state) ?? (typeof state==="string" && state ? "확인 필요 · "+state : "확인 필요");
  return <strong className="job-status" data-state={state}>{label}</strong>;
}
