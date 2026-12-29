import React from "react";

// 호출 화면이 목록 복귀 시 초점을 복구하고, 결과 조회와 재시도를 담당한다.
export default function HistoryDetailPanel({
  jobId, panelId, panelRef, onClose, result, resultRevision, children, message, onRetry,
}) {
  return <section ref={panelRef} id={panelId} tabIndex={-1}
    className="generator-history-selection" aria-label={"작업 상세 · "+jobId}>
    <header className="history-detail-heading">
      <h3>작업 상세 <code>{jobId}</code></h3>
      {onClose && <button type="button" onClick={onClose}>이력 목록으로</button>}
    </header>
    {message && <div className="history-detail-message">
      <p role={onRetry ? "alert" : "status"}>{message}</p>
      {onRetry && <button type="button" onClick={onRetry}>이력에서 다시 찾기</button>}
    </div>}
    {result && <div key={resultRevision} tabIndex={-1} aria-label={"선택 이력의 작업 결과 · "+jobId}
      className="history-action-detail history-inline-result">{result}</div>}
    {children}
  </section>;
}
