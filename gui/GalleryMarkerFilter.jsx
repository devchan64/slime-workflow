import React, { forwardRef } from "react";
import UiIcon from "./UiIcon.jsx";

export default forwardRef(function GalleryMarkerFilter({ active, count, disabled = false, onChange }, ref) {
  const label = count == null ? "마커만 보기" : `마커만 보기 (${count})`;
  return (
    <button
      ref={ref}
      type="button"
      className="gallery-icon-button gallery-marker-filter"
      disabled={disabled}
      aria-label={label}
      aria-pressed={active}
      title={disabled ? "마커 저장이 끝나면 필터를 변경할 수 있습니다." : active ? "마커 필터 해제" : label}
      onClick={() => onChange(!active)}
    >
      <UiIcon name="markedFilter" />
    </button>
  );
});
