import React from "react";
import GalleryIconButton from "./GalleryIconButton.jsx";

export default function GalleryPagination({count,range,label,navRef,className,previous,next,hint,hintId}) {
  // 이동할 수 없는 방향에만 안내를 연결해 활성 버튼에서 같은 설명을 반복하지 않는다.
  const previousPageHintId = previous.disabled ? hintId : undefined;
  const nextPageHintId = next.disabled ? hintId : undefined;

  return <>
    <div className="gallery-results-bar">
      <span role="status">{count}</span>
      <nav ref={navRef} className={className} aria-label={label}>
        <GalleryIconButton icon="previous" {...previous} aria-describedby={previousPageHintId}/>
        <span aria-live="polite">{range}</span>
        <GalleryIconButton icon="next" {...next} aria-describedby={nextPageHintId}/>
      </nav>
    </div>
    <small className="gallery-page-hint" id={hintId}>{hint}</small>
  </>;
}
