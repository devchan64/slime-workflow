import React from "react";
import GalleryIconButton from "./GalleryIconButton.jsx";

export default function GalleryPagination({count,range,label,navRef,className,previous,next,hint,hintId}) {
  return <>
    <div className="gallery-results-bar">
      <span role="status">{count}</span>
      <nav ref={navRef} className={className} aria-label={label}>
        <GalleryIconButton icon="previous" {...previous} aria-describedby={previous.disabled ? hintId : undefined}/>
        <span aria-live="polite">{range}</span>
        <GalleryIconButton icon="next" {...next} aria-describedby={next.disabled ? hintId : undefined}/>
      </nav>
    </div>
    <small className="gallery-page-hint" id={hintId}>{hint}</small>
  </>;
}
