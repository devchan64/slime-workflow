import React from "react";

export default function HistoryMarkerButton({ id, marked, disabled, onClick, saving=false, unknown=false, unavailable=false }) {
  const status = saving ? "마커 저장 중" : unknown ? (unavailable ? "마커 확인 불가" : "마커 조회 중") : null;
  return (
    <button
      type="button"
      className="gallery-icon-button history-marker-button"
      aria-label={`작업 ID ${id} ${status ?? "마커"}`}
      title={status ?? (marked ? "마커 해제" : "마커 설정")}
      aria-pressed={unknown ? undefined : Boolean(marked)}
      aria-busy={saving || (unknown && !unavailable)}
      disabled={disabled || saving || unknown}
      onClick={onClick}
    >
      <span aria-hidden="true">{saving ? "…" : unknown ? (unavailable ? "?" : "…") : marked ? "★" : "☆"}</span>
    </button>
  );
}
