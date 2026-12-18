import React, { forwardRef } from "react";
import UiIcon from "./UiIcon.jsx";

export default forwardRef(function GalleryMarkerFilter({ active, count, onChange }, ref) {
  const label = `마커만 보기 (${count})`;
  return (
    <button
      ref={ref}
      type="button"
      className="gallery-icon-button gallery-marker-filter"
      aria-label={label}
      aria-pressed={active}
      title={active ? "마커 필터 해제" : label}
      onClick={() => onChange(!active)}
    >
      <UiIcon name="markedFilter" />
    </button>
  );
});
