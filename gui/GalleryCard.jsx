import React from "react";
import JobIdentifier from "./JobIdentifier.jsx";

export function GalleryLayout({children,className=""}) {
  return <div className={`ui-card-gallery ${className}`.trim()}>{children}</div>;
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
