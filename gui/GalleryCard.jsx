import React from "react";
import JobIdentifier from "./JobIdentifier.jsx";

export function GalleryLayout({children,className=""}) {
  return <div className={`ui-card-gallery ${className}`.trim()}>{children}</div>;
}

export function GalleryDetailButton({itemName, ...props}) {
  const label = props["aria-expanded"] ? "상세 닫기" : "상세 보기";
  return <button type="button" {...props} aria-label={itemName + " " + label}>{label}</button>;
}

export default function GalleryCard({id, identifierLabel, preview, action, children, className="", ...attributes}) {
  return <article className={`ui-gallery-card ${className}`.trim()} {...attributes}>
    <div className="gallery-card-preview">{preview}</div>
    <div className="card-identifier-footer">
      <JobIdentifier compact id={id} label={identifierLabel}/>
      {action}
    </div>
    {children}
  </article>;
}
