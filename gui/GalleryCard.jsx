import React from "react";
import JobIdentifier from "./JobIdentifier.jsx";

export function GalleryLayout({children,className="",as: Container="div",...attributes}) {
  return <Container {...attributes} className={`ui-card-gallery ${className}`.trim()}>{children}</Container>;
}

export function GalleryList({children, className="", ...props}) {
  return <GalleryLayout as="ul" className={`gallery-result-list ${className}`.trim()} {...props}>
    {children}
  </GalleryLayout>;
}

export function RecordGallery({records: {title, summary, columns, rows, rowKeys, emptyMessage}}) {
  return <section className="record-gallery" aria-label={title}>
    <strong>{title}</strong>
    {summary && <p>{summary}</p>}
    {rows.length === 0 ? <p>{emptyMessage || "조회된 항목이 없습니다."}</p> :
      <GalleryList>{rows.map((row, index) =>
        <GalleryListItem key={rowKeys?.[index] ?? index}>
          <dl>{columns.map((column, field) =>
            <React.Fragment key={column}>
              <dt>{column}</dt><dd>{row[field]}</dd>
            </React.Fragment>
          )}</dl>
        </GalleryListItem>
      )}</GalleryList>}
  </section>;
}

export function GalleryListItem({children, itemRef, className=""}) {
  return <li ref={itemRef} className={`ui-gallery-card gallery-list-item ${className}`.trim()}>{children}</li>;
}

export function GalleryDetailButton({itemName, ...props}) {
  const label = props["aria-expanded"] ? "상세 닫기" : "상세 보기";
  return <button type="button" {...props} aria-label={itemName + " " + label}>{label}</button>;
}

export default function GalleryCard({id, identifierLabel, preview, action, children, className="", ...attributes}) {
  return <article className={`ui-gallery-card ${className}`.trim()} {...attributes}>
    <div className="gallery-card-preview">{preview}</div>
    <div className="card-identifier-footer">
      {id && <JobIdentifier compact id={id} label={identifierLabel}/>}
      {action}
    </div>
    {children}
  </article>;
}
