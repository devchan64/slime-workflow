import React from "react";

export default function GalleryToolbar({search,actions,pageSize}) {
  return <div className="gallery-toolbar">
    <div className="gallery-search-controls">{search}{actions}</div>
    {pageSize}
  </div>;
}
