import React from "react";

export default function HistoryMarkerButton({ id, marked, disabled, onClick }) {
  return (
    <button
      type="button"
      className="gallery-icon-button history-marker-button"
      aria-label={`작업 ID ${id} 마커`}
      title={marked ? "마커 해제" : "마커 설정"}
      aria-pressed={Boolean(marked)}
      disabled={disabled}
      onClick={onClick}
    >
      <span aria-hidden="true">{marked ? "★" : "☆"}</span>
    </button>
  );
}
