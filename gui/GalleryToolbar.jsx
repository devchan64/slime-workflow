import React from "react";

export default function GalleryToolbar({filter,search,actions,pageSize}) {
  return <div className="gallery-toolbar">
    {filter}
    <div className="gallery-search-controls">{search}{actions}</div>
    {pageSize}
  </div>;
}
