import React, { forwardRef } from "react";
import UiIcon from "./UiIcon.jsx";

// null은 전체, true와 false는 각각 마커 설정과 미설정 이력이다.
const modes = {
  all: { label: "전체", icon: "markedFilter", next: true },
  on: { label: "마커 ON", icon: "markedFilter", next: false },
  off: { label: "마커 OFF", icon: "unmarkedFilter", next: null },
};

function markerMode(value) {
  return value == null ? modes.all : value ? modes.on : modes.off;
}

export function markerLabel(value) {
  return markerMode(value).label;
}

export default forwardRef(function GalleryMarkerFilter({ value, count, disabled = false, onChange }, ref) {
  const mode = markerMode(value);
  const total = count == null ? "" : ` (마커 ON ${count}건)`;
  const label = `현재 ${mode.label}${total} · ${markerLabel(mode.next)} 보기`;
  return (
    <button
      ref={ref}
      type="button"
      className="gallery-icon-button gallery-marker-filter"
      disabled={disabled}
      aria-label={label}
      aria-pressed={value != null}
      title={disabled ? "마커 저장이 끝나면 필터를 변경할 수 있습니다." : label}
      onClick={() => onChange(mode.next)}
    >
      <UiIcon name={mode.icon} />
    </button>
  );
});
