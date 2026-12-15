import React from "react";

export default function ToggleSwitch({label,checked,disabled,onChange,describedBy,children,className="",title}) {
  return <label className={`ui-switch ${className}`} title={title}>
    <input type="checkbox" role="switch" aria-label={label} aria-describedby={describedBy} checked={checked} disabled={disabled} onChange={event=>onChange(event.target.checked)}/>
    {children}
  </label>;
}
