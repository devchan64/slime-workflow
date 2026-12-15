import React from "react";
import UiIcon from "./UiIcon.jsx";

/** 이동은 링크 의미와 브라우저 기본 동작을 유지한다. */
export default function ButtonLink({className = "", icon, children, ...props}) {
  return <a {...props} className={["ui-button-link", className].filter(Boolean).join(" ")}>{icon && <UiIcon name={icon}/>}<span>{children}</span></a>;
}
