import React, {forwardRef} from "react";

export const ReviewLayout = forwardRef(function ReviewLayout({label, className="", children, onCancel}, ref) {
  function handleKeyDown(event) {
    if (!onCancel || event.defaultPrevented || event.key !== "Escape" || event.nativeEvent.isComposing) return;
    event.preventDefault();
    event.stopPropagation();
    onCancel();
  }
  return <section onKeyDown={onCancel ? handleKeyDown : undefined} ref={ref} tabIndex={-1} aria-label={label} className={["ui-control-panel",className].filter(Boolean).join(" ")}>{children}</section>;
});

export function ReviewActions({children}) {
  return <div className="ui-action-row">{children}</div>;
}
