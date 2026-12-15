import React, {forwardRef} from "react";

export const ReviewLayout = forwardRef(function ReviewLayout({label, className="", children}, ref) {
  return <section ref={ref} tabIndex={-1} aria-label={label} className={["ui-control-panel",className].filter(Boolean).join(" ")}>{children}</section>;
});

export function ReviewActions({children}) {
  return <div className="ui-action-row">{children}</div>;
}
