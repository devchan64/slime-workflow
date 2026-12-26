import React, {useState} from "react";
import {managementCommand} from "../../managementCommand.js";
import {managementCommandIds as commands, managementServiceIds} from "../../managementIds.mjs";

const limit = 16000;

export default function SharedReview({episode}) {
  const [record, setRecord] = useState(null);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  async function request(command) {
    if (busy) return;
    const saving = command === commands.storyReviewAppend;
    const payload = saving ? {episode, source_hash: record.source_hash, note: draft} : {episode};
    setBusy(true);
    setMessage("");
    try {
      const value = await managementCommand(managementServiceIds.hermesAgent, command, payload);
      if (value.episode !== episode || !value.source_hash || typeof value.report !== "string") {
        throw new Error("검수 기록 응답을 확인하세요.");
      }
      setRecord(value);
      if (saving) {
        setDraft("");
        setMessage("검수 기록을 추가했습니다.");
      }
    } catch (error) {
      setMessage(error.message);
    } finally {
      setBusy(false);
    }
  }

  return <details onToggle={event => {
    if (event.currentTarget.open && !record) request(commands.storyReviewRead);
  }}>
    <summary>공용 검수 내용 · 삽화 검수 기록</summary>
    <button type="button" disabled={busy} onClick={() => request(commands.storyReviewRead)}>최신 기록 읽기</button>
    <span role="status">{busy ? "처리 중…" : message}</span>
    {record && <>
      <pre style={{whiteSpace:"pre-wrap", overflowWrap:"anywhere", maxHeight:"42vh", overflowY:"auto"}}>
        {record.report || "아직 등록된 기록이 없습니다."}
      </pre>
      <label>검수 내용 추가
        <textarea rows={6} style={{width:"100%"}} maxLength={limit} disabled={busy}
          value={draft} onChange={event => setDraft(event.target.value)}/>
      </label>
      <button type="button" disabled={busy || !draft.trim()}
        onClick={() => request(commands.storyReviewAppend)}>공용 기록에 추가</button>
    </>}
  </details>;
}
