import React from "react";
import UiIcon from "./UiIcon.jsx";

export default function GalleryIconButton({icon,label,...props}) {
  return <button type="button" className="gallery-icon-button" aria-label={label} title={label} {...props}>
    <UiIcon name={icon}/>
  </button>;
}
